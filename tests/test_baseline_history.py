"""Tests for HashGuard baseline version history."""

from pathlib import Path
import tempfile
import unittest

from src.baseline_manager import create_baseline
from src.baseline_history import (
    get_baseline_storage_path,
    get_folder_identifier,
    list_baseline_versions,
    save_baseline_version,
    load_baseline_version,
)


class TestBaselineHistory(unittest.TestCase):

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)

        self.root = Path(self.temporary_directory.name)

        self.folder = self.root / "monitored"
        self.folder.mkdir()

        self.file_path = self.folder / "sample.txt"
        self.file_path.write_text("Version one", encoding="utf-8")

        self.storage = self.root / "baseline_storage"

    def create_and_save_version(self):
        baseline = create_baseline(self.folder)

        return save_baseline_version(
            baseline,
            self.folder,
            self.storage,
        )

    def test_default_storage_path(self):
        self.assertEqual(
            get_baseline_storage_path(),
            Path.home() / ".hashguard" / "baselines",
        )

    def test_folder_identifier_is_stable(self):
        first = get_folder_identifier(self.folder)
        second = get_folder_identifier(self.folder)

        self.assertEqual(first, second)

    def test_missing_history_returns_empty_list(self):
        self.assertEqual(
            list_baseline_versions(self.folder, self.storage),
            [],
        )

    def test_first_version_is_numbered_one(self):
        result = self.create_and_save_version()

        self.assertEqual(result["version"], 1)
        self.assertTrue(result["path"].is_file())
        self.assertEqual(result["path"].name, "baseline_v000001.json")

    def test_versions_are_numbered_automatically(self):
        first = self.create_and_save_version()

        self.file_path.write_text("Version two", encoding="utf-8")
        second = self.create_and_save_version()

        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)

    def test_old_versions_are_not_overwritten(self):
        first = self.create_and_save_version()
        original_content = first["path"].read_text(encoding="utf-8")

        self.file_path.write_text("New content", encoding="utf-8")
        self.create_and_save_version()

        self.assertEqual(
            first["path"].read_text(encoding="utf-8"),
            original_content,
        )

    def test_history_is_sorted_newest_first(self):
        self.create_and_save_version()

        self.file_path.write_text("Second version", encoding="utf-8")
        self.create_and_save_version()

        history = list_baseline_versions(self.folder, self.storage)

        self.assertEqual(
            [item["version"] for item in history],
            [2, 1],
        )

    def test_history_contains_version_details(self):
        result = self.create_and_save_version()

        history = list_baseline_versions(self.folder, self.storage)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["version"], result["version"])
        self.assertEqual(history[0]["created_at"], result["created_at"])
        self.assertEqual(history[0]["file_count"], 1)
        self.assertTrue(history[0]["complete"])

    def test_different_folders_have_independent_histories(self):
        self.create_and_save_version()

        another_folder = self.root / "another_monitored"
        another_folder.mkdir()
        (another_folder / "other.txt").write_text(
            "Other folder",
            encoding="utf-8",
        )

        other_baseline = create_baseline(another_folder)

        other_result = save_baseline_version(
            other_baseline,
            another_folder,
            self.storage,
        )

        self.assertEqual(other_result["version"], 1)
        self.assertEqual(
            len(list_baseline_versions(self.folder, self.storage)),
            1,
        )
        self.assertEqual(
            len(list_baseline_versions(another_folder, self.storage)),
            1,
        )

        self.assertNotEqual(
            get_folder_identifier(self.folder),
            get_folder_identifier(another_folder),
        )

    def test_load_selected_version(self):
        first_baseline = create_baseline(self.folder)
        expected_files = first_baseline["files"].copy()

        save_baseline_version(
            first_baseline,
            self.folder,
            self.storage,
        )

        self.file_path.write_text("Second version", encoding="utf-8")
        save_baseline_version(
            create_baseline(self.folder),
            self.folder,
            self.storage,
        )

        loaded = load_baseline_version(
            self.folder,
            1,
            self.storage,
        )

        self.assertEqual(
            loaded["root_path"],
            str(self.folder.resolve()),
        )
        self.assertEqual(loaded["files"], expected_files)

    def test_missing_version_raises_error(self):
        with self.assertRaises(FileNotFoundError):
            load_baseline_version(self.folder, 1, self.storage)

    def test_invalid_version_numbers_are_rejected(self):
        for version in (0, -1, 1.5, "1", True):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    load_baseline_version(
                        self.folder,
                        version,
                        self.storage,
                    )

    def test_wrong_folder_is_rejected(self):
        baseline = create_baseline(self.folder)

        another_folder = self.root / "another"
        another_folder.mkdir()

        with self.assertRaises(ValueError):
            save_baseline_version(
                baseline,
                another_folder,
                self.storage,
            )

    def test_unrelated_files_are_ignored(self):
        history_path = self.storage / get_folder_identifier(self.folder)
        history_path.mkdir(parents=True)

        (history_path / "notes.txt").write_text(
            "Not a baseline",
            encoding="utf-8",
        )

        self.assertEqual(
            list_baseline_versions(self.folder, self.storage),
            [],
        )

    def test_corrupted_version_does_not_hide_valid_versions(self):
        self.create_and_save_version()

        history_path = self.storage / get_folder_identifier(self.folder)
        corrupted_path = history_path / "baseline_v000002.json"
        corrupted_path.write_text("{invalid json", encoding="utf-8")

        history = list_baseline_versions(self.folder, self.storage)

        self.assertEqual(
            [item["version"] for item in history],
            [2, 1],
        )
        self.assertIsNotNone(history[0]["error"])
        self.assertIsNone(history[1]["error"])

        loaded = load_baseline_version(self.folder, 1, self.storage)
        self.assertEqual(len(loaded["files"]), 1)

    def test_corrupted_version_number_is_not_reused(self):
        self.create_and_save_version()

        history_path = self.storage / get_folder_identifier(self.folder)
        corrupted_path = history_path / "baseline_v000002.json"
        corrupted_path.write_text("{invalid json", encoding="utf-8")

        self.file_path.write_text("Version three", encoding="utf-8")
        result = self.create_and_save_version()

        self.assertEqual(result["version"], 3)
        self.assertTrue(result["path"].is_file())

    def test_seven_digit_version_number_is_recognized(self):
        result = self.create_and_save_version()

        new_path = result["path"].with_name("baseline_v1000000.json")
        result["path"].rename(new_path)

        history = list_baseline_versions(self.folder, self.storage)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["version"], 1000000)

if __name__ == "__main__":
    unittest.main()