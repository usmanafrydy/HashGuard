"""Save and load previous HashGuard scan results."""

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path


def get_history_path():
    """Return the project data folder location."""

    project_root = Path(__file__).resolve().parent.parent
    data_folder = project_root / "data"

    return data_folder / "scan_history.json"


def load_scan_history(history_path=None):
    """Load previously saved scan records."""

    path = Path(history_path) if history_path else get_history_path()

    if not path.exists():
        return []

    try:
        with path.open("r", encoding="utf-8") as file:
            history = json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(
            "Scan history file contains invalid JSON."
        ) from error

    if not isinstance(history, list):
        raise ValueError(
            "Scan history must contain a list of records."
        )

    return history


def save_scan_history(comparison, folder_path, history_path=None):
    """Save one completed comparison to scan history."""

    if not isinstance(comparison, dict):
        raise ValueError("A valid comparison result is required.")

    results = comparison.get("results")

    if not isinstance(results, dict):
        raise ValueError("Comparison results are missing or invalid.")

    categories = [
        "unchanged",
        "modified",
        "added",
        "deleted",
        "unverified",
    ]

    for category in categories:
        if category not in results or not isinstance(results[category], list):
            raise ValueError("Comparison results are incomplete or invalid.")

    summary = comparison.get("summary")

    if not isinstance(summary, dict):
        raise ValueError("Comparison summary is missing or invalid.")

    record = {
        "scan_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "folder_path": str(Path(folder_path).resolve()),
        "results": {
            category: list(results[category])
            for category in categories
        },
        "summary": summary.copy(),
        "baseline_complete": bool(comparison.get("baseline_complete", False)),
        "current_scan_complete": bool(comparison.get("current_scan_complete", False)),
        "verification_status": (
            "Complete"
            if (
                comparison.get("baseline_complete", False)
                and comparison.get("current_scan_complete", False)
            )
            else "Incomplete"
        ),
    }

    path = Path(history_path) if history_path else get_history_path()

    path.parent.mkdir(parents=True, exist_ok=True)

    history = load_scan_history(path)
    history.append(record)

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)
            json.dump(history, temporary_file, indent=4)

        os.replace(temporary_path, path)

    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

    return record