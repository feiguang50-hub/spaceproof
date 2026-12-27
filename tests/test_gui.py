"""Offline desktop checks on Windows without displaying a window."""

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from spaceproof import engine


@unittest.skipUnless(sys.platform == "win32", "Windows desktop integration")
class Desktop(unittest.TestCase):
    def setUp(self):
        from spaceproof.gui import Window, tk

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.window = window = Window(self.root)
        if not window.zh:
            window.switch()
        self.a, self.b = self.base / "source", self.base / "copy"
        for n, path in enumerate((self.a, self.b)):
            path.mkdir()
            window.paths[n].set(str(path))
            (path / "first").write_bytes(b"paired")

    def compare(self):
        self.window.start_button.invoke()
        deadline = time.monotonic() + 20
        while self.window.running:
            self.root.update()
            time.sleep(0.01)
            self.assertLess(time.monotonic(), deadline)
        return self.window.last_report

    def test_save_later_and_reset_on_input_change(self):
        w = self.window
        (self.b / "first").write_bytes(b"broken")
        for i in range(501):
            (self.b / f"DSCF_{i}.jpg").touch()
        result = self.compare()
        preview = w.details.get("1.0", "end")
        self.assertIn("内容不一致 1", preview)
        self.assertIn("仅目标存在 501", preview)
        self.assertIn("first", preview)
        w.paths[2].set(str(self.base / "next.html"))
        self.assertIs(w.last_report, result)
        output = self.base / "full.html"
        with patch(
            "spaceproof.gui.filedialog.asksaveasfilename", return_value=str(output)
        ):
            w.save_button.invoke()
        self.assertEqual(output.read_text(encoding="utf-8").count("<tr><td>"), 502)
        w.paths[1].set("")
        self.assertIsNone(w.last_report)
        self.assertTrue(w.save_button.instate(["disabled"]))

    def test_stopped_check_can_retry_without_overwriting(self):
        w = self.window
        w.options.set(True)
        w.toggle_options()
        output = self.base / "first.html"
        log = self.base / "first.jsonl"
        w.paths[2].set(str(output))
        w.paths[3].set(str(log))
        compare = engine._compare

        def stop_after_one(*args):
            match = compare(*args)
            w.stop.set()
            return match

        with patch.object(engine, "_compare", side_effect=stop_after_one):
            self.assertTrue(self.compare()["cancelled"])
        original = (output.read_bytes(), log.read_bytes())
        self.assertIn("first.jsonl", w.details.get("1.0", "end"))
        self.assertEqual(self.compare()["status"], "verified")
        self.assertEqual(original, (output.read_bytes(), log.read_bytes()))
        w.paths[2].set(str(output))
        self.assertIsNone(self.compare())
        self.assertIn("文件已存在", w.details.get("1.0", "end"))
