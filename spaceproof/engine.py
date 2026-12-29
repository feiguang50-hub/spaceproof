"""A positive verdict requires a fresh full read and two consistent inventories."""

import json
import ntpath
import os
import stat
import time
import unicodedata
from collections import defaultdict
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import NamedTuple

from .plan import recopy_indices
from .report import describe, explain, render

if os.name == "nt":
    from . import _winchange

CHUNK = 1024 * 1024
KINDS = (
    "matched",
    "resumed",
    "missing",
    "extra",
    "truncated",
    "larger",
    "changed",
    "conflict",
    "unreadable",
    "unstable",
    "skipped",
)


class Entry(NamedTuple):
    kind: str
    device: int
    inode: int
    size: int
    modified: int
    changed: int


class _Stopped(Exception):
    pass


class _Unstable(Exception):
    pass


def _unsafe_name(name):
    """Check one component *before* Win32 can open a different entry."""
    if ":" in name:
        return True
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    # Python 3.12 has the device test but lacks isreserved's character checks.
    return (
        name.endswith((" ", "."))
        or any(c in '*?"<>|' or ord(c) < 32 for c in name)
        or PureWindowsPath(name).is_reserved()
    )


def _validate_path(path):
    if os.name == "nt":
        for part in path.parts:
            if part not in (path.anchor, "..") and _unsafe_name(part):
                raise ValueError(f"Ambiguous or reserved Windows path: {path!s}")
    return path


def _entry(st, *, path=None, stream=None):
    flags = getattr(st, "st_file_attributes", 0)
    if flags & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE):
        kind = "special"
    elif stat.S_ISREG(st.st_mode):
        kind = "file"
    elif stat.S_ISDIR(st.st_mode):
        kind = "directory"
    else:
        kind = "special"
    if os.name != "nt":
        stamp = st.st_ctime_ns
    elif kind == "file" and stream is not None:
        stamp = _winchange.file_stamp(stream)
    elif kind == "file" and path is not None:
        stamp = _winchange.path_stamp(path)
    else:
        stamp = getattr(st, "st_birthtime_ns", 0)
    return Entry(kind, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, stamp)


def _root(path):
    if not os.fspath(path):
        raise ValueError("Choose a directory.")
    path = _validate_path(Path(path))
    if _entry(path.lstat()).kind != "directory":
        raise ValueError(
            f"Expected a regular directory, not a link or special file: {path}"
        )
    return _validate_path(path.resolve(strict=True))


def _inside(path, root):
    # Also catch aliases such as a mapped drive and its network share.
    return (
        path == root
        or root in path.parents
        or any(parent.samefile(root) for parent in (path, *path.parents))
    )


def _external(path, roots, *, previous=False):
    path = _validate_path(Path(path))
    if not path.name:
        raise ValueError(f"Invalid output filename: {path}")
    parent = _validate_path(path.parent.resolve(strict=True))
    if not parent.is_dir() or any(_inside(parent, root) for root in roots):
        raise ValueError(f"Choose an existing directory outside both trees: {path}")
    target = parent / path.name
    if previous:
        if _entry(target.lstat()).kind != "file":
            raise ValueError(f"Expected a checkpoint file: {path}")
    elif os.path.lexists(target):
        raise FileExistsError(f"Output already exists: {target}")
    return target


def _read_cache(path, header):
    cache = {}
    with path.open("r", encoding="ascii") as src:
        if json.loads(src.readline()) != header:
            raise ValueError("Checkpoint does not belong to this pair of folders.")
        for line in src:
            if not line.endswith("\n"):  # power loss during the last append
                break
            record = json.loads(line)
            if not (
                isinstance(record, list)
                and len(record) == 3
                and isinstance(record[0], str)
            ):
                raise ValueError("Malformed checkpoint record.")
            cache[record[0]] = record[1:]
    return cache


def _inventory(root, stop, notify):
    """Use lstat rather than DirEntry.stat so Windows supplies the file ID."""
    entries, errors = {}, {}
    todo = [root]
    while todo:
        stop()
        folder = todo.pop()
        key = folder.relative_to(root).as_posix()
        try:
            directory = _entry(folder.lstat())
            if directory.kind != "directory" or (
                key in entries and entries[key] != directory
            ):
                errors[key] = "unstable"
                continue
            entries[key] = directory
            with os.scandir(folder) as children:
                for child in children:
                    stop()
                    name = child.name if key == "." else key + "/" + child.name
                    notify(name)
                    # Win32 can normalize "IMG.jpg." to "IMG.jpg", so even
                    # lstat and fstat may agree while inspecting the wrong file.
                    if os.name == "nt" and _unsafe_name(child.name):
                        errors[name] = "unsafe_name"
                        continue
                    obj = Path(child.path)
                    try:
                        item = _entry(obj.lstat(), path=obj)
                        entries[name] = item
                        if item.kind == "special" or item.device != directory.device:
                            errors[name] = "skipped"
                        elif item.kind == "directory":
                            todo.append(obj)
                    except OSError:
                        errors[name] = "unreadable"
        except OSError:
            errors[key] = "unreadable"
    return entries, errors


def _first_difference(x, y):
    low, high = 0, len(x)
    while high - low > 1:
        middle = (low + high) // 2
        if x[low:middle] == y[low:middle]:
            low = middle
        else:
            high = middle
    return low


def _compare(left, right, old, new, stop, on_block=None):
    """Compare streams together. Size alone cannot establish a matching prefix."""
    with left.open("rb") as src, right.open("rb") as dst:

        def stable():
            if (
                _entry(os.fstat(src.fileno()), stream=src) != old
                or _entry(os.fstat(dst.fileno()), stream=dst) != new
            ):
                raise _Unstable

        stable()
        offset = 0
        end = min(old.size, new.size)
        difference = None
        while offset < end:
            stop()
            n = min(CHUNK, end - offset)
            x, y = src.read(n), dst.read(n)
            if len(x) != n or len(y) != n:
                raise _Unstable
            if x != y:
                difference = offset + _first_difference(x, y)
                break
            offset += n
            if on_block and offset < end:
                on_block(offset, end)
        if offset == end and old.size == new.size and (src.read(1) or dst.read(1)):
            raise _Unstable
        stable()
        if difference is not None:
            return "changed", difference
        if old.size > new.size:
            return "truncated", None
        if old.size < new.size:
            return "larger", None
        return "matched", None


def _names(entries, originals):
    result = defaultdict(list)
    for path, item in entries.items():
        if item.kind == "file" and path not in originals:
            result[(unicodedata.normalize("NFC", path).casefold(), item.size)].append(
                path
            )
    return result


def _possible_moves(issues, left, right, original_ids):
    """Pair only unambiguous, nonempty files. Size is a filter, never proof."""
    missing, extra = {}, {}
    for row in issues:
        kind, path = row["kind"], row["path"]
        if kind == "missing":
            entry, buckets = left[path], missing
        elif kind == "extra":
            entry, buckets = right[path], extra
        else:
            continue
        if entry.kind != "file" or not entry.size:
            continue
        buckets[entry.size] = None if entry.size in buckets else row
    for size, src in missing.items():
        dst = extra.get(size)
        if not src or not dst:
            continue
        file = right[dst["path"]]
        if (file.device, file.inode) not in original_ids:
            yield src, dst


def _verdict(counts, cancelled, files):
    if cancelled or any(counts[k] for k in ("unreadable", "unstable", "skipped")):
        return "incomplete"
    if any(
        counts[k] for k in ("missing", "truncated", "larger", "changed", "conflict")
    ):
        return "different"
    if not files or counts["resumed"] or counts["extra"]:
        return "review"
    if counts["matched"] != files:
        return "incomplete"
    return "verified"


def _report_path(path, roots):
    target = _external(path, roots)
    if target.suffix.lower() not in (".html", ".json"):
        raise ValueError("Use .html or .json for the report.")
    return target


def _write_report(result, path, lang):
    content = (
        render(result, lang)
        if path.suffix.lower() == ".html"
        else json.dumps(result, indent=2)
    )
    with path.open("x", encoding="utf-8", errors="backslashreplace") as output:
        output.write(content)


def save_report(result, path, lang="en"):
    """Save a completed check without reading the files again."""
    roots = _root(result["source"]), _root(result["destination"])
    _write_report(result, _report_path(path, roots), lang)


def _list_path(path, roots):
    target = _external(path, roots)
    if target.suffix.lower() != ".txt":
        raise ValueError("Use .txt for the file list.")
    return target


def save_list(result, path, *, indices=None):
    """Write only eligible paths, in the current filtered order if supplied."""
    selected = recopy_indices(result)
    if indices is not None:
        allowed = set(selected)
        selected = list(dict.fromkeys(indices))
        if any(i not in allowed for i in selected):
            raise ValueError("Invalid file list.")
    if not selected:
        raise ValueError("No files to list.")
    roots = _root(result["source"]), _root(result["destination"])
    output = _list_path(path, roots)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        for i in selected:
            stream.write(result["issues"][i]["path"] + "\n")


def _priority(issue):
    # Keep the limited desktop and CLI previews useful in a large shared
    # destination. Preserve scan order within each group.
    kind = issue["kind"]
    if kind in ("changed", "truncated", "larger", "conflict"):
        return 0
    return {"missing": 2, "extra": 3}.get(kind, 1)


def verify(
    source,
    destination,
    *,
    checkpoint=None,
    resume=None,
    report=None,
    recopy_list=None,
    lang="en",
    progress=None,
    cancel=None,
):
    """Inspect folders. Any requested output must be a new file outside both trees."""
    if lang not in ("en", "zh"):
        raise ValueError("Language must be en or zh.")
    src, dst = roots = _root(source), _root(destination)
    if _inside(src, dst) or _inside(dst, src):
        raise ValueError("Choose separate, non-nested folders.")
    export = _report_path(report, roots) if report is not None else None
    listing = _list_path(recopy_list, roots) if recopy_list is not None else None
    state = _external(checkpoint, roots) if checkpoint is not None else None
    if state and (state.suffix.lower() != ".jsonl" or state == export):
        raise ValueError("Choose a separate .jsonl checkpoint file.")
    header = {"spaceproof": 1, "source": str(src), "destination": str(dst)}
    cache = (
        _read_cache(_external(resume, roots, previous=True), header) if resume else {}
    )
    counts = dict.fromkeys(KINDS, 0)
    issues = []
    located = []
    cancelled = False
    phase, done, total = "scan", 0, 0
    last = 0.0
    left, right = {}, {}
    same_volume = src.stat().st_dev == dst.stat().st_dev

    def notify(path="", force=False, *, offset=0, pair_bytes=0):
        nonlocal last
        if progress and (force or time.monotonic() - last >= 0.1):
            last = time.monotonic()
            progress(
                {
                    "phase": phase,
                    "done": done,
                    "total": total,
                    "path": path,
                    "offset": offset,
                    "pair_bytes": pair_bytes,
                }
            )

    def block_progress(offset, pair_bytes):
        notify(name, offset=offset, pair_bytes=pair_bytes)

    def stop():
        if cancel is not None and cancel.is_set():
            raise _Stopped

    def issue(path, kind, **fields):
        counts[kind] += 1
        issues.append(
            dict(path=path, kind=kind, detail=explain(lang, kind, **fields), **fields)
        )

    def scan(root):
        return _inventory(root, stop, notify)

    with ExitStack() as stack:
        log = None
        if state:
            log = stack.enter_context(state.open("x", encoding="ascii", newline="\n"))
            print(json.dumps(header), file=log, flush=True)
        try:
            notify(force=True)
            left, e1 = scan(src)
            right, e2 = scan(dst)
            blocked = set(e1) | set(e2)
            for side, errors in (("source", e1), ("destination", e2)):
                for path, kind in sorted(errors.items()):
                    if kind == "unsafe_name":
                        issue(path, "skipped", side=side, unsafe_name=True)
                    else:
                        issue(path, kind, side=side)
            alternatives = _names(right, left)
            original_ids = (
                {
                    (x.device, x.inode)
                    for x in left.values()
                    if x.kind == "file" and x.inode
                }
                if same_volume
                else set()
            )
            names = sorted((left.keys() | right.keys()) - {"."})
            phase, total = "compare", len(names)
            notify(force=True)
            # Count completed paths, never the file that is still being read.
            for done, name in enumerate(names):
                stop()
                a, b = left.get(name), right.get(name)
                notify(name)
                if blocked and (
                    name in blocked
                    or any(p.as_posix() in blocked for p in Path(name).parents)
                ):
                    continue
                if a is None:
                    issue(
                        name,
                        "extra",
                        destination_bytes=b.size if b.kind == "file" else None,
                    )
                elif b is None:
                    candidates = alternatives.get(
                        (unicodedata.normalize("NFC", name).casefold(), a.size)
                    )
                    hint = (
                        candidates[0]
                        if a.kind == "file" and candidates and len(candidates) == 1
                        else ""
                    )
                    issue(
                        name,
                        "missing",
                        candidate=hint,
                        source_bytes=a.size if a.kind == "file" else None,
                    )
                elif a.kind != b.kind:
                    issue(name, "conflict")
                elif a.kind == "file":
                    if (b.device, b.inode) in original_ids:
                        issue(name, "conflict", shared=True)
                        continue
                    signatures = [list(a), list(b)]
                    if cache.get(name) == signatures:
                        counts["resumed"] += 1
                    else:
                        try:
                            kind, offset = _compare(
                                src / name,
                                dst / name,
                                a,
                                b,
                                stop,
                                block_progress if progress else None,
                            )
                        except _Unstable:
                            issue(name, "unstable")
                            continue
                        except OSError:
                            issue(name, "unreadable")
                            continue
                        if kind != "matched":
                            issue(
                                name,
                                kind,
                                source_bytes=a.size,
                                destination_bytes=b.size,
                                offset=offset,
                            )
                            continue
                        counts["matched"] += 1
                    if log is not None:
                        print(json.dumps([name, *signatures]), file=log, flush=True)
            # Compare only pairs that are unique on both sides. This can explain
            # a missing path, but never increases the count of matching paths.
            pairs = list(_possible_moves(issues, left, right, original_ids))
            if pairs:
                phase, done, total = "locate", 0, len(pairs)
                notify(force=True)
            for done, (original, other) in enumerate(pairs):
                stop()
                name, alt = original["path"], other["path"]
                notify(name)
                try:
                    kind, _ = _compare(
                        src / name,
                        dst / alt,
                        left[name],
                        right[alt],
                        stop,
                        block_progress if progress else None,
                    )
                except _Unstable:
                    issue(name, "unstable")
                    continue
                except OSError:
                    issue(name, "unreadable")
                    continue
                if kind == "matched":
                    located.append((original, other))
                elif original.get("candidate") == alt:
                    original["candidate_differs"] = True
                    original["detail"] = describe(original, lang)
            phase, done, total = "rescan", 0, 0
            notify(force=True)
            for root, first, errors, side in (
                (src, left, e1, "source"),
                (dst, right, e2, "destination"),
            ):
                final, failures = scan(root)
                for path in sorted(
                    first.keys() | final.keys() | failures.keys() | errors.keys()
                ):
                    if first.get(path) != final.get(path) or failures.get(
                        path
                    ) != errors.get(path):
                        issue(path, "unstable", side=side)
            stop()
        except _Stopped:
            cancelled = True
    if not cancelled and not any(
        counts[k] for k in ("unstable", "unreadable", "skipped")
    ):
        for original, other in located:
            for row, alt in ((original, other), (other, original)):
                row["same_content_at"] = alt["path"]
                row["detail"] = describe(row, lang)
    files = sum(entry.kind == "file" for entry in left.values())
    issues.sort(key=_priority)
    result = {
        "source": str(src),
        "destination": str(dst),
        "source_files": files,
        "counts": counts,
        "issues": issues,
        "status": _verdict(counts, cancelled, files),
        "cancelled": cancelled,
        "same_volume": same_volume,
        "finished_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    if os.name == "nt" and not same_volume:
        result["shared_disks"] = _winchange.shared_disks(src, dst)
    if listing:
        result["recopy_list"] = None
        if recopy_indices(result):
            save_list(result, listing)
            result["recopy_list"] = str(listing)
    if export:
        _write_report(result, export, lang)
    return result
