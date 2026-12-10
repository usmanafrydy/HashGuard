"""Tests for HashGuard scan history storage."""

import json
import tempfile
import unittest
from pathlib import Path

from src.scan_history import (
    get_history_path,
    load_scan_history,
    save_scan_history,
)


class TestScanHistory(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.history_path = (
            Path(self.temporary.name) / "data" / "scan_history.json"
        )

        self.folder = Path(self.temporary.name) / "monitored"
        self.folder.mkdir()

        self.comparison = {
            "results": {
                "unchanged": ["a.txt"],
                "modified": ["b.txt"],
                "added": ["c.txt"],
                "deleted": [],
                "unverified": [],
            },
            "summary": {
                "unchanged": 1,
                "modified": 1,
                "added": 1,
                "deleted": 0,
                "unverified": 0,
                "total": 3,
            },
            "baseline_complete": True,
            "current_scan_complete": True,
        }

    def test_default_history_path_is_inside_project_data_folder(self):
        self.assertEqual(get_history_path().parent.name, "data")
        self.assertEqual(get_history_path().name, "scan_history.json")

    def test_missing_history_returns_empty_list(self):
        self.assertEqual(load_scan_history(self.history_path), [])

    def test_save_and_load_scan_record(self):
        record = save_scan_history(
            self.comparison,
            self.folder,
            self.history_path,
        )

        history = load_scan_history(self.history_path)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["scan_id"], record["scan_id"])
        self.assertEqual(
            history[0]["folder_path"],
            str(self.folder.resolve()),
        )
        self.assertEqual(history[0]["verification_status"], "Complete")
        self.assertEqual(history[0]["results"]["modified"], ["b.txt"])

    def test_multiple_scans_are_preserved(self):
        save_scan_history(
            self.comparison,
            self.folder,
            self.history_path,
        )

        save_scan_history(
            self.comparison,
            self.folder,
            self.history_path,
        )

        history = load_scan_history(self.history_path)

        self.assertEqual(len(history), 2)
        self.assertNotEqual(
            history[0]["scan_id"],
            history[1]["scan_id"],
        )

    def test_incomplete_scan_is_saved_as_incomplete(self):
        comparison = self.comparison.copy()
        comparison["current_scan_complete"] = False

        record = save_scan_history(
            comparison,
            self.folder,
            self.history_path,
        )

        self.assertEqual(record["verification_status"], "Incomplete")

    def test_corrupted_history_raises_error(self):
        self.history_path.parent.mkdir(parents=True)
        self.history_path.write_text(
            '{"invalid":',
            encoding="utf-8",
        )

        with self.assertRaises(ValueError):
            load_scan_history(self.history_path)

    def test_invalid_comparison_is_rejected(self):
        with self.assertRaises(ValueError):
            save_scan_history(
                {},
                self.folder,
                self.history_path,
            )

    def test_history_is_saved_as_valid_json(self):
        save_scan_history(
            self.comparison,
            self.folder,
            self.history_path,
        )

        with self.history_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 1)


if __name__ == "__main__":
    unittest.main()