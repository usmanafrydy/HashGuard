# HashGuard Product Backlog

This backlog records the work for the Software Construction and Development semester project. For completed tasks, the names identify the recorded owner or the members who contributed the implementation and tests.

## Priorities and status

| Priority | Meaning |
| --- | --- |
| Must | Essential to the semester project's core workflow |
| Should | Planned for the semester version after the core workflow |
| Could | Optional if the team has time |

**To do** means work is pending. **In progress** means part of the task is still open. **Done** means the stated task has been completed and checked. The final presentation checks are listed separately below.

## Tasks

| ID | Task | Priority | Owner or contributors | Status |
| --- | --- | --- | --- | --- |
| HG-01 | Create the public repository and initial README | Must | Usman | Done |
| HG-02 | Draft the initial requirements document | Must | Usman | Done |
| HG-03A | Review functional requirements and add acceptance conditions for baseline creation and change detection | Must | Siaf | Done |
| HG-03B | Review error handling and limitations and document the related test scenarios | Must | Mushaf | Done |
| HG-04 | Review backlog priorities and agree on responsibilities | Must | All members | Done |
| HG-05A | Export the draft requirements to PDF and add it to the repository | Must | Usman | Done |
| HG-05B | Finalize the requirements after group review and update the Markdown and PDF copies | Must | Usman, with group review | Done |
| HG-06 | Calculate a file's SHA-256 hash | Must | Mushaf | Done |
| HG-07 | Scan a folder and its subfolders using exclusion rules | Must | Usman | Done |
| HG-08 | Save and load a baseline and preserve it during comparison | Must | Siaf (baseline manager), Mushaf (safe saving) | Done |
| HG-09 | Detect added, modified, deleted, and unchanged files | Must | Siaf (comparison), Usman (verification fixes) | Done |
| HG-10 | Report unreadable files and incomplete scans | Must | Siaf (verification tests), Usman (scanner errors) | Done |
| HG-11 | Display file statuses, verification errors, and a scan summary | Must | Usman | Done |
| HG-12 | Write automated tests for hashing, comparison, and error handling | Must | Mushaf, Siaf, Usman | Done |
| HG-13 | Build the desktop interface for choosing a folder, managing baselines, and comparing files | Should | Usman | Done |
| HG-14 | Export the full comparison as CSV from the desktop interface | Should | Mushaf (exporter), Usman (desktop control) | Done |
| HG-15 | Filter displayed file results by status | Should | Usman | Done |
| HG-16 | Store and display previous scan results | Could | Siaf | Done |
| HG-17 | Add periodic scanning while the application is open | Could | Siaf | Done |
| HG-18 | Add managed baseline version history and selection | Could | Siaf | Done |
| HG-19 | Retrieve up to ten security advisories using an HTML scraper | Must | Siaf | Done |
| HG-20 | Display advisory titles, available dates, original links, and the last successful retrieval time | Must | Usman (panel), Siaf (advisory data) | Done |
| HG-21 | Handle retrieval failures, preserve the previous advisory results, and keep local monitoring available | Must | Siaf, Usman | Done |
| HG-22 | Write automated tests for advisory parsing and retrieval failures | Must | Siaf | Done |
| HG-23 | Keep the desktop interface responsive during scanning and advisory retrieval | Should | Usman (desktop workers), Mushaf (integration tests) | Done |
| HG-24 | Add a scrollable details window for previous scan results | Could | Siaf | Done |
| HG-25 | Verify a local distribution against the PyPI release API and demonstrate a matching and changed file on the presentation laptop | Must | Team | Done |

## Where to check the implementation

- Scanning, exclusions, and handling of inaccessible folders are exercised together. [Scanner integration tests](../tests/test_scanner_integration.py)
- Baseline management, comparison, reporting, and CSV export are checked across the full workflow. [End-to-end tests](../tests/test_end_to_end_integration.py)
- Desktop controls connect the status filter and CSV exporter to the last comparison. [Desktop application](../src/desktop_app.py) · [Report formatter](../src/report_formatter.py)
- Previous scan results are persisted and displayed in the desktop app. [Scan history storage](../src/scan_history.py) · [Scan history panel](../src/scan_history_panel.py) · [Scan history tests](../tests/test_scan_history.py)
- The previous scan details window includes a scrollbar. [Scan history panel](../src/scan_history_panel.py)
- Managed baseline versions can be viewed and loaded through the version history feature. [Baseline history](../src/baseline_history.py)
- Advisory panel tests cover a successful refresh, failure, retry, and switching tabs while a request is running. [Advisory panel tests](../tests/test_advisory_panel.py)
- Package Check tests use controlled API responses and real file hashes to exercise matches, mismatches, and failed verifications. [Package Check tests](../tests/test_pypi_verifier.py)
- The team recorded its earlier Windows test results and test environment in the milestone report. [Integration testing](integration-testing.md)

## Completed presentation checks

- [x] Run the automated test suite on the presentation laptop. Team-confirmed successful.
- [x] Create and reload a baseline, modify a sample file, filter the comparison, and export the full CSV. Team-confirmed successful.
- [x] Refresh CISA advisories on the presentation network and open a real article. Team-confirmed successful.
- [x] Demonstrate PyPI JSON, verify the original wheel, and verify a changed copy with the same filename. Team-confirmed successful.
- [x] Review [the requirements](requirements.md) with all three members and export the approved PDF. **HG-05B** is Done.

## Working rules

Agree on an owner before beginning new work. Each member contributes through their own GitHub account. Update statuses after checking the result, and record changes to the agreed scope here.
