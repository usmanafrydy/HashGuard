"""Desktop controls for checking a downloaded distribution against PyPI."""

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, ttk
import webbrowser

from src.desktop_theme import (
    ActivityStrip, EDGE, HoverButton, MINT, MUTED, PANEL, SOFT, STATUS,
    TEXT, VIOLET, mix, theme_for,
)
from src.pypi_verifier import VerificationError, release_url, suggest_release, verify_package


def check_in_background(path, project, version, replies):
    try:
        result = verify_package(path, project, version)
    except Exception as error:
        replies.put((None, str(error) or type(error).__name__))
    else:
        replies.put((result, ""))


class DigestStrip(ttk.Frame):
    """Show both SHA-256 values one byte at a time, with mouse and keyboard inspection."""

    def __init__(self, parent):
        super().__init__(parent, style="Panel.TFrame")
        self.theme = theme_for(self)
        self.local = self.published = b""
        self.index = 0
        self.level = 1.0
        self.summary = ttk.Label(self, style="Note.TLabel")
        self.summary.pack(anchor="w")
        self.cells = tk.Canvas(self, bg=PANEL, width=80, height=37, bd=0, highlightthickness=1,
                               highlightbackground=PANEL, highlightcolor=VIOLET, takefocus=1, cursor="crosshair")
        self.cells.pack(fill="x", pady=(1, 0))
        self.detail = ttk.Label(self, style="Note.TLabel")
        self.detail.pack(anchor="w")
        self.cells.bind("<Configure>", lambda _e: self.draw())
        self.cells.bind("<Motion>", self.point)
        self.cells.bind("<Button-1>", self.click)
        self.cells.bind("<Left>", lambda _e: self.select(self.index-1))
        self.cells.bind("<Right>", lambda _e: self.select(self.index+1))

    def show(self, result):
        self.local = bytes.fromhex(result.local_sha256)
        self.published = bytes.fromhex(result.published_sha256)
        count = sum(a != b for a, b in zip(self.local, self.published))
        self.summary.configure(text=f"{count} of 32 digest bytes differ")
        self.select(0)
        self.grid()
        self.theme.motion.animate(self, "digest", self.draw, .26)

    def clear(self):
        self.theme.motion.stop(self, "digest")
        self.local = self.published = b""
        self.grid_remove()

    def select(self, index):
        if self.local:
            self.index = max(0, min(31, int(index)))
            self.detail.configure(text=f"Byte {self.index+1:02d}    Local {self.local[self.index]:02X}"
                                       f"    PyPI {self.published[self.index]:02X}")
            self.draw()
        return "break"

    def point(self, event):
        step = max(1, (self.cells.winfo_width()-41)/32)
        if event.x >= 36:
            self.select((event.x-36)//step)

    def click(self, event):
        self.cells.focus_set()
        self.point(event)

    def draw(self, level=None):
        if level is not None:
            self.level = level
        c = self.cells
        c.delete("all")
        width = c.winfo_width()
        if not self.local or width < 80:
            return
        step = (width-41)/32
        for row, (label, digest) in enumerate((("Local", self.local), ("PyPI", self.published))):
            y = 3 + 16*row
            c.create_text(1, y+6, anchor="w", text=label, fill=SOFT, font=(self.theme.family, 8))
            for i, value in enumerate(digest):
                accent = MINT if self.local[i] == self.published[i] else STATUS["deleted"]
                fill = mix(PANEL, accent, (.42 + .5*value/255)*self.level)
                x = 36+i*step
                c.create_rectangle(x, y, x+step-2, y+11, fill=fill,
                                   outline=TEXT if i == self.index else fill)


class PackagePanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(18, 12))
        self.theme = theme_for(self)
        self.file = None
        self.api_url = ""
        self.busy = False
        self.replies = SimpleQueue()
        self.poll_id = None
        self.project = tk.StringVar(self)
        self.version = tk.StringVar(self)
        self.filename = tk.StringVar(self, "No file chosen")
        self.local = tk.StringVar(self)
        self.published = tk.StringVar(self)
        self.heading = tk.StringVar(self)
        self.message = tk.StringVar(self)
        self.route = tk.StringVar(self)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        head = ttk.Frame(self)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ttk.Label(head, text="Package verification", style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="Compare a downloaded file with the SHA-256 published on PyPI.",
                  style="Muted.TLabel").pack(anchor="w")

        body = ttk.Frame(self)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, minsize=226)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        form = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, padx=14, pady=12)
        form.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        form.columnconfigure(0, weight=1)
        ttk.Label(form, text="Release file", style="PanelTitle.TLabel").grid(row=0, column=0, sticky="w")
        selected = ttk.Label(form, textvariable=self.filename, style="Note.TLabel", width=20,
                             justify="left", wraplength=175)
        selected.grid(row=1, column=0, sticky="ew", pady=(10, 5))
        selected.bind("<Configure>", lambda e: selected.configure(wraplength=max(80, e.width-3)))
        self.choose = HoverButton(form, "Choose file", self.choose_file)
        self.choose.grid(row=2, column=0, sticky="ew")
        ttk.Separator(form).grid(row=3, column=0, sticky="ew", pady=13)
        ttk.Label(form, text="PyPI project", style="Note.TLabel").grid(row=4, column=0, sticky="w")
        self.project_entry = ttk.Entry(form, textvariable=self.project, width=23)
        self.project_entry.grid(row=5, column=0, sticky="ew", pady=(3, 9))
        ttk.Label(form, text="Release version", style="Note.TLabel").grid(row=6, column=0, sticky="w")
        self.version_entry = ttk.Entry(form, textvariable=self.version, width=23)
        self.version_entry.grid(row=7, column=0, sticky="ew", pady=(3, 12))
        self.verify = HoverButton(form, "Verify with PyPI", self.start_check, "primary")
        self.verify.grid(row=8, column=0, sticky="ew")
        for entry in (self.project_entry, self.version_entry):
            entry.bind("<Return>", lambda _e: self.verify.invoke())

        self.sheet = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, padx=17, pady=13)
        self.sheet.grid(row=0, column=1, sticky="nsew")
        self.sheet.columnconfigure(0, weight=1)
        self.verdict = tk.Label(self.sheet, textvariable=self.heading, bg=PANEL, anchor="w",
                                font=(self.theme.family, 18, "bold"))
        self.verdict.grid(row=0, column=0, sticky="ew")
        detail = tk.Label(self.sheet, textvariable=self.message, bg=PANEL, fg=SOFT, anchor="w",
                          justify="left", font=(self.theme.family, 10), wraplength=360)
        detail.grid(row=1, column=0, sticky="ew", pady=(3, 10))
        detail.bind("<Configure>", lambda e: detail.configure(wraplength=max(120, e.width-2)))
        self.progress = ActivityStrip(self.sheet)
        for row, (title, value) in enumerate((("Local SHA-256", self.local), ("PyPI SHA-256", self.published))):
            ttk.Label(self.sheet, text=title, style="Note.TLabel").grid(row=3+2*row, column=0, sticky="w")
            ttk.Entry(self.sheet, textvariable=value, state="readonly", width=20,
                      font=(self.theme.mono, 10)).grid(row=4+2*row, column=0, sticky="ew", pady=(3, 9))
        self.digest_strip = DigestStrip(self.sheet)
        self.digest_strip.grid(row=7, column=0, sticky="ew", pady=(2, 4))
        ttk.Separator(self.sheet).grid(row=8, column=0, sticky="ew", pady=(3, 6))
        self.source = HoverButton(self.sheet, "View API response", self.open_source, "quiet")
        self.source.grid(row=9, column=0, sticky="w")
        route = tk.Label(self.sheet, textvariable=self.route, bg=PANEL, fg=MUTED, anchor="w",
                         justify="left", wraplength=340, font=(self.theme.mono, 9))
        route.grid(row=10, column=0, sticky="ew", pady=(2, 0))
        route.bind("<Configure>", lambda e: route.configure(wraplength=max(120, e.width-2)))
        for field in (self.project, self.version):
            field.trace_add("write", self.clear_result)
        self.clear_result()

    def choose_file(self):
        chosen = filedialog.askopenfilename(
            parent=self, title="Choose the original PyPI distribution file",
            filetypes=[("Python distributions", "*.whl *.tar.gz *.zip"), ("All files", "*.*")])
        if chosen:
            self.file = Path(chosen)
            self.filename.set(self.file.name)
            project, version = suggest_release(self.file.name)
            self.project.set(project)
            self.version.set(version)
            self.project_entry.focus_set()

    def clear_result(self, *_):
        self.api_url = ""
        self.route.set("")
        self.local.set("")
        self.published.set("")
        self.digest_strip.clear()
        self.source.state(["disabled"])
        self.set_verdict("Ready to verify", "Choose a distribution file and confirm its project and version.", SOFT)
        self.set_controls()

    def set_verdict(self, title, message, color):
        self.heading.set(title)
        self.message.set(message)
        self.verdict.configure(fg=color)
        motion = self.theme.motion
        if color == SOFT:
            motion.stop(self.sheet, "verdict")
            self.sheet.configure(highlightbackground=EDGE)
        else:
            motion.animate(self.sheet, "verdict",
                           lambda t: self.sheet.configure(highlightbackground=mix(EDGE, color, .60*t)), .25)

    def set_controls(self):
        for widget in (self.choose, self.project_entry, self.version_entry):
            widget.state(["disabled" if self.busy else "!disabled"])
        ready = self.file and self.project.get().strip() and self.version.get().strip()
        self.verify.state(["!disabled" if ready and not self.busy else "disabled"])

    def start_check(self):
        if self.busy or self.file is None:
            return
        self.clear_result()
        project, version = self.project.get(), self.version.get()
        try:
            self.api_url = release_url(project, version)
        except VerificationError as error:
            self.set_verdict("Unable to verify", str(error), STATUS["modified"])
            return
        self.route.set(f"GET {self.api_url}")
        self.source.state(["!disabled"])
        self.busy = True
        self.set_controls()
        self.set_verdict("Checking release", "Looking up the published digest and hashing the file locally.", VIOLET)
        self.progress.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self.progress.start()
        try:
            Thread(target=check_in_background, args=(self.file, project, version, self.replies), daemon=True).start()
        except RuntimeError as error:
            self.replies.put((None, str(error)))
        self.poll_id = self.after(60, self.receive)

    def receive(self):
        self.poll_id = None
        try:
            result, error = self.replies.get_nowait()
        except Empty:
            self.poll_id = self.after(60, self.receive)
            return
        self.progress.stop()
        self.progress.grid_remove()
        self.busy = False
        self.set_controls()
        if result is None:
            self.set_verdict("Unable to verify", error, STATUS["modified"])
            return
        self.local.set(result.local_sha256)
        self.published.set(result.published_sha256)
        self.digest_strip.show(result)
        if result.matches:
            self.set_verdict("Hash match", "The file matches the bytes published for this release.", MINT)
        else:
            self.set_verdict("Hash mismatch", "The file differs from the published release.", STATUS["deleted"])

    def open_source(self):
        if self.api_url:
            try:
                if webbrowser.open_new_tab(self.api_url):
                    return
            except (OSError, webbrowser.Error):
                pass
            self.message.set("Open the displayed API address in your browser to view the JSON.")

    def destroy(self):
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
        self.progress.stop()
        super().destroy()
