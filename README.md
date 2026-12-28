# SpaceProof

Compare two folders byte by byte. SpaceProof lists missing, extra and changed files without modifying either folder.

[Download for Windows](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [All releases](https://github.com/feiguang50-hub/spaceproof/releases) · [简体中文](README.zh-CN.md)

![A file with the same size on both sides but different contents](docs/desktop-en.png)

In this test, both copies of `DSC_0084.NEF` are 1,445,984 bytes. The first difference is at offset 65,536. [View the report](docs/report-en.png)

## Windows

1. Wait for the copy to finish, pause sync and open `SpaceProof.exe`.
2. Select the original folder and its copy, for example `E:\DCIM` and `F:\Trip\DCIM`. Use **Swap folders** if they are reversed. Click **Compare folders** or press **Ctrl+Enter**.
3. Select a row for details. Click a column heading to sort by finding, path or file size. **Ctrl+F** searches paths.
4. To list missing files, choose **Missing from copy**, then **Select all** and **Copy paths**. In the table, **Ctrl+A** and **Ctrl+C** copy every matching path across all pages, one per line.
5. **Save report…** writes all findings to an HTML file, including rows hidden by your filter.

Two drive letters can share a disk. SpaceProof checks the [Windows volume mapping](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_volume_get_volume_disk_extents) and warns when a disk failure could affect both copies, even if every file matches. For different Windows volumes, `shared_disks` in the JSON report lists common disk numbers or `null` if the mapping is unavailable. An empty list does not prove the copies are physically independent.

On a short screen, the results use the space occupied by the folder fields. **Folders & settings** shows both full paths. **Back to results** keeps your filter.

For a long run, open **Reports and checkpoints** before starting and set a new progress file. After stopping, select that file under **Resume from** to continue. Leave the field empty for a fresh comparison.

## Run from source

Download and unpack the [source](https://github.com/feiguang50-hub/spaceproof/archive/refs/heads/main.zip). From that directory, use Python 3.12 or later. No third-party runtime packages are required. The desktop window needs Tkinter, sometimes packaged as `python3-tk` on Linux.

~~~sh
python -m spaceproof.gui
python -m spaceproof "Originals" "Copy" --report results.html
~~~

For a permanent command, install with `python -m pip install .` in a virtual environment. This also installs `spaceproof-gui`.

~~~sh
spaceproof "Originals" "Copy" --checkpoint first.jsonl
spaceproof "Originals" "Copy" --resume first.jsonl --checkpoint second.jsonl
spaceproof "Originals" "Copy" --json --report full.json
~~~

Ctrl+C stops the check. Checkpoints record completed matches. A file interrupted mid-read starts over next time. `--resume` skips previous matches if their identities, sizes and timestamps still agree. These checks can miss edits. Omit `--resume` to read all files again.

Reports and checkpoints include file paths. Choose new filenames outside both folders. Use `--lang zh` for Chinese output.

## Exit codes

| Exit | JSON status | Meaning |
| --- | --- | --- |
| 0 | `verified` | At least one regular source file, all paths present on both sides, every file freshly matched, and no detected changes during the check. |
| 1 | `different` | Missing paths, different data, a file/folder conflict or a shared source file identity. |
| 2 | `incomplete` | Cancelled, unreadable or skipped items, detected changes, or an error. Look for additional differences in the report. |
| 3 | `review` | Only extra destination paths, reused matches or no regular source files, with no stronger findings. |

## Scope and limits

- Compares exact relative paths, including empty directories. A case or Unicode spelling hint is only a lead. It never certifies renamed files. Identified hard links to originals are flagged.
- Reads file data in 1 MiB blocks. Memory for inventories and issues grows with the number of paths. A full match reads the entire data set on both sides.
- Skips links, special files, Windows reparse points and offline entries, and detected crossings to other devices. Use separate, non-nested folders on trusted, stable storage. Online storage may download data when read.
- On Windows, a trailing dot, trailing space or reserved name can cause the system to open a different file. SpaceProof skips these entries and marks the check incomplete. Inspect them on a system that preserves the exact names before relying on the copy.
- Checks file identity and timestamps during reads and rescans both folders. On Windows it also compares the metadata change time where available. Existing Windows checkpoints from 0.1 may require a fresh read. This cannot provide an atomic snapshot or guarantee detection of concurrent edits, faulty hardware or cached reads. A device ID cannot establish physical independence.
- Does not validate the original media, permissions, timestamps across copies, extended attributes, resource forks or alternate data streams. A positive result alone is never a reason to erase a drive.

## Development

~~~sh
python -m unittest discover -s tests -v
python -m pip install build
python -m build
~~~

On Windows with Tkinter, build the standalone desktop app and run its silent smoke test from the repository root.

~~~powershell
python -m pip install pyinstaller
python -m PyInstaller --onefile --windowed --name SpaceProof --collect-data spaceproof --icon docs/spaceproof.ico desktop.py
(Start-Process -FilePath .\dist\SpaceProof.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
~~~

The smoke test expects exit code 0. It compares two different files in a temporary folder using the desktop window.

[MIT license](LICENSE)
