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
        return self.wait_for_check()

    def wait_for_check(self):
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
        self.assertEqual(output.read_text(encoding="utf-8").count("</td></tr>"), 502)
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
        browser.select_all()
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

    def test_select_all_filtered_paths_across_pages_and_change_language(self):
        for i in range(237):
            (self.a / f"photo_{i:03}.jpg").write_bytes(b"x" * i)
        (self.b / "keep.txt").touch()
        w = self.window
        self.compare()
        f = w.findings
        f.term.set("PHOTO_")
        f.sort_by("source")
        f.select_button.invoke()
        self.root.update()
        self.assertIn("237", f.copy["text"])
        f.next.invoke()
        self.root.update()
        w.language.invoke()
        self.root.update()
        f = w.findings
        self.assertEqual((f.page, f.term.get(), f.order), (1, "PHOTO_", "source"))
        self.assertTrue(f.descending)
        self.assertEqual(len(f.table.selection()), 37)
        with (
            patch.object(f, "clipboard_clear"),
            patch.object(f, "clipboard_append") as append,
        ):
            f.copy.invoke()
            self.assertEqual(
                append.call_args.args[0].splitlines(),
                [f"photo_{i:03}.jpg" for i in reversed(range(237))],
            )
            last = f.table.get_children()[-1]
            f.table.selection_set(last)
            self.root.update()
            f.copy.invoke()
            self.assertEqual(append.call_args.args[0], "photo_000.jpg")
            f.select_all()
            f.select_button.invoke()
            self.assertTrue(f.copy.instate(["disabled"]))
            f.term.set("photo_21")
            f.select_all()
            f.copy.invoke()
            self.assertEqual(len(append.call_args.args[0].splitlines()), 10)
        w.swap_folders()
        self.assertIsNone(w.last_report)
        self.assertEqual(w.paths[0].get(), str(self.b))
        self.assertEqual(w.paths[1].get(), str(self.a))
        self.assertEqual(self.compare()["counts"]["extra"], 237)

    def test_sort_sizes_with_unknowns_and_keep_a_single_selection(self):
        (self.a / "big").write_bytes(b"1234567890")
        (self.a / "small").write_bytes(b"12")
        (self.b / "copy-only").touch()
        self.compare()
        f = self.window.findings
        f.sort_by("source")
        self.assertEqual(
            [f.items[i]["path"] for i in f.matches], ["big", "small", "copy-only"]
        )
        f.sort_by("source")
        self.assertEqual(
            [f.items[i]["path"] for i in f.matches], ["small", "big", "copy-only"]
        )
        f.category.current(1)
        f.filter()
        last = f.table.get_children()[-1]
        f.table.selection_set(last)
        self.root.update()
        self.window.switch()
        f = self.window.findings
        self.assertEqual(f.category.current(), 1)
        self.assertEqual(f.table.selection(), (last,))
        f.term.set("no such file")
        f.filter()
        self.window.switch()
        self.assertTrue(self.window.findings.copy.instate(["disabled"]))

    def test_short_screen_shows_results_even_while_resuming(self):
        w = self.window
        w.compact = True
        w.render()
        (self.a / "tiny").write_bytes(b"a")
        (self.b / "tiny").write_bytes(b"b")
        checkpoint = self.base / "check.jsonl"
        engine.verify(self.a, self.b, checkpoint=checkpoint)
        w.more.invoke()
        w.paths[4].set(str(checkpoint))
        result = self.compare()
        self.assertEqual(result["counts"]["resumed"], 1)
        self.assertEqual(w.findings.winfo_manager(), "grid")
        self.assertFalse(w.form.winfo_manager())
        self.assertEqual(w.panel_save.winfo_manager(), "pack")
        w.findings.term.set("tiny")
        w.findings.filter()
        w.panel_switch.invoke()
        self.assertEqual(w.form.winfo_manager(), "grid")
        self.assertEqual(w.paths[4].get(), str(checkpoint))
        self.assertFalse(w.findings.winfo_manager())
        w.switch()
        self.assertEqual(w.layout_mode, "settings")
        w.panel_switch.invoke()
        self.assertEqual(w.findings.term.get(), "tiny")
        self.assertEqual(w.findings.winfo_manager(), "grid")
        self.assertIn("Source 1 byte, copy 1 byte.", w.details.get("1.0", "end"))
        w.panel_switch.invoke()
        w.swap_folders()
        self.assertIsNone(w.last_report)
        self.assertFalse(w.panel_switch.winfo_manager())
        self.assertEqual(w.form.winfo_manager(), "grid")

    def test_filtered_recopy_export_is_sorted_across_pages(self):
        w = self.window
        for i in range(203):
            (self.a / f"图_{i:03}.jpg").write_bytes(b"x" * (i + 1))
        (self.a / "unrelated").touch()
        (self.b / "only in copy").write_bytes(b"ignored")
        self.compare()
        f = w.findings
        f.buttons["recopy"].invoke()
        f.sort_by("source")
        f.term.set("图_")
        output = self.base / "paths.txt"
        with patch(
            "spaceproof.gui.filedialog.asksaveasfilename", return_value=str(output)
        ):
            f.export_button.invoke()  # pending search has not reached the debounce delay
        expected = [f"图_{i:03}.jpg" for i in reversed(range(203))]
        self.assertEqual(output.read_text(encoding="utf-8").splitlines(), expected)
        self.assertIn("203", f.export_button["text"])
        self.assertEqual(len(f.table.get_children()), 200)
        f.next.invoke()
        self.assertEqual(len(f.table.get_children()), 3)
        w.switch()
        f = w.findings
        self.assertEqual((f.page, f.scope, f.term.get()), (1, "recopy", "图_"))
        f.term.set("absent")
        f.filter()
        self.assertTrue(f.export_button.instate(["disabled"]))
        f.buttons["all"].invoke()
        self.assertEqual(len(f.matches), 205)

    def test_alternate_paths_and_fresh_comparison(self):
        w = self.window
        (self.a / "雪.jpg").write_bytes(b"photo")
        (self.b / "after.jpg").write_bytes(b"photo")
        (self.a / "forgotten").write_bytes(b"missing")
        cache = self.base / "checkpoint.jsonl"
        engine.verify(self.a, self.b, checkpoint=cache)
        w.more.invoke()
        w.paths[4].set(str(cache))
        result = self.compare()
        self.assertEqual(result["counts"]["resumed"], 1)
        f = w.findings
        self.assertEqual(len(f.recopy), 1)
        f.buttons["recopy"].invoke()
        self.assertTrue(w.locators[1].instate(["disabled"]))
        f.buttons["moved"].invoke()
        f.term.set("AFTER")
        f.filter()
        self.assertEqual(tuple(f.table["displaycolumns"]), ("path", "other", "source"))
        self.assertEqual(len(f.matches), 1)
        self.assertEqual(f.table.set(str(f.matches[0]), "other"), "after.jpg")
        with (
            patch.object(f, "clipboard_clear"),
            patch.object(f, "clipboard_append") as append,
        ):
            f.copy.invoke()
            append.assert_called_once_with("雪.jpg\tafter.jpg")
        with patch("spaceproof._winshell.reveal") as reveal:
            for index, path in enumerate([self.a / "雪.jpg", self.b / "after.jpg"]):
                w.locators[index].invoke()
                # Windows may supply an 8.3 spelling for the temporary directory.
                reveal.assert_called_with(path.resolve(strict=True))
        (self.b / "after.jpg").rename(self.b / "雪.jpg")
        (self.b / "forgotten").write_bytes(b"missing")
        w.paths[2].set(str(self.base / "future.html"))
        w.panel_retry.invoke()
        self.wait_for_check()
        self.assertEqual(w.last_report["status"], "verified")
        self.assertEqual(w.last_report["counts"]["resumed"], 0)
        self.assertFalse((self.base / "future.html").exists())
        self.assertEqual(w.written, [])
        self.assertEqual(w.paths[4].get(), str(cache))
        self.assertEqual(w.paths[2].get(), str(self.base / "future.html"))

    def test_accept_folders_without_starting(self):
        w = self.window
        w.paths[0].set("")
        w.paths[1].set("")
        w.receive_folders([str(self.b)])
        w.receive_folders([str(self.a)])
        self.assertEqual([r.get() for r in w.paths[:2]], [str(self.b), str(self.a)])
        w.receive_folders([str(self.a), str(self.b)])
        w.receive_folders([str(self.b / "first")])
        self.assertEqual([r.get() for r in w.paths[:2]], [str(self.a), str(self.b)])
        self.assertFalse(w.running)
        self.assertIsNone(w.last_report)
