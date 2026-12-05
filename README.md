# HashGuard

HashGuard is a Python desktop application for our Software Construction and Development semester project. It saves a baseline, a list of file paths and their SHA-256 hashes, then compares a later scan with that list to show what changed. A second tab retrieves public cybersecurity advisories from CISA through HTML web scraping.

## Course and group members

**Course** — Software Construction and Development

**Instructor** — Engr. Muhammad Umer Haroon

| Name | Roll number |
| --- | --- |
| Usman Dawood Afridi | 47 |
| Siaf Akbar | 43 |
| Mushaf Mashood | 39 |

## Problem statement and intended users

Manually checking a collection of files for changes takes time. A file can keep the same name and size even when its contents change. HashGuard lets students, developers, and other users compare project files, configuration files, or documents against an earlier state they trust.

## Project objectives

- Detect added, modified, deleted, and unchanged files.
- Identify files that could not be verified and explain scan errors.
- Let users exclude files or folders, filter results, and export a report.
- Demonstrate web scraping, background work, modular design, and automated testing in a working desktop application.

## Run on Windows

The project was developed with Python 3.14 and Tkinter on Windows. Open PowerShell in the HashGuard folder containing `src`, `tests`, and `README.md`. Use the same Python interpreter to install the dependencies and launch the app.

```powershell
python -m pip install requests beautifulsoup4 pytest
python -m src.desktop_app
```

Run the full test suite from the same folder.

```powershell
python -m pytest -q tests
```

## Try File Monitor

1. Create a sample folder with `notes.txt`, `keep.txt`, and `debug.log`. Click **Choose Folder** and select it.
2. Enter `*.log` in the exclusions box. Put each rule on its own line. A rule such as `cache/` excludes that folder at the root of the selected directory.
3. Click **Create Baseline** and save a new JSON file outside the monitored folder. On a later visit, select the same folder and use **Load Baseline**.
4. Edit `notes.txt`, leave `keep.txt` as it is, and click **Compare**. Expect **Modified** for `notes.txt` and **Unchanged** for `keep.txt`. The saved exclusion rule keeps `debug.log` out of the results.
5. Select **Modified** under **Show files**. The file list shows the matching path. The totals and verification errors still describe the whole scan.
6. Click **Export Full CSV** and save the report outside the monitored folder. Its file rows include both `notes.txt` and `keep.txt`. It also includes scan completion information and any recorded errors.

## Try Security Advisories

Open **Security Advisories** and click **Refresh Advisories**. HashGuard requests the configured CISA page and displays up to ten articles with titles, available publication dates, source links, and the time of the last successful refresh. Click a link to open the article in your browser. [CISA advisory listing](https://www.cisa.gov/news-events/cybersecurity-advisories)

If a refresh fails, the tab shows an error. Articles from the last successful refresh in the current session stay visible with their retrieval time. Local file monitoring works offline.

## Technologies

| Technology | Use in HashGuard |
| --- | --- |
| Python, Tkinter, and ttk | Desktop application and its two tabs |
| `pathlib`, `os`, and `hashlib` | Folder traversal, file checks, and SHA-256 hashing |
| `json`, `re`, and `csv` | Store baselines, validate SHA-256 hash strings, and export reports |
| `requests` and Beautiful Soup | Download and parse CISA's HTML |
| `threading` and `queue` | Run scans and advisory requests in the background |
| `unittest`, `unittest.mock`, and `pytest` | Unit, integration, and desktop tests |
| Git and GitHub | Team contributions and version history |

## Scope and limitations

HashGuard checks one local folder and its subfolders per scan. It skips symbolic links and Windows junctions. A baseline needs a trusted storage location outside the monitored folder and a filesystem that supports hard links for saving it.

A **Modified** result means the file contents differ from the baseline. The user decides whether the change was expected. A rename can appear as a deletion and an addition. A change reversed between scans may go undetected. Known paths affected by verification errors are reported as **Unverified**.

## Current project status and documentation

File monitoring, exclusion rules, status filtering, full CSV export, and the advisory panel are implemented. Remaining presentation work includes running the full suite on the presentation laptop, opening a live CISA article there, and completing the group requirements review.

- [Semester requirements](docs/requirements.md)
- [Earlier requirements PDF](docs/HashGuardInitialRequirements.pdf)
- [Product backlog](docs/backlog.md)
- [Course alignment](docs/course-alignment.md)
- [Integration testing and recorded milestone results](docs/integration-testing.md)

The PDF is the earlier assignment draft. Task **HG-05B** tracks exporting the reviewed requirements. Scan history, periodic scanning, and managed baseline versions are optional future work. SQLite is a possible storage choice if the team adds scan history.

## Repository conventions

- Keep application code in `src/`, tests in `tests/`, and project documents in `docs/`.
- Use lowercase Python filenames with underscores. Keep requirement and backlog identifiers stable.
- Use descriptive commit prefixes such as `feat:`, `fix:`, `docs:`, and `test:`. Each member commits through their own GitHub account.
- Use Git tags for milestones. The initial draft is tagged `v0.1.0-draft`. Reserve `v1.0.0` for the first complete release.
- Use sample data for demonstrations. Keep credentials, private handoff files, and personal scan results outside the repository.
