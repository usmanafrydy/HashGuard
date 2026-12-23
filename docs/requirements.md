# HashGuard Requirements

**Project** — HashGuard, a Python-based file integrity monitor

**Course** — Software Construction and Development

**Instructor** — Engr. Muhammad Umer Haroon

| Group member | Roll number |
| --- | --- |
| Usman Dawood Afridi | 47 |
| Siaf Akbar | 43 |
| Mushaf Mashood | 39 |

**Document status** - Final, reviewed and approved by all three group members on 17 December 2026.

## Problem, objectives, and users

A file can keep its name and size even after someone edits its contents. Checking every file by hand also becomes difficult when a project contains many subfolders. HashGuard lets a user save a trusted starting point, called a baseline, and see what changed during a later scan.

Students can check project folders, developers can check source code or configuration files, and other users can check documents. The goals are to identify content changes, explain anything the scan could not verify, and export results for review. The instructor requires both web scraping and API use. **Security Advisories** scrapes CISA's HTML. **Package Check** uses PyPI's release JSON to verify a downloaded file.

## Functional requirements

| ID | What the application must do |
| --- | --- |
| FR-01 | Let the user choose one local folder for a scan. |
| FR-02 | Scan regular files in that folder and its subfolders using the configured exclusions. Skip symbolic links and Windows junctions. Reject either as the selected root. |
| FR-03 | Calculate a SHA-256 hash for each readable, included file. Record a verification error if the application detects that the file changed or was replaced while it was being read. |
| FR-04 | Create a new JSON baseline outside the monitored folder. Save its format version, absolute root path, creation time with time zone, hash algorithm, exclusions, verified relative paths and hashes, errors, and completion status. |
| FR-05 | Load and validate a saved baseline. Check its version, algorithm, timestamp, relative paths, hashes, error records, and completion status. Explain invalid data or a folder mismatch and stop the comparison. |
| FR-06 | Compare the current files with the baseline and give each known file one of the five statuses defined below. |
| FR-07 | Record files and folders that could not be checked, continue with accessible files, and distinguish baseline errors from current scan errors. |
| FR-08 | Accept one exclusion rule per line when creating a baseline. Apply the saved rules during every comparison with that baseline. |
| FR-09 | Display relative file paths, text statuses, counts for each status, and the total. Filtering by status changes the file list while keeping the full summary, completeness warning, and errors visible when applicable. |
| FR-10 | Export the last completed comparison as a CSV outside the monitored folder without rescanning. Include every file result, one completion record for each scan, and all verification errors, regardless of the selected filter. |
| FR-11 | Preserve the saved baseline during comparison and export. Require an explicit action and an unused destination to save another baseline. Protect the active baseline from being selected as the CSV output. |
| FR-12 | On request, download the configured CISA advisory page and parse its HTML for up to ten recent advisory titles, available publication dates, and original article links. Display the last successful refresh time and let the user open an article. |
| FR-13 | Explain connection, HTTP, and HTML extraction failures. Preserve the previous successful advisory list and its retrieval time during the current session. Keep local monitoring available. |
| FR-14 | On request, use the public PyPI release API to retrieve SHA-256 for the selected distribution's exact filename. Use the local hasher to compare the file with the registry value and display both hashes and the verdict. |
| FR-15 | Distinguish an actual hash mismatch from a failed verification. Explain a missing release, an unlisted file, an invalid digest, a network failure, or a local read error. Editing the selected file or release in the form must clear the previous result. |
| FR-16 | Store each completed comparison in local JSON history with its folder, timestamp, file results, counts, and verification status. Let users browse earlier scans and open their details. |
| FR-17 | With a baseline loaded, allow repeated comparisons at a user-selected interval from 1 to 1440 minutes while the application is open. Start immediately, avoid overlapping comparisons, and let the user stop future scans. |
| FR-18 | Maintain a history of managed baseline versions for the monitored folder. Display each version's creation time, completion status, and file count, and allow the user to select and load a saved version. |

## Acceptance conditions

### Create, load, and preserve a baseline

1. Select a folder containing `notes.txt` and save a baseline under a new name outside that folder. Its entry for `notes.txt` must contain a relative path and a 64-character lowercase hexadecimal SHA-256 hash.
2. Reload the JSON for the same folder. A damaged JSON file, an invalid hash, or a baseline for a different folder must produce an understandable error and prevent comparison.
3. If a read fails, the baseline must record the error, retain the hashes of readable files, and show **Incomplete**. A successfully scanned empty folder may have zero files and still be **Complete**.
4. Run a comparison and export its report. The saved baseline must remain byte-for-byte identical. Trying to save another baseline under the existing name must preserve the original.

### Classify files consistently

| Status | When to use it |
| --- | --- |
| Added | Only the current scan has the file, the baseline was complete, and no recorded error affects the path. |
| Modified | Both scans verified the path and the SHA-256 hashes differ. |
| Deleted | Only the baseline has the file, the current scan was complete, and no recorded error affects the path. |
| Unchanged | Both scans verified the path and the SHA-256 hashes match. |
| Unverified | An error affects the known path, or an incomplete scan prevents the application from confirming an addition or deletion. |

For example, if a previously scanned `private/` folder becomes inaccessible, its known files must appear as **Unverified**. A readable file elsewhere can still be **Unchanged**. If neither scan could see any filenames inside a folder, the report must show the folder error. The summary total counts file results only.

### Check exclusions, filtering, and CSV export

1. Start with `notes.txt`, `keep.txt`, `old.txt`, `debug.log`, and `cache/temp.txt`. Create a baseline with `*.log` and `cache/` on separate lines. The first rule matches filenames at any depth. The second excludes the root-relative `cache/` folder and its contents.
2. Edit `notes.txt`, delete `old.txt`, create `new.txt`, and leave `keep.txt` alone. With two complete scans, expect one **Modified**, one **Deleted**, one **Added**, and one **Unchanged**. The total must be four. Editing the exclusion box after saving the baseline must have no effect on this comparison.
3. Select **Modified** under **Show files**. Only `notes.txt` should appear in the file list. Click **Export Full CSV**. The exported file must include all four file results and two scan completion records. Even a comparison with zero file results must export the header and both completion records.

### Check baseline version history

1. Create a baseline and confirm that it appears in Version History with its version number, creation time, completion status, and file count.
2. Create another baseline version and confirm that both versions remain available in the history.
3. Select an earlier version and load it. The application must report successful loading and use that version as the reference baseline for subsequent comparisons.

### Check web scraping and offline behavior

1. Use known sample HTML to check titles, links, the ten-item limit, and the **Date unavailable** label when a date is missing. A successful refresh must update the retrieval time.
2. After a successful refresh, simulate a connection failure or a page with no recognizable advisories. The error must be visible, the previous articles and time must remain, and the user must be able to retry. If the first refresh fails, the list stays empty and the last successful refresh remains **Never**.
3. During an advisory refresh, switch to **File Monitor**. It must remain usable. For the presentation, also refresh on the demonstration laptop and open one live CISA article.

### Verify a downloaded Python package through an API

1. Select an official wheel and confirm the suggested project and version. Before clicking **Verify with PyPI**, the application must make zero API requests.
2. For the original file, expect **Hash match**. For a changed copy with the same filename, expect **Hash mismatch**. The user can inspect both digests and open the release's JSON response.
3. For a missing release, an unlisted filename, an unusable response, a timeout, or a local read failure, expect **Unable to verify**. A previous match must clear. The user can retry and continue using **File Monitor** during a request.
4. The outgoing request must contain only the public release coordinates. Selected file contents, local paths, and computed digests stay on the laptop.

## Non-functional requirements

| ID | Requirement |
| --- | --- |
| NFR-01 | Use clear labels, understandable messages, and text for every file status. |
| NFR-02 | Continue with accessible files after a read error and clearly mark a scan with errors as incomplete. |
| NFR-03 | Read file contents in chunks so memory use for hashing does not grow with the whole file size. |
| NFR-04 | Read monitored files without modifying or deleting them. Store baselines and exported reports outside the monitored folder. |
| NFR-05 | Keep scanning, hashing, baseline storage, comparison, reporting, advisory retrieval, and the desktop interface in modules with clear responsibilities. |
| NFR-06 | Test hashing, comparison, advisory parsing, and package verification independently of the interface. Use sample HTML, JSON, and controlled network responses so automated tests can run offline. |
| NFR-07 | Develop and test on Windows using Python 3. Record the tested Python version and relevant dependencies in the project documentation. |
| NFR-08 | Keep the desktop interface responsive during scans, advisory retrieval, and API verification. Run these operations in background threads. Keep status text visible when the user switches off animation. |

## Priorities

- **Must have** — Folder selection, recursive scanning, SHA-256 hashing, baseline creation and validation, exclusions, change detection, verification errors, baseline preservation, readable results, HTML advisory scraping, PyPI API verification, and retrieval failure handling.
- **Should have** — Desktop controls for the monitoring workflow, CSV export, status filtering, and a responsive interface during background work.
- **Could have** - The team additionally implemented scan history, periodic scanning, and managed baseline version history.

## Assumptions, constraints, and limitations

- The semester version runs on Windows with Python 3 and checks one local folder per manual or scheduled comparison. Its two external data sources are CISA advisories and PyPI release metadata. File scanning and baseline storage run locally.
- The user needs read access to the selected files and a trusted starting point. Store the baseline somewhere protected. A person who can alter both the files and the baseline can hide a change.
- The destination for saving a baseline must support hard links and allow their creation. Hashing relies on the filesystem providing enough information to verify the identity of the file being read.
- Scan time depends on file counts, file sizes, and storage speed. A scan reads files over time. Changes made and reversed between scans may go undetected.
- Comparison is based on file contents. A permission-only change can leave the content hash unchanged. A rename can appear as a deletion at the old path and an addition at the new path.
- The user decides whether a change was authorized. Malware removal, prevention, and file recovery are outside the project's scope.
- Local comparison works offline. New advisories require internet access and a reachable CISA page with recognizable HTML. Advisories provide general information and cannot establish the cause of a local file change.
- A new package verification requires a reachable PyPI release. A match confirms the downloaded bytes agree with the registry digest for the selected filename. Assessing the safety of the published software is a separate question.

## Related documents

- [Product backlog and presentation checklist](backlog.md)
- [Course alignment](course-alignment.md)
- [Integration tests and recorded milestone results](integration-testing.md)
- [Final approved requirements PDF](HashGuardInitialRequirements.pdf)
