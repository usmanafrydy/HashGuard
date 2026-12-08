"""GUI panel for viewing previous HashGuard scans."""

import tkinter as tk
from tkinter import ttk, messagebox

from src.scan_history import load_scan_history


class ScanHistoryPanel(ttk.Frame):
    """Display saved scan history and details."""

    def __init__(self, parent):
        super().__init__(parent, padding=15)

        self.history = []

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        ttk.Label(
            self,
            text="Previous Scan Results",
            style="Title.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))

        columns = (
            "timestamp",
            "folder",
            "status",
            "total",
            "added",
            "modified",
            "deleted",
        )

        self.tree = ttk.Treeview(
            self,
            columns=columns,
            show="headings",
            height=14,
        )

        headings = {
            "timestamp": "Date and Time",
            "folder": "Monitored Folder",
            "status": "Verification",
            "total": "Total",
            "added": "Added",
            "modified": "Modified",
            "deleted": "Deleted",
        }

        widths = {
            "timestamp": 155,
            "folder": 240,
            "status": 105,
            "total": 65,
            "added": 65,
            "modified": 80,
            "deleted": 70,
        }

        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(
                column,
                width=widths[column],
                anchor="w" if column in ("timestamp", "folder", "status") else "center",
            )

        self.tree.grid(row=1, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.tree.yview,
        )
        scrollbar.grid(row=1, column=1, sticky="ns")

        self.tree.configure(yscrollcommand=scrollbar.set)

        buttons = ttk.Frame(self)
        buttons.grid(row=2, column=0, sticky="ew", pady=10)

        ttk.Button(
            buttons,
            text="Refresh History",
            command=self.refresh,
        ).pack(side="left", padx=(0, 5))

        ttk.Button(
            buttons,
            text="View Details",
            command=self.view_details,
        ).pack(side="left")

        self.tree.bind("<Double-1>", lambda _event: self.view_details())

        self.status = tk.StringVar(value="Loading scan history...")
        ttk.Label(
            self,
            textvariable=self.status,
            style="Quiet.TLabel",
        ).grid(row=3, column=0, sticky="w")

        self.refresh()

    def refresh(self):
        """Reload saved scan records."""

        try:
            self.history = load_scan_history()

        except (OSError, ValueError) as error:
            self.history = []
            self.status.set(f"Could not load scan history: {error}")
            messagebox.showerror(
                "Scan History Error",
                str(error),
                parent=self,
            )
            return

        for item in self.tree.get_children():
            self.tree.delete(item)

        for index, record in reversed(list(enumerate(self.history))):
            summary = record.get("summary", {})

            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    record.get("timestamp", "")[:19].replace("T", " "),
                    record.get("folder_path", ""),
                    record.get("verification_status", "Unknown"),
                    summary.get("total", 0),
                    summary.get("added", 0),
                    summary.get("modified", 0),
                    summary.get("deleted", 0),
                ),
            )

        self.status.set(f"{len(self.history)} saved scan(s)")

    def view_details(self):
        """Show the selected scan's detailed results in a scrollable window."""

        selected = self.tree.selection()

        if not selected:
            messagebox.showinfo(
                "Select a Scan",
                "Please select a scan to view its details.",
                parent=self,
            )
            return

        record = self.history[int(selected[0])]
        summary = record.get("summary", {})
        results = record.get("results", {})

        details = [
            f"Scan ID: {record.get('scan_id', 'N/A')}",
            f"Date: {record.get('timestamp', 'N/A')}",
            f"Folder: {record.get('folder_path', 'N/A')}",
            f"Verification: {record.get('verification_status', 'Unknown')}",
            "",
            "Summary:",
        ]

        for category in (
            "total",
            "unchanged",
            "modified",
            "added",
            "deleted",
            "unverified",
        ):
            details.append(
                f"{category.capitalize()}: {summary.get(category, 0)}"
            )

        details.append("")
        details.append("File Details:")

        for category in (
            "unchanged",
            "modified",
            "added",
            "deleted",
            "unverified",
        ):
            details.append(f"\n{category.capitalize()}:")

            for item in results.get(category, []):
                if isinstance(item, dict):
                    details.append(str(item.get("path", item)))
                else:
                    details.append(str(item))

        details_window = tk.Toplevel(self)
        details_window.title("Scan Details")
        details_window.geometry("750x550")
        details_window.minsize(550, 400)
        details_window.transient(self.winfo_toplevel())

        details_window.columnconfigure(0, weight=1)
        details_window.rowconfigure(0, weight=1)

        text_area = tk.Text(
            details_window,
            wrap="word",
            padx=10,
            pady=10,
            font=("Consolas", 10),
        )
        text_area.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(10, 0),
            pady=10,
        )

        scrollbar = ttk.Scrollbar(
            details_window,
            orient="vertical",
            command=text_area.yview,
        )
        scrollbar.grid(
            row=0,
            column=1,
            sticky="ns",
            padx=(0, 10),
            pady=10,
        )

        text_area.configure(yscrollcommand=scrollbar.set)
        text_area.insert("1.0", "\n".join(details))
        text_area.configure(state="disabled")

        ttk.Button(
            details_window,
            text="Close",
            command=details_window.destroy,
        ).grid(row=1, column=0, columnspan=2, pady=(0, 10))
