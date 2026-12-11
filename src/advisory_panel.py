"""CISA advisories and their original sources in the HashGuard desktop app."""

from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit
import webbrowser

from src.advisory_scraper import AdvisoryManager
from src.desktop_theme import (
    ActivityStrip, BG, EDGE, HoverButton, MINT, MUTED, PANEL, SOFT, TEXT, VIOLET, theme_for,
)


def refresh_in_background(manager, replies):
    """Notify the Tk thread when the request finishes. None means success."""
    try:
        error = None
        if not manager.refresh():
            error = manager.last_refresh_error or "The source returned no data."
    except Exception as exc:
        error = str(exc) or type(exc).__name__
    replies.put(error)


class AdvisoryPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(18, 12))
        self.manager = AdvisoryManager()
        self._replies = SimpleQueue()
        self._poll_id = None
        theme = theme_for(self)
        self.status = tk.StringVar(self, "No advisories loaded yet.")
        self.last_refresh = tk.StringVar(self, "Last successful refresh: Never")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        head = ttk.Frame(self)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        mark = tk.Canvas(head, width=42, height=42, bg=BG, highlightthickness=0)
        mark.pack(side="left", padx=(0, 10))
        mark.create_oval(5, 5, 37, 37, outline=VIOLET, width=2)
        mark.create_oval(14, 5, 28, 37, outline=VIOLET)
        for y in (14, 21, 28):
            mark.create_line(8, y, 34, y, fill=VIOLET)
        titles = ttk.Frame(head)
        titles.pack(side="left")
        ttk.Label(titles, text="CISA advisories", style="Title.TLabel").pack(anchor="w")
        ttk.Label(titles, textvariable=self.last_refresh, style="Muted.TLabel").pack(anchor="w")
        self.refresh_button = HoverButton(head, "Refresh Advisories", self.start_refresh, "primary")
        self.refresh_button.pack(side="right")
        self.progress = ActivityStrip(self)

        sheet = tk.Frame(self, bg=PANEL, highlightbackground=EDGE, highlightthickness=1, bd=0)
        sheet.grid(row=2, column=0, sticky="nsew")
        self.articles = tk.Text(sheet, bg=PANEL, fg=TEXT, insertbackground=MINT,
                                font=(theme.family, 11), padx=19, pady=14, width=28, height=5,
                                relief="flat", wrap="word", takefocus=1, state="disabled")
        scroll = ttk.Scrollbar(sheet, orient="vertical", command=self.articles.yview)
        self.articles.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.articles.pack(fill="both", expand=True)
        self.articles.tag_configure("headline", foreground=TEXT, font=(theme.family, 13, "bold"), spacing1=7)
        self.articles.tag_configure("date", foreground=MUTED, font=(theme.mono, 9), spacing1=3)
        self.articles.tag_configure("source", foreground=VIOLET, underline=True, spacing1=3, spacing3=9)
        self.articles.tag_configure("hover", foreground=MINT)
        self.articles.tag_bind("source", "<Motion>", self._hover_link)
        self.articles.tag_bind("source", "<Leave>", self._leave_link)
        self.articles.tag_bind("source", "<Button-1>", self._open_source)
        self.articles.bind("<Return>", self._open_key)
        self.articles.bind("<Tab>", self._next_control)
        self.empty = tk.Label(sheet, text="Refresh to load advisories from CISA.", bg=PANEL, fg=SOFT,
                              font=(theme.family, 11))
        self.empty.place(relx=.5, rely=.5, anchor="center")
        self.notice = ttk.Label(self, textvariable=self.status, style="Muted.TLabel")
        self.notice.grid(row=3, column=0, sticky="ew", pady=(7, 0))
        self.notice.bind("<Configure>", lambda e: self.notice.configure(wraplength=max(120, e.width-4)))

    def _next_control(self, _event):
        self.articles.tk_focusNext().focus_set()
        return "break"

    def start_refresh(self):
        if self.refresh_button.instate(["disabled"]):
            return
        self.refresh_button.state(["disabled"])
        self.notice.configure(foreground=SOFT)
        self.status.set("Retrieving advisories from CISA...")
        if not self.manager.advisories:
            self.empty.configure(text="Retrieving advisories…")
        self.progress.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.progress.start()
        try:
            Thread(target=refresh_in_background, args=(self.manager, self._replies), daemon=True).start()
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
        self.progress.grid_remove()
        self.refresh_button.state(["!disabled"])
        if error is not None:
            self.status.set(f"Refresh failed: {error}")
            self.notice.configure(foreground="#ffbd9a")
            if not self.manager.advisories:
                self.empty.configure(text="Refresh again to retry.")
            return

        self.empty.place_forget()
        self.articles.configure(state="normal")
        self.articles.delete("1.0", "end")
        for item in self.manager.advisories:
            self.articles.insert("end", item.title + "\n", ("headline",))
            self.articles.insert("end", (item.publication_date or "Date unavailable") + "\n", ("date",))
            self.articles.insert("end", item.url, ("source",))
            self.articles.insert("end", "\n\n")
        self.articles.yview_moveto(0)
        self.articles.configure(state="disabled")
        retrieved = self.manager.last_successful_retrieval.astimezone()
        self.last_refresh.set(f"Last successful refresh: {retrieved:%Y-%m-%d %H:%M:%S %z}")
        self.status.set(f"Advisories loaded: {len(self.manager.advisories)}")

    def _hover_link(self, event):
        index = self.articles.index(f"@{event.x},{event.y}")
        self.articles.tag_remove("hover", "1.0", "end")
        self.articles.tag_add("hover", f"{index} linestart", f"{index} lineend")
        self.articles.configure(cursor="hand2")

    def _leave_link(self, _event):
        self.articles.tag_remove("hover", "1.0", "end")
        self.articles.configure(cursor="xterm")

    def _open_source(self, event):
        self._open_at(self.articles.index(f"@{event.x},{event.y}"))

    def _open_key(self, _event):
        if "source" in self.articles.tag_names("insert"):
            self._open_at("insert")
        return "break"

    def _open_at(self, index):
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

    def destroy(self):
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self.progress.stop()
        super().destroy()
