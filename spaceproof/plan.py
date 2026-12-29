"""Group existing findings without copying, moving or deleting any files."""

import unicodedata
from pathlib import PurePosixPath


def _spelling(path):
    return unicodedata.normalize("NFC", path).casefold()


def recopy_indices(result):
    """Return file rows worth reviewing for a recopy from the original."""
    if result["status"] == "incomplete":
        return []
    items = result["issues"]
    conflicts = {row["path"] for row in items if row["kind"] == "conflict"}
    # A differently cased destination can refer to the same Windows path.
    aliases = {_spelling(row["path"]) for row in items if row["kind"] == "extra"}
    keep = []
    for i, row in enumerate(items):
        if row["kind"] not in ("missing", "changed", "truncated", "larger"):
            continue
        if (
            row.get("source_bytes") is None
            or row.get("same_content_at")
            or row.get("candidate")
        ):
            continue
        name = row["path"]
        if not name.isprintable() or _spelling(name) in aliases:
            continue
        if conflicts and any(
            p.as_posix() in conflicts for p in PurePosixPath(name).parents
        ):
            continue
        keep.append(i)
    return keep


def byte_label(size, zh=False):
    if size < 1024:
        return (
            f"{size:,} 字节" if zh else f"{size:,} {'byte' if size == 1 else 'bytes'}"
        )
    value = float(size)
    for unit in ("KiB", "MiB", "GiB", "TiB", "PiB"):
        value /= 1024
        if value < 1024:
            break
    return f"{value:,.1f} {unit}"
