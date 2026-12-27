# SpaceProof

[简体中文](README.zh-CN.md) · [Windows download](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [Releases](https://github.com/feiguang50-hub/spaceproof/releases)

SpaceProof reads an original folder and a copy side by side. It compares the bytes, reports missing paths and tells a cut-off transfer from a different file of the same size. It never copies, repairs or deletes the files it checks.

![The SpaceProof desktop showing a photo with the same size on both drives but different contents](docs/desktop-en.png)

Look at `DSC_0084.NEF`. Both files are **1,445,984 bytes**. The first difference is at offset **65,536**. The next photo, `DSC_0085.JPG`, stops halfway through an otherwise matching copy. [See the offline report](docs/report-en.png) for all six findings. The screenshots use generated test files.

## Check a transfer

1. Finish copying and pause sync. On Windows, open [SpaceProof.exe](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe). On macOS or Linux, use the Python instructions below.
2. Choose matching folders, such as `E:\DCIM` and `F:\Trip\DCIM`. You can paste a Windows **Copy as path** selection with the quotes still on. Select **Compare folders**.
3. Filter by finding or press **Ctrl+F** to search all paths. Select a row to see the first differing byte. Select several rows and press **Ctrl+C** to copy their relative paths, one per line.
4. **Save report…** writes all findings to a new HTML file outside both folders, even if a filter is active. Open it offline, search it in your browser, or print it.

To stop and continue a long check, open **Reports and resume** before starting and choose a new progress file. **Stop** saves the matches so far. Next time, select that file under **Resume from**. To confirm the entire copy, always finish with a fresh comparison.

A difference doesn't tell you which version to keep. **Keep a separate backup** even when every file matches.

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

- **Pause and resume**. Use Ctrl+C or the desktop stop button. A checkpoint records completed matching files, so an interrupted large file starts again. Choose a new checkpoint name for each run. The old file stays unchanged.
- **Confirm with a fresh run**. Resume can skip files whose identity, sizes and timestamps appear unchanged. These attributes can miss edits. Reused matches always prevent a verified result. Omit `--resume` to reread every pair.
- **Privacy**. Reports and checkpoints contain paths and may reveal private filenames. Store them outside the two trees. Existing files are never overwritten. Use `--lang zh` for Chinese explanations.

## Read the result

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
