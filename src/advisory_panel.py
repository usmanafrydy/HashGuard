"""Display CISA advisories in a HashGuard desktop tab."""

from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from urllib.parse import urlsplit
import webbrowser

from src.advisory_scraper import AdvisoryManager


def refresh_in_background(manager, replies):
    """Notify the Tk thread when the request finishes. None means success."""
    try:
        error = None
        if not manager.refresh():
            error = manager.last_refresh_error or "The source returned no data."
    except Exception as exc:
        # Report unexpected errors as well, so the user can retry.
        error = str(exc) or type(exc).__name__
    replies.put(error)


class AdvisoryPanel(ttk.Frame):
    """Fetch advisories on demand and keep the last successful result visible."""

    def __init__(self, parent):
        super().__init__(parent, padding=20)
        self.manager = AdvisoryManager()
        self._replies = SimpleQueue()
        self._poll_id = None

        self.status = tk.StringVar(self, value="No advisories loaded yet.")
        self.last_refresh = tk.StringVar(self, value="Last successful refresh: Never")

        controls = ttk.Frame(self)
        controls.pack(fill="x")
        self.refresh_button = ttk.Button(
            controls, text="Refresh Advisories", command=self.start_refresh
        )
        self.refresh_button.pack(side="left")
        self.progress = ttk.Progressbar(controls, mode="indeterminate", length=100)

        ttk.Label(self, textvariable=self.status, wraplength=460).pack(
            anchor="w", pady=(8, 0)
        )
        ttk.Label(self, textvariable=self.last_refresh).pack(anchor="w")

        self.articles = ScrolledText(
            self, width=64, height=12, wrap="word", state="disabled"
        )
        self.articles.pack(fill="both", expand=True, pady=(8, 0))
        self.articles.tag_configure("source", foreground="#18589a", underline=True)
        self.articles.tag_bind("source", "<Button-1>", self._open_source)

    def destroy(self):
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        super().destroy()

    def start_refresh(self):
        """Start one request at a time. Tkinter continues handling input."""
        if self.refresh_button.instate(["disabled"]):
            return

        self.refresh_button.state(["disabled"])
        self.status.set("Retrieving advisories from CISA...")
        self.progress.pack(side="left", padx=10)
        self.progress.start()

        try:
            worker = Thread(
                target=refresh_in_background,
                args=(self.manager, self._replies),
                daemon=True,
            )
            worker.start()
        except RuntimeError as error:
            self._replies.put(f"Could not start refresh: {error}")

        self._poll_id = self.after(75, self._check_reply)

    def _check_reply(self):
        self._poll_id = None
        try:
            error = self._replies.get_nowait()
        except Empty:
            self._poll_id = self.after(75, self._check_reply)
            return

        self.progress.stop()
        self.progress.pack_forget()
        self.refresh_button.state(["!disabled"])
        if error is not None:
            self.status.set(f"Refresh failed: {error}")
            return

        self.articles.configure(state="normal")
        self.articles.delete("1.0", "end")
        for item in self.manager.advisories:
            date = item.publication_date or "Date unavailable"
            self.articles.insert("end", f"{item.title}\n{date}\n")
            self.articles.insert("end", item.url, ("source",))
            self.articles.insert("end", "\n\n")
        self.articles.yview_moveto(0)
        self.articles.configure(state="disabled")

        retrieved = self.manager.last_successful_retrieval.astimezone()
        self.last_refresh.set(
            f"Last successful refresh: {retrieved:%Y-%m-%d %H:%M:%S %z}"
        )
        self.status.set(f"Advisories loaded: {len(self.manager.advisories)}")

    def _open_source(self, event):
        index = self.articles.index(f"@{event.x},{event.y}")
        url = self.articles.get(f"{index} linestart", f"{index} lineend")
        try:
            link = urlsplit(url)
            if link.scheme not in {"http", "https"} or not link.hostname:
                self.status.set("This article has no valid web link.")
                return
            if not webbrowser.open_new_tab(url):
                self.status.set("Could not open a browser. You can copy the article URL.")
        except (ValueError, OSError, webbrowser.Error) as error:
            self.status.set(f"Could not open the article: {error}")
