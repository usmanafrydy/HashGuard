# HashGuard

HashGuard is a Python desktop application for our Software Construction and Development semester project. It saves a baseline of file paths and SHA-256 hashes, then compares a later scan with that baseline. **Security Advisories** retrieves CISA articles through HTML web scraping. **Package Check** uses the public PyPI JSON API to check whether a downloaded Python distribution matches its published file digest.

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
- Demonstrate HTML scraping, a JSON API request, background work, and automated testing in a working desktop application.

## Run on Windows

The project was developed and tested with Python 3.15.2 and Tkinter on Windows. Open PowerShell in the HashGuard folder containing `src`, `tests`, and `README.md`. Use the same Python interpreter to install the dependencies and launch the app.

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
5. Click the **Modified** count above the file list. Use **Find path** to narrow the results and **View hashes** to inspect a file. The counts and verification errors describe the whole scan. The **Motion** button switches interface animations on or off.
6. Click **Export Full CSV** and save the report outside the monitored folder. Its file rows include both `notes.txt` and `keep.txt`. It also includes scan completion information and any recorded errors.

## Try periodic scanning and Scan History

With a folder and baseline selected, choose an interval from 1 to 1440 minutes and click **Start** in File Monitor. The first comparison runs immediately. Further comparisons run while the app is open. **Stop** cancels future comparisons and allows a scan already in progress to finish.

Open **Scan History** after a manual or scheduled comparison. Select a record and click **View Details** to see its verification status, totals and file results. HashGuard stores history locally in `data/scan_history.json`. Git ignores the generated `data/` folder.

## Try Baseline Version History

Create a baseline for a monitored folder. Open **Version History** to view its saved versions, creation timestamps, completion statuses, and file counts. Create another baseline to add a new version. Select an earlier version and click **Load Selected Version** to restore it as the active comparison baseline.

## Try Security Advisories

Open **Security Advisories** and click **Refresh Advisories**. HashGuard requests the configured CISA page and displays up to ten articles with titles, available publication dates, source links, and the time of the last successful refresh. Click a link to open the article in your browser. [CISA advisory listing](https://www.cisa.gov/news-events/cybersecurity-advisories)

If a refresh fails, the tab shows an error. Articles from the last successful refresh in the current session stay visible with their retrieval time. Local file monitoring works offline.

## Try Package Check

1. From PowerShell, download a small public example wheel into your temporary folder. This command only downloads the file.

   ```powershell
   python -m pip download --no-deps --only-binary=:all: --dest "$env:TEMP\HashGuard-demo" sampleproject==4.0.0
   ```

2. In **Package Check**, click **Choose file**. Open `%TEMP%\HashGuard-demo` and select `sampleproject-4.0.0-py3-none-any.whl`. HashGuard fills in the project and version from the wheel filename.
3. Click **Verify with PyPI**. HashGuard requests release metadata, finds the entry for that exact filename, and compares its published SHA-256 with the hash computed on your laptop. Expect **Hash match**. Click **View API response** and find the filename and its `digests.sha256` value in the JSON. [PyPI release JSON](https://pypi.org/pypi/sampleproject/4.0.0/json)
4. To demonstrate **Hash mismatch**, make a copy in a new temporary folder and change the copy. Run the following, choose the wheel from the folder printed on the last line, and verify again. Hover over the digest strip or focus it and use the arrow keys to compare individual hash bytes.

   ```powershell
   $name = 'sampleproject-4.0.0-py3-none-any.whl'
   $copy = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
   Copy-Item -LiteralPath "$env:TEMP\HashGuard-demo\$name" -Destination $copy.FullName
   Add-Content -LiteralPath (Join-Path $copy.FullName $name) -Value 'Classroom demo'
   $copy.FullName
   ```

The API request contains the public project and version. HashGuard reads the selected file locally. **Unable to verify** means the lookup or read could not establish a comparison. The API checks the identity of a specific release file. A matching hash cannot establish whether the published software is safe to run. [PyPI JSON API documentation](https://docs.pypi.org/api/json/#get-a-release)

## Technologies

| Technology | Use in HashGuard |
| --- | --- |
| Python, Tkinter, and ttk | Desktop tabs, interactive results, and optional animations |
| `pathlib`, `os`, and `hashlib` | Folder traversal, file checks, and SHA-256 hashing |
| `json`, `re`, and `csv` | Store baselines, validate SHA-256 hash strings, and export reports |
| `requests` and Beautiful Soup | Fetch PyPI release JSON and download and parse CISA's HTML |
| `threading` and `queue` | Run scans, advisory requests, and package verification in the background |
| `unittest`, `unittest.mock`, and `pytest` | Unit, integration, and desktop tests |
| Git and GitHub | Team contributions and version history |

## Scope and limitations

HashGuard checks one local folder and its subfolders per scan. It skips symbolic links and Windows junctions. A baseline needs a trusted storage location outside the monitored folder and a filesystem that supports hard links for saving it.

A **Modified** result means the file contents differ from the baseline. The user decides whether the change was expected. A rename can appear as a deletion and an addition. A change reversed between scans may go undetected. Known paths affected by verification errors are reported as **Unverified**.

## Current project status and documentation

The desktop app includes file monitoring, exclusions, search and filtering, full CSV export, the CISA advisory panel, PyPI package verification, scan history, periodic scanning, and managed baseline version history. All three group members reviewed and approved the final requirements on 17 December 2026.

- [Semester requirements](docs/requirements.md)
- [Final approved requirements PDF](docs/HashGuardInitialRequirements.pdf)
- [Product backlog](docs/backlog.md)
- [Course alignment](docs/course-alignment.md)
- [Integration testing and recorded milestone results](docs/integration-testing.md)

The PDF contains the final group-reviewed requirements, including the implemented managed baseline version history feature. The Markdown requirements document is maintained at `docs/requirements.md`.

## Repository conventions

- Keep application code in `src/`, tests in `tests/`, and project documents in `docs/`.
- Use lowercase Python filenames with underscores. Keep requirement and backlog identifiers stable.
- Use descriptive commit prefixes such as `feat:`, `fix:`, `docs:`, and `test:`. Each member commits through their own GitHub account.
- Use Git tags for milestones. The initial draft is tagged `v0.1.0-draft`. Reserve `v1.0.0` for the first complete release.
- Use sample data for demonstrations. Keep credentials, private handoff files, and personal scan results outside the repository.
