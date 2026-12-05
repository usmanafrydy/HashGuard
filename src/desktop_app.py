"""HashGuard desktop interface."""

from functools import partial
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, ttk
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


def build_window(window):
    window.title("HashGuard")
    window.minsize(500, 160)

    tabs = ttk.Notebook(window)
    tabs.pack(fill="both", expand=True)

    panel = ttk.Frame(tabs, padding=20)
    tabs.add(panel, text="File Monitor")

    advisories_tab = AdvisoryPanel(tabs)
    tabs.add(advisories_tab, text="Security Advisories")

    path_text = tk.StringVar(master=window, value="No folder selected")
    status_text = tk.StringVar(master=window)
    results = SimpleQueue()
    active_baseline = None
    baseline_file = None
    last_comparison = None
    status_filter = tk.StringVar(master=window, value="All")

    def write_report(text):
        report_box.configure(state="normal")
        report_box.delete("1.0", "end")
        report_box.insert("1.0", text)
        report_box.yview_moveto(0)
        report_box.configure(state="disabled")

    def choose_folder():
        nonlocal active_baseline, baseline_file

        folder = filedialog.askdirectory(
            parent=window,
            title="Choose a folder to monitor",
            mustexist=True,
        )
        if not folder:
            return

        selected = Path(folder)
        if selected != Path(path_text.get()):
            active_baseline = None
            baseline_file = None
            path_text.set(str(selected))
            status_text.set("No active baseline.")
            clear_comparison()
            compare_button.state(["disabled"])

        create_button.state(["!disabled"])
        load_button.state(["!disabled"])

    def show_baseline_result(baseline, message):
        nonlocal active_baseline
        active_baseline = baseline

        if active_baseline is None:
            message += "\nNo active baseline."
        else:
            state = "Complete" if active_baseline["complete"] else "Incomplete"
            files = active_baseline["files"]
            failures = active_baseline["failed_files"]
            message += (
                f"\n{state} | Files recorded: {len(files)}"
                f" | Errors: {len(failures)}"
            )
            if failures:
                first = failures[0]
                message += f"\nFirst error: {first['path']} - {first['error']}"

        status_text.set(message)

    def show_comparison_result(comparison, report_or_error):
        nonlocal last_comparison

        if comparison is None:
            status_text.set(report_or_error)
            return

        last_comparison = comparison
        filter_box.configure(state="readonly")
        export_button.state(["!disabled"])
        write_report(report_or_error)

        summary = comparison["summary"]
        if (
            not comparison["baseline_complete"]
            or not comparison["current_scan_complete"]
            or summary["unverified"] > 0
        ):
            message = "Verification is incomplete."
        else:
            message = "Comparison finished."

        status_text.set(f"{message} File results: {summary['total']}.")

    def wait_for_result(on_result):
        try:
            value, message = results.get_nowait()
        except Empty:
            window.after(100, wait_for_result, on_result)
            return

        on_result(value, message)

        for button in (choose_button, create_button, load_button):
            button.state(["!disabled"])

        compare_button.state(
            ["!disabled"] if active_baseline is not None else ["disabled"]
        )

    def run_job(target, arguments, progress, on_result):
        clear_comparison()

        for button in (choose_button, create_button, load_button, compare_button):
            button.state(["disabled"])

        status_text.set(progress)

        try:
            worker = Thread(target=target, args=(*arguments, results))
            worker.start()
        except RuntimeError as error:
            results.put((None, f"Could not start operation: {error}"))

        window.after(100, wait_for_result, on_result)

    def run_baseline_job(target, filename, progress):
        nonlocal active_baseline, baseline_file

        active_baseline = None
        baseline_file = Path(filename)
        folder = Path(path_text.get())
        run_job(target, (folder, baseline_file), progress, show_baseline_result)

    def start_baseline():
        folder = Path(path_text.get())

        filename = filedialog.asksaveasfilename(
            parent=window,
            title="Save a new baseline outside the monitored folder",
            initialdir=str(folder.parent),
            initialfile="hashguard-baseline.json",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
            confirmoverwrite=False,
        )
        if not filename:
            return

        rules = [
            line.strip()
            for line in exclusions_input.get("1.0", "end-1c").splitlines()
            if line.strip()
        ]

        run_baseline_job(
            partial(save_in_background, exclusions=rules),
            filename,
            "Scanning files and saving the baseline...",
        )

    def choose_baseline_file():
        folder = Path(path_text.get())

        filename = filedialog.askopenfilename(
            parent=window,
            initialdir=str(folder.parent),
            title="Load a saved HashGuard baseline",
            filetypes=[("JSON files", "*.json")],
        )
        if not filename:
            return

        run_baseline_job(
            load_in_background,
            filename,
            "Checking the baseline...",
        )

    def start_comparison():
        if active_baseline is None:
            return

        folder = Path(path_text.get())
        run_job(
            compare_in_background,
            (active_baseline, folder),
            "Comparing files...",
            show_comparison_result,
        )

    def clear_comparison():
        nonlocal last_comparison

        last_comparison = None
        status_filter.set("All")
        filter_box.configure(state="disabled")
        export_button.state(["disabled"])
        write_report("")

    def apply_filter(_event=None):
        if last_comparison is None:
            return

        selection = status_filter.get()
        key = None if selection == "All" else selection.lower()
        write_report(
            format_report(active_baseline, last_comparison, status_filter=key)
        )

    def export_csv():
        if last_comparison is None:
            return

        filename = filedialog.asksaveasfilename(
            parent=window,
            title="Save full comparison outside the monitored folder",
            initialdir=str(Path(active_baseline["root_path"]).parent),
            initialfile="hashguard-report.csv",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not filename:
            return

        try:
            destination = Path(filename).resolve()
            if baseline_file is not None and destination == baseline_file.resolve():
                raise ValueError("Choose a different file from the active baseline.")

            export_comparison_csv(active_baseline, last_comparison, destination)
        except (OSError, ValueError) as error:
            status_text.set(f"Could not export CSV: {error}")
        else:
            status_text.set(f"Full comparison exported to {destination.name}.")

    ttk.Label(panel, text="Selected folder").pack(anchor="w")

    ttk.Label(
        panel,
        textvariable=path_text,
        wraplength=460,
        justify="left",
    ).pack(anchor="w", pady=(4, 12))

    choose_button = ttk.Button(
        panel,
        text="Choose Folder",
        command=choose_folder,
    )
    choose_button.pack(anchor="w")

    ttk.Label(
        panel,
        text="Exclusions for new baselines (one rule per line)",
    ).pack(anchor="w", pady=(6, 0))

    exclusions_input = tk.Text(panel, height=2, width=40)
    exclusions_input.pack(fill="x")

    create_button = ttk.Button(
        panel,
        text="Create Baseline",
        command=start_baseline,
        state="disabled",
    )
    create_button.pack(anchor="w", pady=6)

    load_button = ttk.Button(
        panel,
        text="Load Baseline",
        command=choose_baseline_file,
        state="disabled",
    )
    load_button.pack(anchor="w", pady=(0, 6))

    compare_button = ttk.Button(
        panel,
        text="Compare",
        command=start_comparison,
        state="disabled",
    )
    compare_button.pack(anchor="w", pady=(0, 6))

    ttk.Label(
        panel,
        textvariable=status_text,
        wraplength=460,
        justify="left",
    ).pack(anchor="w")

    actions = ttk.Frame(panel)
    actions.pack(fill="x", pady=(6, 0))

    ttk.Label(actions, text="Show files").pack(side="left")

    filter_box = ttk.Combobox(
        actions,
        textvariable=status_filter,
        state="disabled",
        width=12,
        values=["All"] + [label for _, label in STATUS_LABELS],
    )
    filter_box.pack(side="left", padx=6)
    filter_box.bind("<<ComboboxSelected>>", apply_filter)

    export_button = ttk.Button(
        actions,
        text="Export Full CSV",
        command=export_csv,
        state="disabled",
    )
    export_button.pack(side="left")

    report_box = ScrolledText(
        panel, wrap="word", width=64, height=12, state="disabled"
    )
    report_box.pack(fill="both", expand=True, pady=(8, 0))


if __name__ == "__main__":
    root = tk.Tk()
    build_window(root)
    root.mainloop()