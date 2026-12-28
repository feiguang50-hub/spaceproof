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
        self.assertIn("仅在副本中 501", preview)
        self.assertIn("first", preview)
        browser = w.findings
        self.assertEqual(len(browser.matches), 502)
        self.assertEqual(len(browser.table.get_children()), 200)
        browser.next.invoke()
        browser.next.invoke()
        self.assertEqual(len(browser.table.get_children()), 102)
        self.assertTrue(browser.next.instate(["disabled"]))
        browser.previous.invoke()
        self.assertEqual(browser.page, 1)
        browser.category.current(1)
        browser.filter()
        self.assertEqual(len(browser.matches), 1)
        self.assertEqual(browser.page, 0)
        browser.category.current(0)
        browser.term.set("dscf_500")
        browser.filter()
        self.assertEqual(len(browser.matches), 1)
        self.assertIn("DSCF_500.jpg", w.details.get("1.0", "end"))
        w.paths[2].set(str(self.base / "next.html"))
        self.assertIs(w.last_report, result)
        output = self.base / "full.html"
        with patch(
            "spaceproof.gui.filedialog.asksaveasfilename", return_value=str(output)
        ):
            w.save_button.invoke()
        self.assertEqual(output.read_text(encoding="utf-8").count("<tr><td>"), 502)
        self.assertEqual(browser.term.get(), "dscf_500")
        self.assertEqual(len(browser.matches), 1)
        w.paths[1].set("")
        self.assertIsNone(w.last_report)
        self.assertTrue(w.save_button.instate(["disabled"]))

    def test_filter_and_copy_paths(self):
        w = self.window
        for name in ("one", "two"):
            (self.a / "照片").mkdir(exist_ok=True)
            (self.a / "照片" / name).touch()
        (self.b / "照片").mkdir()
        self.compare()
        browser = w.findings
        browser.term.set("missing")
        browser.filter()
        self.assertTrue(browser.copy.instate(["disabled"]))
        self.assertNotIn("照片/one", w.details.get("1.0", "end"))
        browser.term.set("照片\\")
        browser.filter()
        browser.select_page()
        self.root.update()
        with (
            patch.object(browser, "clipboard_clear"),
            patch.object(browser, "clipboard_append") as append,
        ):
            browser.copy.invoke()
            append.assert_called_once_with("照片/one\n照片/two")
        self.assertIn("2", browser.feedback["text"])

    def test_quoted_windows_path_and_option_toggle(self):
        w = self.window
        self.assertIsNotNone(w.mark)
        for field in w.paths[:2]:
            field.set(f'"{field.get()}"')
        w.more.invoke()
        self.assertTrue(w.options.get())
        output = self.base / "unused.html"
        w.paths[2].set(str(output))
        w.more.invoke()
        self.assertFalse(w.options.get())
        self.assertEqual(self.compare()["status"], "verified")
        self.assertFalse(output.exists())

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
