"""Test the Security Advisories tab using sample responses."""

from threading import Event, get_ident
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

import pytest
import requests

from src.advisory_panel import AdvisoryPanel
from src.advisory_scraper import Advisory
from src.desktop_app import build_window


@pytest.fixture
def screen():
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk display unavailable: {error}")

    window.withdraw()
    try:
        build_window(window)
        tabs = next(
            w for w in window.winfo_children()
            if isinstance(w, ttk.Notebook)
        )
        panel = next(
            w for w in tabs.winfo_children()
            if isinstance(w, AdvisoryPanel)
        )
        yield window, tabs, panel
    finally:
        window.destroy()


def wait_for_refresh(window, panel):
    deadline = time.monotonic() + 5
    while panel.refresh_button.instate(["disabled"]):
        if time.monotonic() >= deadline:
            pytest.fail("The Refresh Advisories button did not become available.")
        window.update()
        time.sleep(0.01)


def test_success_failure_and_retry(screen):
    window, _, panel = screen
    first = Advisory("First sample", "2026-12-01", "https://example.org/first")
    second = Advisory("Second sample", "", "https://example.org/second")
    responses = [[first, second], requests.ConnectionError("offline test"), [second]]

    with patch("src.advisory_scraper.fetch_advisories", side_effect=responses) as fetch:
        fetch.assert_not_called()
        panel.refresh_button.invoke()
        wait_for_refresh(window, panel)

        previous_text = panel.articles.get("1.0", "end-1c")
        previous_time = panel.last_refresh.get()
        expected = (
            first.title, first.publication_date, first.url,
            second.title, "Date unavailable", second.url,
        )
        for value in expected:
            assert value in previous_text
        assert len(panel.articles.tag_ranges("source")) == 4
        assert "Never" not in previous_time

        panel.refresh_button.invoke()
        wait_for_refresh(window, panel)
        assert "offline test" in panel.status.get()
        assert panel.articles.get("1.0", "end-1c") == previous_text
        assert panel.last_refresh.get() == previous_time

        panel.refresh_button.invoke()
        wait_for_refresh(window, panel)
        assert panel.status.get() == "Advisories loaded: 1"
        assert first.title not in panel.articles.get("1.0", "end-1c")
        assert second.title in panel.articles.get("1.0", "end-1c")


def test_file_monitor_stays_available_during_refresh(screen):
    window, tabs, panel = screen
    monitor = next(
        w for w in tabs.winfo_children()
        if tabs.tab(w, "text") == "File Monitor"
    )
    choose_folder = next(
        w for w in monitor.winfo_children()
        if isinstance(w, ttk.Button) and w.cget("text") == "Choose Folder"
    )

    main_thread = get_ident()
    started = Event()
    release = Event()

    def waiting_fetch():
        assert get_ident() != main_thread
        started.set()
        if not release.wait(5):
            raise TimeoutError("The test did not release the simulated request.")
        return [Advisory("Sample", "", "https://example.org/sample")]

    with patch("src.advisory_scraper.fetch_advisories") as fetch:
        fetch.side_effect = waiting_fetch
        tabs.select(panel)
        panel.refresh_button.invoke()

        try:
            assert started.wait(2)
            assert panel.refresh_button.instate(["disabled"])
            panel.refresh_button.invoke()
            tabs.select(monitor)
            window.update()
            assert tabs.select() == str(monitor)
            assert choose_folder.instate(["!disabled"])
        finally:
            release.set()
            wait_for_refresh(window, panel)

        fetch.assert_called_once()
        assert panel.status.get() == "Advisories loaded: 1"