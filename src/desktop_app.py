"""HashGuard desktop interface."""

from functools import partial
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, font as tkfont, ttk
from tkinter.scrolledtext import ScrolledText

from src.advisory_panel import AdvisoryPanel
from src.baseline_manager import (
    create_baseline,
    load_baseline,
    save_baseline,
    validate_baseline,
)
from src.change_detector import compare_folder_with_baseline
from src.csv_exporter import export_comparison_csv
from src.report_formatter import STATUS_LABELS, format_report
from src.scan_history import save_scan_history
from src.scan_history_panel import ScanHistoryPanel


def save_in_background(folder, destination, results, *, exclusions=None):
    try:
        baseline = create_baseline(folder, exclusions=exclusions)
        save_baseline(baseline, destination)
    except Exception as error:
        message = f"Could not save baseline: {error}"
        for note in getattr(error, "__notes__", ()):
            message += f"\n{note}"
        results.put((None, message))
    else:
        results.put((baseline, f"Baseline saved: {destination}"))


def load_in_background(folder, source, results):
    try:
        if folder.is_symlink() or folder.is_junction():
            raise ValueError(
                "Select a folder that is not a symbolic link or junction."
            )

        if source.resolve().is_relative_to(folder.resolve()):
            raise ValueError(
                "Choose a baseline stored outside the monitored folder."
            )

        baseline = load_baseline(source)
        validate_baseline(baseline, selected_folder=folder)
    except Exception as error:
        results.put((None, f"Could not load baseline: {error}"))
    else:
        results.put((baseline, f"Baseline loaded: {source}"))


def compare_in_background(baseline, folder, results):
    """Compare against the active baseline and prepare the text report."""
    try:
        comparison = compare_folder_with_baseline(baseline, folder)
        report = format_report(baseline, comparison)
    except Exception as error:
        results.put((None, f"Could not compare folder: {error}"))
    else:
        results.put((comparison, report))


INK = "#18323c"
MUTED = "#50686d"
PAPER = "#f1f5f3"
WHITE = "#ffffff"
LINE = "#c8d6d1"
TEAL = "#076953"
MINT = "#9defc9"
STATUS_COLORS = {
    "added": "#166554", "modified": "#86520e", "deleted": "#9b3445",
    "unchanged": "#435c66", "unverified": "#674285",
}
TINTS = {"all": "#e4eee9", "added": "#e4f4eb", "modified": "#fff1d9",
         "deleted": "#fae8eb", "unchanged": "#eaf1f3", "unverified": "#f2eaf9"}
PAGE_SIZE = 80


def configure_window(window):
    """Set up the shared Tk theme and the application header."""
    style = ttk.Style(window)
    style.theme_use("clam")
    fonts = set(tkfont.families(window))
    family = "Inter" if "Inter" in fonts else tkfont.nametofont("TkDefaultFont").actual("family")
    style.configure(".", font=(family, 10), foreground=INK, background=PAPER)
    style.configure("TFrame", background=PAPER)
    style.configure("Card.TFrame", background=WHITE)
    style.configure("TLabel", background=PAPER)
    style.configure("Title.TLabel", font=(family, 15, "bold"))
    style.configure("CardTitle.TLabel", background=WHITE, font=(family, 16, "bold"))
    style.configure("Card.TLabel", background=WHITE)
    style.configure("Quiet.TLabel", foreground=MUTED, font=(family, 9))
    style.configure("TButton", background="#e5eeea", bordercolor=LINE, lightcolor="#e5eeea",
                    darkcolor="#e5eeea", relief="flat", padding=(9, 5))
    style.map("TButton", background=[("disabled", PAPER), ("active", "#e0eee7")],
              foreground=[("disabled", "#687a77")])
    style.configure("Action.TButton", background=TEAL, foreground=WHITE, bordercolor=TEAL,
                    lightcolor=TEAL, darkcolor=TEAL, font=(family, 10, "bold"))
    style.map("Action.TButton", background=[("disabled", "#d8e4df"), ("active", "#08523f")],
              foreground=[("disabled", "#546963"), ("!disabled", WHITE)])
    for key, tint in TINTS.items():
        name = f"{key}.Filter.Toolbutton"
        style.configure(name, background=tint, foreground=STATUS_COLORS.get(key, INK),
                        anchor="center", relief="flat", borderwidth=0,
                        font=(family, 10, "bold"), padding=(3, 6))
        style.map(name, background=[("disabled", PAPER), ("selected", INK), ("active", "#d7eae1")],
                  foreground=[("disabled", MUTED), ("selected", WHITE)])
    style.configure("TNotebook", background=PAPER, borderwidth=0, tabmargins=(14, 4, 0, 0))
    style.configure("TNotebook.Tab", font=(family, 10, "bold"), borderwidth=0)
    style.map("TNotebook.Tab", padding=[("selected", (16, 6)), ("!selected", (16, 6))],
              background=[("selected", TEAL), ("!selected", PAPER)],
              foreground=[("selected", WHITE), ("!selected", INK)])
    style.configure("Treeview", fieldbackground=WHITE, background=WHITE, foreground=INK,
                    rowheight=tkfont.nametofont("TkDefaultFont").metrics("linespace") + 12)
    style.configure("Treeview.Heading", background="#e7efeb", foreground=INK, relief="flat",
                    bordercolor=LINE, lightcolor="#e7efeb", darkcolor="#e7efeb",
                    font=(family, 9, "bold"), padding=5)
    style.map("Treeview", background=[("selected", INK)], foreground=[("selected", WHITE)])
    style.configure("Horizontal.TProgressbar", background=TEAL)
    window.title("HashGuard")
    width = min(1100, window.winfo_screenwidth() - 30)
    height = min(710, window.winfo_screenheight() - 80)
    window.geometry(f"{width}x{height}")
    window.minsize(min(780, width), min(500, height))

    header = tk.Frame(window, bg=INK, padx=18, pady=9)
    header.pack(fill="x")
    tk.Label(header, text="#", font=(family, 17, "bold"), bg=MINT, fg=INK,
             padx=6).pack(side="left")
    tk.Label(header, text="HashGuard", font=(family, 20, "bold"), bg=INK,
             fg=WHITE).pack(side="left", padx=10)
    tk.Label(header, text="File integrity monitor", font=(family, 10), bg=INK,
             fg="#c6d9d5").pack(side="right")


def set_enabled(widget, enabled):
    widget.state(["!disabled"] if enabled else ["disabled"])


def incomplete(comparison):
    return (not comparison["baseline_complete"] or not comparison["current_scan_complete"]
            or comparison["summary"]["unverified"] > 0)


def text_dialog(parent, title, contents):
    """Open a selectable, read-only view of a report or two file hashes."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    dialog.geometry(f"{min(760, dialog.winfo_screenwidth() - 50)}x380")
    text = ScrolledText(dialog, wrap="word", width=48, height=10, padx=14, pady=12,
                        relief="flat", background=WHITE, foreground=INK, font="TkFixedFont")
    text.pack(fill="both", expand=True, padx=10, pady=10)
    text.insert("1.0", contents)
    text.configure(state="disabled")
    ttk.Button(dialog, text="Close", command=dialog.destroy).pack(anchor="e", padx=10, pady=(0, 8))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    text.focus_set()


class ComparisonPane(ttk.Frame):
    """Filter the latest comparison, inspect hashes, and show scan errors."""

    def __init__(self, parent, export):
        super().__init__(parent, style="Card.TFrame", padding=14)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        self.baseline = self.comparison = None
        self.report = ""
        self.records = []
        self.page = 0
        self.filter = tk.StringVar(self, "all")
        self.query = tk.StringVar(self)

        top = ttk.Frame(self, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="File results", style="CardTitle.TLabel").pack(side="left")
        self.export_button = ttk.Button(top, text="Export Full CSV", command=export)
        self.export_button.pack(side="right")
        ttk.Label(self, text="Show files", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 3))

        self.filters = ttk.Frame(self, style="Card.TFrame")
        self.filters.grid(row=2, column=0, sticky="ew")
        self.tiles = {}
        for column, (key, label) in enumerate((("all", "All"), *STATUS_LABELS)):
            button = ttk.Radiobutton(self.filters, style=f"{key}.Filter.Toolbutton", value=key,
                                     variable=self.filter, command=self.first_page)
            button.grid(row=0, column=column, sticky="ew", padx=2)
            self.filters.columnconfigure(column, weight=1, uniform="filters")
            self.tiles[key] = (button, label)

        tools = ttk.Frame(self, style="Card.TFrame")
        tools.grid(row=3, column=0, sticky="ew", pady=(10, 6))
        ttk.Label(tools, text="Find path", style="Card.TLabel").pack(side="left", padx=(0, 7))
        self.search = ttk.Entry(tools, textvariable=self.query, width=15)
        self.search.pack(side="left", fill="x", expand=True)
        self.detail = ttk.Button(tools, text="View hashes", command=self.inspect_file)
        self.detail.pack(side="left", padx=(6, 0))

        table = ttk.Frame(self, style="Card.TFrame")
        table.grid(row=4, column=0, sticky="nsew")
        self.tree = ttk.Treeview(table, columns=("path", "status"), show="headings",
                                 selectmode="browse", height=6)
        self.tree.heading("path", text="Relative file path", anchor="w")
        self.tree.heading("status", text="Status", anchor="w")
        self.tree.column("path", width=185, minwidth=65, anchor="w")
        self.tree.column("status", width=106, stretch=False, anchor="w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        for key, color in STATUS_COLORS.items():
            self.tree.tag_configure(key, foreground=color)
        self.tree.tag_configure("stripe", background="#f4f8f6")
        self.tree.bind("<<TreeviewSelect>>", self.selection_changed)
        self.tree.bind("<Return>", self.inspect_file)
        self.tree.bind("<Double-1>", self.double_click)
        self.empty = ttk.Label(table, style="Card.TLabel", foreground=MUTED, anchor="center")

        footer = ttk.Frame(self, style="Card.TFrame")
        footer.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        self.count = ttk.Label(footer, style="Card.TLabel")
        self.count.pack(side="left")
        self.next = ttk.Button(footer, text="Next", command=lambda: self.show_page(self.page + 1))
        self.previous = ttk.Button(footer, text="Previous", command=lambda: self.show_page(self.page - 1))
        self.next.pack(side="right")
        self.previous.pack(side="right", padx=3)
        self.full = ttk.Button(footer, text="Full report",
                               command=lambda: text_dialog(self, "Full scan report", self.report))
        self.full.pack(side="right", padx=3)

        self.errors = ScrolledText(self, height=3, width=20, wrap="word", padx=6, pady=3,
                                   bg="#fff1d6", fg="#65400c", relief="flat", font="TkDefaultFont")
        self.errors.grid(row=6, column=0, sticky="ew", pady=(5, 0))
        self.query.trace_add("write", lambda *_: self.first_page())
        self.set_result(None, None, "")

    def set_result(self, baseline, comparison, report):
        self.baseline, self.comparison, self.report = baseline, comparison, report
        self.records = []
        if comparison is not None:
            self.records = sorted((path, key, label) for key, label in STATUS_LABELS
                                  for path in comparison["results"][key])
        for key, (button, label) in self.tiles.items():
            number = "—" if comparison is None else comparison["summary"]["total" if key == "all" else key]
            button.configure(text=f"{number}\n{label}")
            set_enabled(button, comparison is not None)
        for widget in (self.search, self.full, self.export_button):
            set_enabled(widget, comparison is not None)
        self.filter.set("all")
        self.query.set("")
        self.errors.grid_remove()
        if comparison is not None and incomplete(comparison):
            lines = ["Verification incomplete"]
            for source, errors in (("Baseline", baseline["failed_files"]),
                                   ("Current scan", comparison["current_scan"]["failed_files"])):
                for error in errors:
                    path = "[selected folder]" if error["path"] == "." else error["path"]
                    lines.append(f"{source} · {path}: {error['error']}")
            self.errors.configure(state="normal")
            self.errors.delete("1.0", "end")
            self.errors.insert("1.0", "\n".join(lines))
            self.errors.configure(state="disabled")
            self.errors.grid()

    def first_page(self):
        query = self.query.get().casefold()
        status = self.filter.get()
        self.matches = [row for row in self.records if (status == "all" or row[1] == status)
                        and query in row[0].casefold()]
        self.show_page(0)

    def show_page(self, page):
        size = len(self.matches)
        self.page = max(0, min(page, max(0, (size - 1) // PAGE_SIZE)))
        start = self.page * PAGE_SIZE
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        for index, (path, key, label) in enumerate(self.matches[start:start + PAGE_SIZE]):
            tags = (key, "stripe") if index % 2 else (key,)
            self.tree.insert("", "end", values=(path, label), tags=tags)
        self.tree.yview_moveto(0)
        set_enabled(self.detail, False)
        set_enabled(self.previous, self.page > 0)
        set_enabled(self.next, start + PAGE_SIZE < size)
        self.count.configure(text=f"{start + 1}–{min(start + PAGE_SIZE, size)} of {size}" if size else "")
        if size:
            self.empty.place_forget()
        else:
            message = "No matching files." if self.comparison is not None else "Compare a folder to see its files."
            self.empty.configure(text=message)
            self.empty.place(relx=0.5, rely=0.55, anchor="center")

    def selection_changed(self, _event):
        set_enabled(self.detail, bool(self.tree.selection()))

    def double_click(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
            self.inspect_file()

    def inspect_file(self, _event=None):
        selected = self.tree.selection()
        if not selected or self.comparison is None:
            return
        row = selected[0]
        path = self.tree.set(row, "path")
        status = self.tree.set(row, "status")
        old = self.baseline["files"].get(path, "No hash recorded")
        new = self.comparison["current_scan"]["files"].get(path, "No hash recorded")
        text_dialog(self, "File hashes", f"{path}\n{status}\n\nBaseline SHA-256\n{old}\n\nCurrent SHA-256\n{new}")


class FileMonitor(ttk.Frame):
    """Connect folder and baseline controls to the existing HashGuard workers."""

    def __init__(self, parent, history_panel=None):
        super().__init__(parent, padding=(15, 10))
        self.history_panel = history_panel
        self.columnconfigure(1, weight=1)
        self.rowconfigure(7, weight=1)
        self.folder = self.baseline_file = self.baseline = None
        self.busy = False
        self.poll_id = None
        self.periodic_id = None
        self.periodic_active = False
        self.interval = tk.IntVar(self, value=5)
        self.periodic_status = tk.StringVar(self, "Periodic scanning stopped")
        self.folder_text = tk.StringVar(self, "No folder selected")
        self.baseline_text = tk.StringVar(self, "No baseline loaded")
        self.status = tk.StringVar(self, "Choose a folder to begin.")

        ttk.Label(self, text="Scan setup", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(self, text="Monitored folder").grid(row=1, column=0, sticky="w", pady=(6, 2))
        self.folder_entry = ttk.Entry(self, textvariable=self.folder_text, state="readonly", width=24)
        self.folder_entry.grid(row=2, column=0, sticky="ew")
        self.choose = ttk.Button(self, text="Choose Folder", command=self.choose_folder)
        self.choose.grid(row=3, column=0, sticky="ew", pady=(4, 7))
        ttk.Label(self, text="Exclusions for new baselines").grid(row=4, column=0, sticky="w")
        self.rules = tk.Text(self, width=24, height=2, font="TkFixedFont", padx=5, pady=4,
                             wrap="none", relief="solid", borderwidth=1, undo=True)
        self.rules.grid(row=5, column=0, sticky="ew", pady=3)
        self.rules.bind("<Tab>", self.leave_rules)

        actions = ttk.Frame(self)
        actions.grid(row=6, column=0, sticky="new")
        ttk.Label(actions, text="One rule per line, e.g. *.log or cache/", style="Quiet.TLabel").pack(anchor="w")
        ttk.Separator(actions).pack(fill="x", pady=6)
        ttk.Label(actions, text="Reference baseline").pack(anchor="w")
        ttk.Label(actions, textvariable=self.baseline_text, wraplength=218,
                  style="Quiet.TLabel").pack(anchor="w", pady=(2, 5))
        buttons = ttk.Frame(actions)
        buttons.pack(fill="x")
        self.create = ttk.Button(buttons, text="Create Baseline", command=self.create_baseline)
        self.create.pack(side="left", fill="x", expand=True, padx=(0, 2))
        self.load = ttk.Button(buttons, text="Load Baseline", command=self.load_baseline)
        self.load.pack(side="left", fill="x", expand=True, padx=(2, 0))
        self.compare = ttk.Button(actions, text="Compare", style="Action.TButton", command=self.compare_folder)
        self.compare.pack(fill="x", pady=(7, 0))

        ttk.Separator(actions).pack(fill="x", pady=8)
        ttk.Label(actions, text="Periodic scanning").pack(anchor="w")
        ttk.Label(actions, textvariable=self.periodic_status, style="Quiet.TLabel").pack(anchor="w", pady=(2, 5))
        interval_frame = ttk.Frame(actions)
        interval_frame.pack(fill="x", pady=(0, 5))
        ttk.Label(interval_frame, text="Interval (minutes)").pack(side="left")
        self.interval_spin = ttk.Spinbox(interval_frame, from_=1, to=1440, textvariable=self.interval, width=6)
        self.interval_spin.pack(side="right")
        periodic_buttons = ttk.Frame(actions)
        periodic_buttons.pack(fill="x")
        self.periodic_start = ttk.Button(periodic_buttons, text="Start", command=self.start_periodic)
        self.periodic_start.pack(side="left", fill="x", expand=True, padx=(0, 2))
        self.periodic_stop = ttk.Button(periodic_buttons, text="Stop", command=self.stop_periodic)
        self.periodic_stop.pack(side="left", fill="x", expand=True, padx=(2, 0))

        self.pane = ComparisonPane(self, self.export_csv)
        self.pane.grid(row=0, column=1, rowspan=8, sticky="nsew", padx=(15, 0))
        footer = ttk.Frame(self)
        footer.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        footer.columnconfigure(0, weight=1)
        self.feedback = ttk.Label(footer, textvariable=self.status, style="Quiet.TLabel", anchor="w")
        self.feedback.grid(row=0, column=0, sticky="ew")
        self.feedback.bind("<Configure>", lambda e: self.feedback.configure(wraplength=max(100, e.width - 2)))
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=92)
        self.sync_controls()

    def leave_rules(self, _event):
        self.rules.tk_focusNext().focus_set()
        return "break"

    def sync_controls(self):
        can_change_setup = not self.busy and not self.periodic_active
        set_enabled(self.choose, can_change_setup)
        for button in (self.create, self.load):
            set_enabled(button, self.folder is not None and can_change_setup)
        set_enabled(self.compare, self.baseline is not None and not self.busy)
        set_enabled(self.periodic_start, self.baseline is not None and not self.busy and not self.periodic_active)
        set_enabled(self.periodic_stop, self.periodic_active)
        set_enabled(self.interval_spin, not self.busy and not self.periodic_active)
        self.rules.configure(state='disabled' if not can_change_setup else 'normal')

    def choose_folder(self):
        name = filedialog.askdirectory(parent=self, title="Choose a folder to monitor", mustexist=True)
        if name and Path(name) != self.folder:
            self.folder = Path(name)
            self.folder_text.set(str(self.folder))
            self.folder_entry.xview_moveto(1)
            self.baseline = self.baseline_file = None
            self.baseline_text.set("No baseline loaded")
            self.pane.set_result(None, None, "")
            self.status.set("Create a new baseline or load one for this folder.")
            self.sync_controls()

    def create_baseline(self):
        name = filedialog.asksaveasfilename(
            parent=self, title="Save a new baseline outside the monitored folder",
            initialdir=str(self.folder.parent), initialfile="hashguard-baseline.json",
            defaultextension=".json", filetypes=[("JSON files", "*.json")], confirmoverwrite=False)
        if name:
            rules = [line.strip() for line in self.rules.get("1.0", "end-1c").splitlines() if line.strip()]
            self.start_baseline(name, partial(save_in_background, exclusions=rules), "Creating baseline…")

    def load_baseline(self):
        name = filedialog.askopenfilename(
            parent=self, title="Load a saved HashGuard baseline", initialdir=str(self.folder.parent),
            filetypes=[("JSON files", "*.json")])
        if name:
            self.start_baseline(name, load_in_background, "Checking baseline…")

    def start_baseline(self, name, worker, message):
        self.baseline = None
        self.baseline_file = Path(name)
        self.baseline_text.set("Checking baseline…")
        self.run(worker, (self.folder, self.baseline_file), message, self.baseline_ready)

    def start_periodic(self):
        if self.baseline is None:
            self.periodic_status.set("Load a baseline first.")
            return
        try:
            minutes = self.interval.get()
            if not 1 <= minutes <= 1440:
                raise ValueError("Choose an interval from 1 to 1440 minutes.")
        except (ValueError, tk.TclError):
            self.periodic_status.set("Enter a valid interval (1–1440 minutes).")
            return
        self.periodic_active = True
        self.periodic_status.set(f"Periodic scanning active · every {minutes} minute(s)")
        self.sync_controls()
        self.periodic_scan()

    def stop_periodic(self):
        self.periodic_active = False
        if self.periodic_id is not None:
            self.after_cancel(self.periodic_id)
            self.periodic_id = None
        self.periodic_status.set("Periodic scanning stopped")
        self.sync_controls()

    def schedule_periodic(self):
        if self.periodic_active and self.periodic_id is None:
            self.periodic_id = self.after(self.interval.get() * 60000, self.periodic_scan)

    def periodic_scan(self):
        self.periodic_id = None
        if not self.periodic_active:
            return
        if self.busy:
            self.periodic_id = self.after(1000, self.periodic_scan)
            return
        self.run(compare_in_background, (self.baseline, self.folder), "Periodic scan running…", self.periodic_comparison_ready)

    def periodic_comparison_ready(self, comparison, report):
        self.comparison_ready(comparison, report)
        if self.periodic_active:
            self.schedule_periodic()

    def compare_folder(self):
        self.run(compare_in_background, (self.baseline, self.folder), "Comparing files…", self.comparison_ready)

    def run(self, target, args, message, finished):
        self.busy = True
        self.pane.set_result(None, None, "")
        self.sync_controls()
        self.status.set(message)
        self.progress.grid(row=0, column=1, padx=(8, 0))
        self.progress.start()
        replies = SimpleQueue()
        try:
            Thread(target=target, args=(*args, replies)).start()
        except RuntimeError as error:
            replies.put((None, f"Could not start operation: {error}"))
        self.poll_id = self.after(80, self.receive, replies, finished)

    def receive(self, replies, finished):
        self.poll_id = None
        try:
            value, message = replies.get_nowait()
        except Empty:
            self.poll_id = self.after(80, self.receive, replies, finished)
            return
        self.progress.stop()
        self.progress.grid_remove()
        self.busy = False
        finished(value, message)
        self.sync_controls()

    def baseline_ready(self, baseline, message):
        self.baseline = baseline

        if baseline is None:
            self.baseline_file = None
            self.baseline_text.set("No baseline loaded")
        else:
            state = "Complete" if baseline["complete"] else "Incomplete"
            self.baseline_text.set(
                f"{self.baseline_file.name}\n{state} · {len(baseline['files'])} files"
            )

            errors = baseline["failed_files"]
            if errors:
                message += (
                    f"\n{len(errors)} errors. "
                    f"First: {errors[0]['path']} — {errors[0]['error']}"
                )

        self.status.set(message)

    def comparison_ready(self, comparison, report):
        if comparison is None:
            self.status.set(report)
            return

        self.pane.set_result(self.baseline, comparison, report)

        state = (
            "Verification incomplete"
            if incomplete(comparison)
            else "Comparison complete"
        )

        self.status.set(
            f"{state} · {comparison['summary']['total']} file results"
        )

        try:
            save_scan_history(comparison, self.folder)

        except (OSError, ValueError) as error:
            self.status.set(
                f"{self.status.get()} · History save failed: {error}"
            )

        else:
            self.status.set(
                f"{self.status.get()} · History saved"
            )

            if self.history_panel is not None:
                self.history_panel.refresh()
    def export_csv(self):
        name = filedialog.asksaveasfilename(
            parent=self, title="Save full comparison outside the monitored folder",
            initialdir=str(self.folder.parent), initialfile="hashguard-report.csv",
            defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if not name:
            return
        try:
            destination = Path(name).resolve()
            if destination == self.baseline_file.resolve():
                raise ValueError("Choose a different file from the active baseline.")
            export_comparison_csv(self.baseline, self.pane.comparison, destination)
        except (OSError, ValueError) as error:
            self.status.set(f"Could not export CSV: {error}")
        else:
            self.status.set(f"Full comparison exported to {destination.name}.")

    def destroy(self):
        self.periodic_active = False
        if self.periodic_id is not None:
            self.after_cancel(self.periodic_id)
            self.periodic_id = None
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id = None
        self.progress.stop()
        super().destroy()

def build_window(window):
    configure_window(window)
    tabs = ttk.Notebook(window)
    tabs.pack(fill="both", expand=True)

    history = ScanHistoryPanel(tabs)
    monitor = FileMonitor(tabs, history_panel=history)

    tabs.add(monitor, text="File Monitor")
    advisories = AdvisoryPanel(tabs)
    ttk.Label(advisories.refresh_button.master, text="CISA advisories",
              style="Title.TLabel").pack(side="left")
    advisories.refresh_button.pack_configure(side="right")
    advisories.refresh_button.configure(style="Action.TButton")
    advisories.articles.configure(bg=WHITE, fg=INK, font="TkDefaultFont", padx=14, pady=8,
                                 relief="flat", highlightthickness=1, highlightbackground=LINE)
    advisories.articles.tag_configure("source", foreground=TEAL, spacing3=8)
    advisories.articles.tag_bind("source", "<Enter>", lambda _e: advisories.articles.configure(cursor="hand2"))
    advisories.articles.tag_bind("source", "<Leave>", lambda _e: advisories.articles.configure(cursor="xterm"))
    tabs.add(advisories, text="Security Advisories")
    tabs.add(history, text="Scan History")


if __name__ == "__main__":
    root = tk.Tk()
    build_window(root)
    root.mainloop()
