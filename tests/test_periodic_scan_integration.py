"""Check that manual and scheduled desktop comparisons reach the shared history."""

import json
import time
import tkinter as tk
from tkinter import ttk

import pytest

from src.baseline_manager import create_baseline
from src.desktop_app import build_window
from src.scan_history import load_scan_history


def wait_for(window, condition):
    deadline = time.monotonic() + 5
    while not condition():
        window.update()
        if time.monotonic() >= deadline:
            pytest.fail("The desktop scan did not finish in time.")
        time.sleep(.005)


def test_four_tabs_manual_and_scheduled_history(tmp_path, monkeypatch):
    history_file = tmp_path / "history.json"
    monkeypatch.setattr("src.scan_history.get_history_path", lambda: history_file)
    folder = tmp_path / "watched"
    folder.mkdir()
    watched_file = folder / "report.txt"
    watched_file.write_bytes(b"original")
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps(create_baseline(folder)), encoding="utf-8")
    watched_file.write_bytes(b"changed")
    monkeypatch.setattr("src.desktop_app.filedialog.askdirectory", lambda **kwargs: str(folder))
    monkeypatch.setattr("src.desktop_app.filedialog.askopenfilename", lambda **kwargs: str(baseline))

    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk display unavailable: {error}")
    window.withdraw()
    try:
        build_window(window)
        tabs = next(w for w in window.winfo_children() if isinstance(w, ttk.Notebook))
        pages = {tabs.tab(t, "text"): tabs.nametowidget(t) for t in tabs.tabs()}
        assert set(pages) == {"File Monitor", "Scan History", "Security Advisories", "Package Check"}
        monitor, history = pages["File Monitor"], pages["Scan History"]
        assert monitor.periodic_start.instate(["disabled"])
        monitor.choose.invoke()
        monitor.load.invoke()
        wait_for(window, lambda: not monitor.busy)
        monitor.compare.invoke()
        wait_for(window, lambda: not monitor.busy)
        assert len(history.history) == 1
        assert history.history[0]["results"]["modified"] == ["report.txt"]

        monitor.interval.set(0)
        monitor.periodic_start.invoke()
        assert not monitor.periodic_active and not monitor.busy
        monitor.interval.set(1)
        original_after = monitor.after
        scheduled = []

        def after(delay, callback, *args):
            if callback == monitor.periodic_scan:
                scheduled.append(delay)
                if len(scheduled) == 1:
                    # Give the real Tk callback one early tick so the test avoids a minute-long wait.
                    delay = 1
            return original_after(delay, callback, *args)

        monkeypatch.setattr(monitor, "after", after)
        monitor.periodic_start.invoke()
        assert monitor.busy and monitor.choose.instate(["disabled"])
        tabs.select(pages["Package Check"])
        assert pages["Package Check"].choose.instate(["!disabled"])
        wait_for(window, lambda: len(history.history) == 3 and not monitor.busy)
        assert scheduled == [60000, 60000]
        pending = monitor.periodic_id
        assert pending in window.tk.call("after", "info")
        monitor.periodic_stop.invoke()
        assert pending not in window.tk.call("after", "info")
        assert not monitor.periodic_active and monitor.periodic_id is None
        assert monitor.choose.instate(["!disabled"])

        tabs.select(history)
        history.refresh()
        records = load_scan_history(history_file)
        assert len(history.tree.get_children()) == len(records) == 3
        assert all(record["summary"]["modified"] == 1 for record in records)
    finally:
        window.destroy()
