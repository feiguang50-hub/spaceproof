# SpaceProof

[简体中文](README.zh-CN.md) · [Windows download](https://github.com/feiguang50-hub/spaceproof/releases/latest/download/SpaceProof.exe) · [Releases](https://github.com/feiguang50-hub/spaceproof/releases)

**Did every photo make it to the new drive?** Point SpaceProof at the original folder and its copy. It reads both, finds missing files, and explains what changed even when file sizes match. Use it after copying with any tool.

SpaceProof runs locally. It never copies, repairs or deletes your files. **Keep an independent backup**, even when all contents match.

![Example of a local SpaceProof report showing copy problems](docs/report-en.png)

## Check a copy

1. Finish the transfer and pause sync or other changes. On Windows, open **SpaceProof.exe**. For macOS or Linux, see the Python instructions below.
2. Select the two corresponding folders, for example `E:\DCIM` and `F:\Trip\DCIM`. Select **Compare files**. The default check reads every regular file pair.
3. Check the totals for each finding. The desktop preview lists up to 500 findings, prioritizing content differences and conflicts over extra files. Choose **Save report…** to get the complete list without another scan. Save the new HTML file outside both folders and open it offline in a browser.

For a long transfer, enable **Report and progress options** before starting. Choose a new progress file and optionally a report. The window lists saved paths after the check, including when you stop early. Those output fields then clear so you can retry without overwriting files. To reuse matches, enable the options and select the saved progress file under **Resume from**.

A **shorter copy** means the entire shorter file matched the beginning of the original. A transfer may have stopped early. **Content differs** includes the first differing byte offset, starting at zero. Neither result establishes which version you want to keep. Check the originals before copying anything again.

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
- Checks file identity and timestamps during reads and rescans both folders. This cannot provide an atomic snapshot or guarantee detection of concurrent edits, faulty hardware or cached reads. A device ID cannot establish physical independence.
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
python -m PyInstaller --onefile --windowed --name SpaceProof desktop.py
(Start-Process -FilePath .\dist\SpaceProof.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
~~~

The smoke test expects exit code 0. It compares two different files in a temporary folder using the desktop window.

[MIT license](LICENSE)
