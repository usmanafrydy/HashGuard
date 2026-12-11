"""Manage version history for HashGuard baselines."""

import hashlib
import os
import re
from pathlib import Path

from src.baseline_manager import (
    load_baseline,
    save_baseline,
    validate_baseline,
)


VERSION_PATTERN = re.compile(r"^baseline_v(\d{6,})\.json$")


def get_baseline_storage_path():
    """Return the default baseline storage directory."""

    return Path.home() / ".hashguard" / "baselines"


def get_folder_identifier(folder_path):
    """Generate a stable identifier for a monitored folder."""

    folder = Path(folder_path).resolve()
    normalized_path = os.path.normcase(str(folder))

    return hashlib.sha256(
        normalized_path.encode("utf-8")
    ).hexdigest()


def get_folder_history_path(folder_path, storage_path=None):
    """Return the version-history directory for one monitored folder."""

    storage = (
        Path(storage_path)
        if storage_path is not None
        else get_baseline_storage_path()
    )

    folder_id = get_folder_identifier(folder_path)

    return storage / folder_id


def list_baseline_versions(folder_path, storage_path=None):
    """List saved versions, reporting corrupted files individually."""

    history_path = get_folder_history_path(
        folder_path,
        storage_path,
    )

    if not history_path.exists():
        return []

    versions = []

    for file_path in history_path.iterdir():
        if not file_path.is_file():
            continue

        match = VERSION_PATTERN.fullmatch(file_path.name)

        if not match:
            continue

        version_number = int(match.group(1))

        try:
            baseline = load_baseline(file_path)
            validate_baseline(
                baseline,
                selected_folder=folder_path,
            )

        except (OSError, ValueError, TypeError, KeyError) as error:
            versions.append({
                "version": version_number,
                "path": file_path,
                "created_at": None,
                "complete": False,
                "file_count": 0,
                "error": str(error),
            })
            continue

        versions.append({
            "version": version_number,
            "path": file_path,
            "created_at": baseline["created_at"],
            "complete": baseline["complete"],
            "file_count": len(baseline["files"]),
            "error": None,
        })

    versions.sort(
        key=lambda item: item["version"],
        reverse=True,
    )

    return versions


def save_baseline_version(
    baseline,
    folder_path,
    storage_path=None,
):
    """Save a new baseline version without overwriting older versions."""

    folder = Path(folder_path).resolve()

    validate_baseline(
        baseline,
        selected_folder=folder,
    )

    history_path = get_folder_history_path(
        folder,
        storage_path,
    )

    history_path.mkdir(
        parents=True,
        exist_ok=True,
    )

    existing_versions = list_baseline_versions(
        folder,
        storage_path,
    )

    next_version = (
        max(
            (item["version"] for item in existing_versions),
            default=0,
        )
        + 1
    )

    while True:
        filename = f"baseline_v{next_version:06d}.json"
        destination = history_path / filename

        try:
            save_baseline(baseline, destination)
            break

        except FileExistsError:
            next_version += 1

    return {
        "version": next_version,
        "path": destination,
        "created_at": baseline["created_at"],
        "complete": baseline["complete"],
        "file_count": len(baseline["files"]),
        "error": None,
    }


def load_baseline_version(
    folder_path,
    version,
    storage_path=None,
):
    """Load and validate a selected baseline version."""

    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version < 1
    ):
        raise ValueError(
            "Version number must be a positive integer."
        )

    history_path = get_folder_history_path(
        folder_path,
        storage_path,
    )

    filename = f"baseline_v{version:06d}.json"
    source = history_path / filename

    if not source.is_file():
        raise FileNotFoundError(
            f"Baseline version {version} does not exist."
        )

    baseline = load_baseline(source)

    validate_baseline(
        baseline,
        selected_folder=folder_path,
    )

    return baseline