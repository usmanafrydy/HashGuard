"""Format HashGuard comparison results as readable text."""


STATUS_LABELS = (
    ("added", "Added"),
    ("modified", "Modified"),
    ("deleted", "Deleted"),
    ("unchanged", "Unchanged"),
    ("unverified", "Unverified"),
)


def format_report(baseline, comparison, *, status_filter=None):
    """Build a report from a baseline and a completed comparison.

    The optional lowercase status filter applies to the file list.
    The summary, verification warning, and errors describe the full scan.
    """
    if status_filter is not None and status_filter not in dict(STATUS_LABELS):
        raise ValueError(f"Unknown status filter: {status_filter}")

    baseline_status = (
        "Complete" if comparison["baseline_complete"] else "Incomplete"
    )
    current_status = (
        "Complete" if comparison["current_scan_complete"] else "Incomplete"
    )

    lines = [
        "HashGuard Scan Report",
        "====================",
        f"Folder: {baseline['root_path']}",
        f"Baseline created: {baseline['created_at']}",
        f"Algorithm: {baseline['algorithm']}",
        f"Baseline: {baseline_status}",
        f"Current scan: {current_status}",
    ]

    if (
        not comparison["baseline_complete"]
        or not comparison["current_scan_complete"]
        or comparison["summary"]["unverified"] > 0
    ):
        lines.extend([
            "",
            "WARNING: Verification is incomplete.",
            "Some files or locations could not be checked reliably.",
        ])

    lines.extend(["", "Summary"])

    for status, label in STATUS_LABELS:
        lines.append(f"  {label}: {comparison['summary'][status]}")

    lines.append(f"  Total file results: {comparison['summary']['total']}")

    lines.extend(["", "File results"])
    has_results = False

    for status, label in STATUS_LABELS:
        if status_filter is not None and status != status_filter:
            continue

        for relative_path in sorted(comparison["results"][status]):
            lines.append(f"  {label}: {relative_path}")
            has_results = True

    if not has_results:
        if status_filter is None:
            lines.append("  No file results are available.")
        else:
            lines.append(f"  No files with status {status_filter}.")

    error_groups = (
        ("Baseline errors", baseline["failed_files"]),
        ("Current scan errors", comparison["current_scan"]["failed_files"]),
    )

    for title, errors in error_groups:
        lines.extend(["", title])

        if not errors:
            lines.append("  None.")
            continue

        for error in errors:
            path = error["path"]
            if path == ".":
                path = "[selected folder]"

            lines.append(f"  {path}: {error['error']}")

    return "\n".join(lines) + "\n"