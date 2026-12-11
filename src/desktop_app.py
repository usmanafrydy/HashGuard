"""HashGuard desktop interface."""

from functools import partial
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from src.advisory_panel import AdvisoryPanel
from src.baseline_manager import (
    create_baseline,
    load_baseline,
    save_baseline,
    validate_baseline,
)
from src.baseline_history import (list_baseline_versions, save_baseline_version, load_baseline_version)
from src.change_detector import compare_folder_with_baseline
from src.csv_exporter import export_comparison_csv
from src.desktop_theme import (
    ActivityStrip, BG, EDGE, HoverButton, LAYER, MINT, MUTED, PANEL, SOFT,
    STATUS, ScanSignal, StatusTile, TEXT, VIOLET, mix, rounded, shield, theme_for,
)
from src.package_panel import PackagePanel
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



def load_version_in_background(folder, version, results):
    """Load a selected managed baseline version in the background."""
    try:
        baseline = load_baseline_version(folder, version)
        version_info = next(
            item
            for item in list_baseline_versions(folder)
            if item["version"] == version
        )
    except Exception as error:
        results.put(
            (None, f"Could not load baseline version {version}: {error}")
        )
    else:
        payload = {
            "baseline": baseline,
            "version_info": version_info,
        }
        results.put(
            (payload, f"Baseline Version {version} loaded successfully.")
        )


def save_version_in_background(folder, results, *, exclusions=None):
    """Create and save a new managed baseline version in the background."""
    try:
        baseline = create_baseline(folder, exclusions=exclusions)
        version_info = save_baseline_version(baseline, folder)
    except Exception as error:
        message = f"Could not save baseline version: {error}"
        for note in getattr(error, "__notes__", ()):
            message += f"\n{note}"
        results.put((None, message))
    else:
        payload = {
            "baseline": baseline,
            "version_info": version_info,
        }
        message = f"Baseline Version {version_info['version']} saved successfully."
        results.put((payload, message))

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


PAGE_SIZE = 80


def set_enabled(widget, enabled):
    widget.state(["!disabled"] if enabled else ["disabled"])


def incomplete(comparison):
    return (not comparison["baseline_complete"] or not comparison["current_scan_complete"]
            or comparison["summary"]["unverified"] > 0)


def text_dialog(parent, title, contents):
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.configure(bg=BG)
    dialog.transient(parent.winfo_toplevel())
    dialog.geometry(f"{min(780, dialog.winfo_screenwidth()-40)}x400")
    ttk.Label(dialog, text=title, style="Title.TLabel").pack(anchor="w", padx=16, pady=(12, 5))
    text = ScrolledText(dialog, wrap="word", width=45, height=8, padx=12, pady=10,
                        relief="flat", bg=PANEL, fg=TEXT, font=(theme_for(parent).mono, 10))
    text.pack(fill="both", expand=True, padx=16, pady=6)
    text.insert("1.0", contents)
    text.configure(state="disabled")
    HoverButton(dialog, "Close", dialog.destroy).pack(anchor="e", padx=16, pady=(0, 9))
    dialog.bind("<Escape>", lambda _e: dialog.destroy())
    text.focus_set()


def hash_dialog(parent, path, status, previous, current):
    """Display exactly the hashes from the two scans."""
    dialog = tk.Toplevel(parent)
    dialog.title("File hashes")
    dialog.configure(bg=BG)
    dialog.transient(parent.winfo_toplevel())
    dialog.geometry(f"{min(740, dialog.winfo_screenwidth()-40)}x350")
    theme = theme_for(parent)
    wrap = min(650, dialog.winfo_screenwidth()-85)
    tk.Label(dialog, text=path, bg=BG, fg=TEXT, wraplength=wrap, justify="left",
             font=(theme.family, 14, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
    tk.Label(dialog, text=status, bg=BG, fg=STATUS[status.lower()],
             font=(theme.family, 10, "bold")).pack(anchor="w", padx=16)
    for label, value in (("Baseline SHA-256", previous), ("Current SHA-256", current)):
        box = ttk.Frame(dialog, style="Panel.TFrame", padding=(12, 6))
        box.pack(fill="x", padx=16, pady=(8, 0))
        ttk.Label(box, text=label, style="Note.TLabel").pack(anchor="w")
        field = ttk.Entry(box, font=(theme.mono, 10))
        field.insert(0, value or "No hash recorded")
        field.state(["readonly"])
        field.pack(fill="x", pady=(3, 0))
    close = HoverButton(dialog, "Close", dialog.destroy)
    close.pack(side="bottom", anchor="e", padx=16, pady=9)
    dialog.bind("<Escape>", lambda _e: dialog.destroy())
    close.focus_set()


def status_dot(master, color):
    image = tk.PhotoImage(master=master, width=14, height=14)
    for y in range(14):
        for x in range(14):
            radius = (x-6.5)**2 + (y-6.5)**2
            if radius <= 30:
                image.put(color if radius < 13 else mix(PANEL, color, .40), (x, y))
    return image


class ComparisonPane(ttk.Frame):
    """Filtered views of a single, complete comparison."""

    def __init__(self, parent, export):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self.baseline = self.comparison = None
        self.report = ""
        self.records = []
        self.matches = []
        self.page = 0
        self.pending = None
        self.hover_row = None
        self.filter = tk.StringVar(self, "all")
        self.query = tk.StringVar(self)

        head = ttk.Frame(self)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        ttk.Label(head, text="File results", style="Title.TLabel").pack(side="left")
        self.export_button = HoverButton(head, "Export Full CSV", export)
        self.export_button.pack(side="right")

        filters = ttk.Frame(self)
        filters.grid(row=1, column=0, sticky="ew", pady=(3, 8))
        self.tiles = {}
        for i, (key, label) in enumerate((("all", "All"), *STATUS_LABELS)):
            filters.columnconfigure(i, weight=1, uniform="filters")
            tile = StatusTile(filters, key, label, self.select_filter)
            tile.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 2, 0))
            self.tiles[key] = tile

        sheet = tk.Frame(self, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        sheet.grid(row=2, column=0, sticky="nsew")
        sheet.columnconfigure(0, weight=1)
        sheet.rowconfigure(1, weight=1)
        tools = ttk.Frame(sheet, style="Panel.TFrame", padding=(9, 7))
        tools.grid(row=0, column=0, sticky="ew")
        ttk.Label(tools, text="Find path", style="Note.TLabel").pack(side="left", padx=(0, 7))
        self.search = ttk.Entry(tools, textvariable=self.query, width=12)
        self.search.pack(side="left", fill="x", expand=True)
        self.detail = HoverButton(tools, "View hashes", self.inspect_file)
        self.detail.pack(side="right", padx=(7, 0))

        table = ttk.Frame(sheet, style="Panel.TFrame")
        table.grid(row=1, column=0, sticky="nsew")
        self.tree = ttk.Treeview(table, columns=("path", "status"), displaycolumns=("path",),
                                 selectmode="browse", show="tree headings", height=4)
        self.tree.heading("#0", text="Status", anchor="w")
        self.tree.heading("path", text="Relative file path", anchor="w")
        self.tree.column("#0", width=128, minwidth=98, stretch=False)
        self.tree.column("path", width=200, minwidth=60)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.dots = {key: status_dot(self, STATUS[key]) for key, _ in STATUS_LABELS}
        self.tree.tag_configure("hover", background="#243447")
        self.tree.tag_configure("stripe", background="#182230")
        self.tree.bind("<Motion>", self.row_hover)
        self.tree.bind("<Leave>", lambda _e: self.mark_row(""))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: set_enabled(self.detail, bool(self.tree.selection())))
        self.tree.bind("<Return>", self.inspect_file)
        self.tree.bind("<Double-1>", self.double_click)
        self.signal = ScanSignal(table)

        self.errors = ScrolledText(sheet, height=2, width=15, wrap="word", padx=6, pady=3,
                                   bg="#372c24", fg="#ffdaac", relief="flat", font="TkDefaultFont")
        self.errors.grid(row=2, column=0, sticky="ew", padx=4)
        footer = ttk.Frame(sheet, style="Panel.TFrame", padding=(8, 5))
        footer.grid(row=3, column=0, sticky="ew")
        self.count = ttk.Label(footer, style="Note.TLabel")
        self.count.pack(side="left")
        self.next = HoverButton(footer, "Next", lambda: self.show_page(self.page+1), "quiet")
        self.previous = HoverButton(footer, "Previous", lambda: self.show_page(self.page-1), "quiet")
        self.full = HoverButton(footer, "Full report", lambda: text_dialog(self, "Full scan report", self.report))
        for button in (self.next, self.previous, self.full):
            button.pack(side="right", padx=(4, 0))
        self.query.trace_add("write", lambda *_: self.first_page())
        self.set_result(None, None, "")

    def select_filter(self, key):
        if self.comparison is None:
            return
        self.filter.set(key)
        for name, tile in self.tiles.items():
            tile.selected = name == key
            tile.draw()
        self.first_page()

    def set_result(self, baseline, comparison, report):
        self.baseline, self.comparison, self.report = baseline, comparison, report
        self.records = []
        if comparison is not None:
            self.records = sorted((path, key, label) for key, label in STATUS_LABELS
                                  for path in comparison["results"][key])
        self.filter.set("all")
        for key, tile in self.tiles.items():
            tile.selected = key == "all" and comparison is not None
            counts = comparison["summary"] if comparison is not None else {}
            tile.populate(counts.get("total" if key == "all" else key), counts.get("total", 0))
        for widget in (self.search, self.full, self.export_button):
            set_enabled(widget, comparison is not None)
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

    def set_busy(self, message):
        self.pending = message
        self.show_page(0)

    def first_page(self):
        query = self.query.get().casefold()
        status = self.filter.get()
        self.matches = [row for row in self.records if (status == "all" or row[1] == status)
                        and query in row[0].casefold()]
        self.show_page(0)

    def show_page(self, page):
        size = len(self.matches)
        self.page = max(0, min(page, max(0, (size-1)//PAGE_SIZE)))
        start = self.page*PAGE_SIZE
        self.mark_row("")
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        for i, (path, key, label) in enumerate(self.matches[start:start+PAGE_SIZE]):
            self.tree.insert("", "end", text=label, image=self.dots[key], values=(path, label),
                             tags=("stripe",) if i % 2 else ())
        self.tree.yview_moveto(0)
        set_enabled(self.detail, False)
        set_enabled(self.previous, self.page > 0)
        set_enabled(self.next, start + PAGE_SIZE < size)
        self.count.configure(text=f"{start+1}–{min(start+PAGE_SIZE, size)} of {size} files" if size else "")
        if size:
            self.signal.hide()
        elif self.pending:
            self.signal.show("busy", self.pending)
        elif self.comparison is None:
            self.signal.show("empty", "Compare a folder to see its files.")
        else:
            self.signal.show("empty", "No files match this view." if self.records else "No files in this comparison.")

    def row_hover(self, event):
        row = self.tree.identify_row(event.y) if self.tree.identify_region(event.x, event.y) in ("tree", "cell") else ""
        self.mark_row(row)

    def mark_row(self, row):
        if row == self.hover_row:
            return
        if self.hover_row and self.tree.exists(self.hover_row):
            tags = self.tree.item(self.hover_row, "tags")
            self.tree.item(self.hover_row, tags=tuple(t for t in tags if t != "hover"))
        self.hover_row = row
        if row:
            self.tree.item(row, tags=("hover", *self.tree.item(row, "tags")))
        self.tree.configure(cursor="hand2" if row else "")

    def double_click(self, event):
        row = self.tree.identify_row(event.y)
        if row and self.tree.identify_region(event.x, event.y) in ("tree", "cell"):
            self.tree.selection_set(row)
            self.inspect_file()
            return "break"

    def inspect_file(self, _event=None):
        selected = self.tree.selection()
        if selected and self.comparison is not None:
            row = selected[0]
            path = self.tree.set(row, "path")
            hash_dialog(self, path, self.tree.set(row, "status"), self.baseline["files"].get(path),
                        self.comparison["current_scan"]["files"].get(path))
        return "break"


class FileMonitor(ttk.Frame):
    """Keep the chosen folder, trusted baseline and most recent comparison together."""

    def __init__(self, parent, history_panel=None):
        super().__init__(parent, padding=(15, 12))
        self.history_panel = history_panel
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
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
        theme = theme_for(self)

        side = tk.Frame(self, bg=PANEL, highlightbackground=EDGE, highlightthickness=1, padx=13, pady=10)
        side.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 14))
        side.columnconfigure(0, weight=1)
        ttk.Label(side, text="Scan setup", style="PanelTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(side, text="Monitored folder", style="Note.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 3))
        self.folder_entry = ttk.Entry(side, textvariable=self.folder_text, state="readonly", width=23)
        self.folder_entry.grid(row=2, column=0, sticky="ew")
        self.choose = HoverButton(self, "Choose Folder", self.choose_folder)
        self.choose.grid(in_=side, row=3, column=0, sticky="ew", pady=(4, 8))

        ttk.Label(side, text="Exclusions for new baselines", style="Note.TLabel").grid(row=4, column=0, sticky="w")
        self.rules = tk.Text(side, width=21, height=2, font=(theme.mono, 9), padx=6, pady=3,
                             wrap="none", relief="flat", bg=BG, fg=TEXT, insertbackground=MINT,
                             highlightbackground=EDGE, highlightcolor=VIOLET, highlightthickness=1, undo=True)
        self.rules.grid(row=5, column=0, sticky="ew", pady=3)
        self.rules.bind("<Tab>", self.leave_rules)
        ttk.Label(side, text="One rule per line, e.g. *.log or cache/", style="Note.TLabel").grid(row=6, column=0, sticky="w")
        ttk.Separator(side).grid(row=7, column=0, sticky="ew", pady=8)
        ttk.Label(side, text="Reference baseline", style="Panel.TLabel").grid(row=8, column=0, sticky="w")
        self.reference = ttk.Label(side, textvariable=self.baseline_text, style="Note.TLabel",
                                   width=24, anchor="w")
        self.reference.grid(row=9, column=0, sticky="ew", pady=(2, 6))
        buttons = ttk.Frame(side, style="Panel.TFrame")
        buttons.grid(row=10, column=0, sticky="ew")
        self.create = HoverButton(buttons, "Create Baseline", self.create_baseline)
        self.load = HoverButton(buttons, "Load Baseline", self.load_baseline)
        self.create.pack(side="left", fill="x", expand=True, padx=(0, 2))
        self.load.pack(side="left", fill="x", expand=True, padx=(2, 0))

        self.version_history_button = HoverButton(
            side, "Version History", self.show_version_history
        )
        self.version_history_button.grid(
            row=11, column=0, sticky="ew", pady=(6, 0)
        )

        self.compare = HoverButton(side, "Compare", self.compare_folder, "primary")
        self.compare.grid(row=12, column=0, sticky="ew", pady=(6, 0))

        schedule = ttk.Frame(self, style="Panel.TFrame", padding=(9, 5))
        schedule.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        schedule.columnconfigure(0, weight=1)
        ttk.Label(schedule, text="Periodic scanning", style="Panel.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(schedule, text="Interval (minutes)", style="Note.TLabel").grid(row=0, column=1, padx=(4, 5))
        self.interval_spin = ttk.Spinbox(schedule, from_=1, to=1440, textvariable=self.interval,
                                         width=5, style="Interval.TSpinbox")
        self.interval_spin.grid(row=0, column=2, sticky="e")
        self.periodic_start = HoverButton(schedule, "Start", self.start_periodic)
        self.periodic_start.grid(row=0, column=3, padx=(8, 3))
        self.periodic_stop = HoverButton(schedule, "Stop", self.stop_periodic)
        self.periodic_stop.grid(row=0, column=4)
        ttk.Label(schedule, textvariable=self.periodic_status, style="Note.TLabel").grid(
            row=1, column=0, columnspan=5, sticky="w", pady=(2, 0))

        self.pane = ComparisonPane(self, self.export_csv)
        self.pane.grid(row=0, column=1, sticky="nsew")
        footer = ttk.Frame(self)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(7, 0))
        footer.columnconfigure(0, weight=1)
        self.feedback = ttk.Label(footer, textvariable=self.status, style="Muted.TLabel", anchor="w")
        self.feedback.grid(row=0, column=0, sticky="ew")
        self.feedback.bind("<Configure>", lambda e: self.feedback.configure(wraplength=max(100,e.width-2)))
        self.progress = ActivityStrip(footer)
        self.sync_controls()

    def leave_rules(self, _event):
        self.rules.tk_focusNext().focus_set()
        return "break"

    def sync_controls(self):
        can_change_setup = not self.busy and not self.periodic_active
        set_enabled(self.choose, can_change_setup)
        for button in (self.create, self.load, self.version_history_button):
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
        rules = [
            line.strip()
            for line in self.rules.get("1.0", "end-1c").splitlines()
            if line.strip()
        ]
        self.run(
            partial(save_version_in_background, exclusions=rules),
            (self.folder,),
            "Creating new baseline version...",
            self.version_baseline_ready,
        )

    def show_version_history(self):
        if self.folder is None:
            return

        if (
            hasattr(self, "version_history_window")
            and self.version_history_window.winfo_exists()
        ):
            self.version_history_window.lift()
            return

        window = tk.Toplevel(self)
        self.version_history_window = window
        window.title("Baseline Version History")
        window.geometry("760x430")
        window.minsize(620, 350)
        window.transient(self)

        container = ttk.Frame(window, padding=12)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(2, weight=1)

        ttk.Label(
            container,
            text="Baseline Version History",
            font=("Segoe UI", 14, "bold"),
        ).grid(row=0, column=0, sticky="w")

        ttk.Label(
            container,
            text=f"Monitored folder: {self.folder}",
            wraplength=700,
        ).grid(row=1, column=0, sticky="w", pady=(5, 12))

        table_frame = ttk.Frame(container)
        table_frame.grid(row=2, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        columns = ("version", "created", "status", "files")
        tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
            height=10,
        )

        tree.heading("version", text="Version")
        tree.heading("created", text="Created")
        tree.heading("status", text="Status")
        tree.heading("files", text="Files")

        tree.column("version", width=100, anchor="center")
        tree.column("created", width=260, anchor="center")
        tree.column("status", width=130, anchor="center")
        tree.column("files", width=90, anchor="center")

        scrollbar = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=tree.yview,
        )
        tree.configure(yscrollcommand=scrollbar.set)

        tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        self.version_history_tree = tree

        def refresh_versions():
            tree.delete(*tree.get_children())

            try:
                versions = list_baseline_versions(self.folder)
            except Exception as error:
                messagebox.showerror(
                    "Version History Error",
                    f"Could not read baseline history:\n{error}",
                    parent=window,
                )
                return

            for item in versions:
                if item["error"] is not None:
                    created = "N/A"
                    status = "Corrupted"
                    file_count = "N/A"
                else:
                    created = item["created_at"].replace("T", " ")
                    created = created[:19]
                    status = (
                        "Complete" if item["complete"] else "Incomplete"
                    )
                    file_count = item["file_count"]

                tree.insert(
                    "",
                    "end",
                    iid=str(item["version"]),
                    values=(
                        f"Version {item['version']}",
                        created,
                        status,
                        file_count,
                    ),
                )

            if not versions:
                self.status.set("No saved baseline versions found for this folder.")

        self.refresh_version_history = refresh_versions

        buttons = ttk.Frame(container)
        buttons.grid(row=3, column=0, sticky="e", pady=(12, 0))

        HoverButton(
            buttons,
            "Refresh",
            refresh_versions,
            "secondary",
        ).pack(side="left", padx=4)

        HoverButton(
            buttons,
            "Load Selected Version",
            self.load_selected_version,
            "primary",
        ).pack(side="left", padx=4)

        HoverButton(
            buttons,
            "Close",
            window.destroy,
            "quiet",
        ).pack(side="left", padx=4)

        tree.bind(
            "<Double-1>",
            lambda _event: self.load_selected_version(),
        )

        refresh_versions()

    def load_selected_version(self):
        tree = getattr(self, "version_history_tree", None)

        if tree is None or not tree.winfo_exists():
            return

        selection = tree.selection()
        if not selection:
            messagebox.showwarning(
                "Select a Version",
                "Please select a baseline version first.",
                parent=self,
            )
            return

        try:
            version = int(selection[0])
        except ValueError:
            messagebox.showerror(
                "Invalid Selection",
                "The selected version number is invalid.",
                parent=self,
            )
            return

        window = getattr(self, "version_history_window", None)

        if window is not None and window.winfo_exists():
            window.destroy()

        self.run(
            load_version_in_background,
            (self.folder, version),
            f"Loading Baseline Version {version}...",
            self.version_baseline_ready,
        )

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
        self.pane.set_busy(message)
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
        self.pane.set_busy(None)
        finished(value, message)
        self.sync_controls()

    def version_baseline_ready(self, payload, message):
        if payload is None:
            self.status.set(message)
            return

        baseline = payload["baseline"]
        info = payload["version_info"]

        self.baseline = baseline
        self.baseline_file = Path(info["path"])

        state = "Complete" if info["complete"] else "Incomplete"
        self.baseline_text.set(
            f"Version {info['version']}\n"
            f"{state} | {info['file_count']} files"
        )

        errors = baseline["failed_files"]
        if errors:
            message += (
                f"\n{len(errors)} errors. "
                f"First: {errors[0]['path']} - {errors[0]['error']}"
            )

        self.status.set(message)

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


def configure_window(window):
    theme = theme_for(window)
    window.title("HashGuard")
    window.configure(bg=BG)
    width = min(1160, window.winfo_screenwidth()-32)
    height = min(760, window.winfo_screenheight()-76)
    window.geometry(f"{width}x{height}")
    window.minsize(min(790, width), min(505, height))
    return theme


def build_window(window):
    theme = configure_window(window)
    header = tk.Frame(window, bg=PANEL, padx=12, pady=7)
    header.pack(fill="x")
    mark = tk.Canvas(header, width=43, height=43, bg=PANEL, highlightthickness=0)
    mark.pack(side="left", padx=(0, 7))
    rounded(mark, 2, 2, 41, 41, 10, fill="#203448", outline="#345266")
    shield(mark, 22, 21, .94)
    brand = tk.Frame(header, bg=PANEL)
    brand.pack(side="left")
    tk.Label(brand, text="HashGuard", font=(theme.family, 17, "bold"), bg=PANEL, fg=TEXT).pack(anchor="w")
    tk.Label(brand, text="File integrity monitor", font=(theme.family, 9), bg=PANEL, fg=SOFT).pack(anchor="w")
    tk.Frame(window, bg=EDGE, height=1).pack(fill="x")

    tabs = ttk.Notebook(window, style="Hidden.TNotebook", takefocus=False)
    tabs.pack(fill="both", expand=True)
    history = ScanHistoryPanel(tabs)
    monitor = FileMonitor(tabs, history_panel=history)
    pages = (("File Monitor", monitor), ("Security Advisories", AdvisoryPanel(tabs)),
             ("Package Check", PackagePanel(tabs)), ("Scan History", history))
    for label, panel in pages:
        tabs.add(panel, text=label)
    tabs.enable_traversal()

    navigation = tk.Frame(header, bg=PANEL)
    navigation.pack(side="left", padx=(8, 0))
    nav_buttons = []

    def paint_tab(button, panel, hovered=False):
        active = str(panel) == tabs.select()
        color = LAYER if active or hovered else PANEL
        ink = MINT if active else TEXT if hovered else SOFT
        button.configure(bg=color, fg=ink, activebackground=LAYER, activeforeground=ink)

    for i, (label, panel) in enumerate(pages):
        navigation.columnconfigure(i, uniform="tabs", weight=1)
        button = tk.Button(navigation, text=label, command=lambda tab=panel: tabs.select(tab),
                           font=(theme.family, 9, "bold"), bg=PANEL, fg=SOFT,
                           activebackground=LAYER, activeforeground=TEXT, bd=0, relief="flat",
                           highlightthickness=1, highlightbackground=PANEL, highlightcolor=VIOLET,
                           padx=3, pady=4, takefocus=True, cursor="hand2")
        button.grid(row=0, column=i, sticky="ew", padx=1)
        button.bind("<Enter>", lambda _e, b=button, p=panel: paint_tab(b, p, True))
        button.bind("<Leave>", lambda _e, b=button, p=panel: paint_tab(b, p))
        nav_buttons.append(button)
    track = tk.Frame(navigation, bg=EDGE, height=2)
    track.grid(row=1, column=0, columnspan=len(pages), sticky="ew")
    indicator = tk.Frame(track, bg=MINT)
    position = 0.0

    def move_indicator(value):
        nonlocal position
        position = value
        indicator.place(relx=value, rely=0, relwidth=1/len(pages), relheight=1)

    def sync_tab(_event=None):
        index = tabs.index(tabs.select())
        for button, (_, panel) in zip(nav_buttons, pages):
            paint_tab(button, panel)
        start, end = position, index/len(pages)
        if start == end:
            theme.motion.stop(track, "tab")
            move_indicator(end)
        else:
            theme.motion.animate(track, "tab", lambda t: move_indicator(start+(end-start)*t), .20)

    def toggle_motion():
        theme.motion.set_enabled(not theme.motion.enabled)
        motion_button.configure(text="Motion on" if theme.motion.enabled else "Motion off")

    motion_button = HoverButton(header, "Motion on", toggle_motion, "secondary")
    motion_button.pack(side="right")
    tabs.bind("<<NotebookTabChanged>>", sync_tab)
    sync_tab()

    def focus_search(_event):
        if tabs.select() == str(monitor) and monitor.pane.search.instate(["!disabled"]):
            monitor.pane.search.focus_set()
            monitor.pane.search.selection_range(0, "end")
            return "break"

    window.bind("<Control-f>", focus_search, add="+")


if __name__ == "__main__":
    root = tk.Tk()
    build_window(root)
    root.mainloop()
