"""Exercise the PyPI JSON client, real local hashing, and the desktop entry point offline."""

from hashlib import sha256
from threading import Event, get_ident
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import Mock, patch

import pytest
import requests

from src.desktop_app import build_window
from src.package_panel import PackagePanel
from src.pypi_verifier import VerificationError, release_url, suggest_release, verify_package


FILENAME = "demo_pkg-1.0-py3-none-any.whl"
URL = "https://pypi.org/pypi/demo-pkg/1.0/json"
CONTENT = b"Test distribution bytes"
DIGEST = sha256(CONTENT).hexdigest()


def release_record():
    return {"filename": FILENAME, "digests": {"sha256": DIGEST},
            "core-metadata": {"sha256": "0" * 64}}


def reply(data, status=200):
    response = Mock(status_code=status)
    response.json.return_value = data
    return response


@pytest.fixture
def wheel(tmp_path):
    path = tmp_path / FILENAME
    path.write_bytes(CONTENT)
    return path


def test_matching_and_changed_bytes(wheel):
    other = {"filename": "demo_pkg-1.0.tar.gz", "digests": {"sha256": "f" * 64}}
    with patch("src.pypi_verifier.requests.get", return_value=reply({"urls": [other, release_record()]})) as get:
        result = verify_package(wheel, "Demo_Pkg", "1.0")
        get.assert_called_once_with(URL, headers={"Accept": "application/json"},
                                    timeout=(4, 8), allow_redirects=False)
        assert result.matches and result.local_sha256 == result.published_sha256 == DIGEST
        assert result.filename == wheel.name and result.api_url == URL
        wheel.write_bytes(CONTENT + b"!")
        second = verify_package(wheel, "demo.pkg", "1.0")
        assert not second.matches
        assert second.published_sha256 == DIGEST and second.local_sha256 != DIGEST


@pytest.mark.parametrize(("filename", "expected"), [
    (FILENAME, ("demo-pkg", "1.0")), ("a_b-1.0-1-py3-none-any.whl", ("a-b", "1.0")),
    ("demo-pkg-1.2rc1.tar.gz", ("demo-pkg", "1.2rc1")), ("demo-1.0.zip", ("demo", "1.0")),
    ("notes.txt", ("", "")),
])
def test_filename_suggestions(filename, expected):
    assert suggest_release(filename) == expected


@pytest.mark.parametrize(("project", "version"), [("../bad", "1"), ("a", "../../1"), ("a", ""), ("", "1")])
def test_invalid_input_never_makes_a_request(wheel, project, version):
    with patch("src.pypi_verifier.requests.get") as get:
        with pytest.raises(VerificationError):
            verify_package(wheel, project, version)
        get.assert_not_called()


def test_encoded_version_and_missing_file(tmp_path):
    assert release_url("Demo_Pkg", "1!2.3+build") == "https://pypi.org/pypi/demo-pkg/1%212.3%2Bbuild/json"
    with patch("src.pypi_verifier.requests.get") as get:
        with pytest.raises(VerificationError, match="existing"):
            verify_package(tmp_path / FILENAME, "demo-pkg", "1.0")
        get.assert_not_called()


@pytest.mark.parametrize(("data", "message"), [
    ({}, "file list"), ([], "file list"), ({"urls": []}, "not listed"),
    ({"urls": [{"filename": FILENAME + ".asc", "digests": {"sha256": DIGEST}}]}, "not listed"),
    ({"urls": [{"filename": FILENAME, "core-metadata": {"sha256": DIGEST}}]}, "valid SHA-256"),
    ({"urls": [{"filename": FILENAME, "digests": {"sha256": "wrong"}}]}, "valid SHA-256"),
    ({"urls": [release_record(), release_record()]}, "multiple"),
])
def test_unusable_response_cannot_give_a_verdict(wheel, data, message):
    with patch("src.pypi_verifier.requests.get", return_value=reply(data)):
        with pytest.raises(VerificationError, match=message):
            verify_package(wheel, "demo-pkg", "1.0")


@pytest.mark.parametrize(("status", "message"), [(404, "find"), (429, "limiting"), (503, "503"), (302, "302")])
def test_http_errors(wheel, status, message):
    with patch("src.pypi_verifier.requests.get", return_value=reply({}, status)):
        with pytest.raises(VerificationError, match=message):
            verify_package(wheel, "demo-pkg", "1.0")


@pytest.mark.parametrize(("failure", "message"), [(requests.Timeout(), "too long"),
                                                   (requests.ConnectionError(), "reach PyPI")])
def test_connection_errors(wheel, failure, message):
    with patch("src.pypi_verifier.requests.get", side_effect=failure):
        with pytest.raises(VerificationError, match=message):
            verify_package(wheel, "demo-pkg", "1.0")


def test_invalid_json_and_local_read_error(wheel):
    broken = reply(None)
    broken.json.side_effect = ValueError("Invalid JSON")
    with patch("src.pypi_verifier.requests.get", return_value=broken):
        with pytest.raises(VerificationError, match="unreadable JSON"):
            verify_package(wheel, "demo-pkg", "1.0")
    with patch("src.pypi_verifier.requests.get", return_value=reply({"urls": [release_record()]})):
        with patch("src.pypi_verifier.hash_file", side_effect=OSError("File changed while being hashed")):
            with pytest.raises(OSError, match="changed"):
                verify_package(wheel, "demo-pkg", "1.0")


def test_desktop_check_switch_tabs_retry_and_edit(wheel):
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk display unavailable: {error}")
    window.withdraw()
    entered, release = Event(), Event()
    ui_thread = get_ident()

    def delayed_reply(*args, **kwargs):
        assert get_ident() != ui_thread
        entered.set()
        assert release.wait(5)
        return reply({"urls": [release_record()]})

    def wait(panel):
        deadline = time.monotonic() + 5
        while panel.busy:
            window.update()
            assert time.monotonic() < deadline
            time.sleep(.005)

    try:
        with patch("src.pypi_verifier.requests.get", side_effect=delayed_reply) as get:
            build_window(window)
            tabs = next(w for w in window.winfo_children() if isinstance(w, ttk.Notebook))
            panel = next(w for w in tabs.winfo_children() if isinstance(w, PackagePanel))
            tabs.select(panel)
            with patch("src.package_panel.filedialog.askopenfilename", return_value=str(wheel)):
                panel.choose.invoke()
            get.assert_not_called()
            assert (panel.project.get(), panel.version.get()) == ("demo-pkg", "1.0")
            panel.verify.invoke()
            assert entered.wait(2) and panel.verify.instate(["disabled"])
            panel.verify.invoke()
            tabs.select(0)
            window.update()
            assert tabs.index(tabs.select()) == 0
            release.set()
            wait(panel)
            get.assert_called_once()
        assert panel.heading.get() == "Hash match" and panel.published.get() == DIGEST
        assert panel.digest_strip.summary.cget("text") == "0 of 32 digest bytes differ"
        panel.digest_strip.select(31)
        assert "Byte 32" in panel.digest_strip.detail.cget("text")
        tabs.select(panel)
        with patch("src.package_panel.webbrowser.open_new_tab", return_value=True) as browser:
            panel.source.invoke()
            browser.assert_called_once_with(URL)
        wheel.write_bytes(b"changed")
        with patch("src.pypi_verifier.requests.get", return_value=reply({"urls": [release_record()]})):
            panel.verify.invoke()
            wait(panel)
        assert panel.heading.get() == "Hash mismatch"
        expected_count = sum(a != b for a, b in zip(bytes.fromhex(panel.local.get()), bytes.fromhex(DIGEST)))
        assert panel.digest_strip.summary.cget("text") == f"{expected_count} of 32 digest bytes differ"
        with patch("src.pypi_verifier.requests.get", side_effect=requests.Timeout()):
            panel.verify.invoke()
            wait(panel)
        assert panel.heading.get() == "Unable to verify" and panel.local.get() == panel.published.get() == ""
        assert not panel.digest_strip.local and not panel.digest_strip.published
        panel.version.set("2.0")
        assert panel.heading.get() == "Ready to verify" and panel.source.instate(["disabled"])
        assert panel.verify.instate(["!disabled"])
    finally:
        release.set()
        window.destroy()
