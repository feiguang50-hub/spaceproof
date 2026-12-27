"""Portable Windows launcher. Run SpaceProof.exe --self-test for a silent check."""

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

from spaceproof.gui import Window, main


def smoke_test():
    root = tk.Tk()
    root.withdraw()
    try:
        window = Window(root)
        if not window.mark:
            return 1
        with tempfile.TemporaryDirectory() as folder:
            original, copy = Path(folder) / "original", Path(folder) / "copy"
            for i, path in enumerate((original, copy)):
                path.mkdir()
                window.paths[i].set(str(path))
                (path / "example").write_bytes(bytes([i]))
            window.switch()
            window.start_button.invoke()
            deadline = time.monotonic() + 10
            while window.running and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            if not window.last_report or window.last_report["counts"]["changed"] != 1:
                return 1
            if len(window.findings.table.get_children()) != 1:
                return 1
        return 0
    finally:
        root.destroy()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        raise SystemExit(smoke_test())
    main()
