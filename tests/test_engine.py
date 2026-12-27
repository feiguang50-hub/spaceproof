"""Integration tests use disposable directories, never a real backup."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from spaceproof import engine, verify


class Verification(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.a, self.b = self.folder / "original", self.folder / "copy"
        self.a.mkdir()
        self.b.mkdir()
        self.state = self.folder / "progress.jsonl"

    def pair(self, name="one", a=b"hello", b=b"hello"):
        for folder, data in ((self.a, a), (self.b, b)):
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def check(self, status, **kwargs):
        result = verify(self.a, self.b, **kwargs)
        self.assertEqual(result["status"], status, result)
        return result

    def test_files_are_read_only_and_mtimes_do_not_have_to_match(self):
        self.pair("照片/day 1/a.JPG")
        self.pair("empty", b"", b"")
        os.utime(self.b / "empty", (100000, 100000))

        def snapshot():
            return [
                (p, p.stat().st_mtime_ns, p.read_bytes())
                for p in sorted(self.folder.rglob("*"))
                if p.is_file()
            ]

        before = snapshot()
        result = self.check("verified")
        self.assertEqual(result["counts"]["matched"], 2)
        self.assertEqual(result["issues"], [])
        self.assertEqual(snapshot(), before)

    def test_byte_offset_after_chunk_boundary(self):
        data = b"x" * (engine.CHUNK + 12)
        self.pair("film", data + b"1a", data + b"2a")
        problem = self.check("different")["issues"][0]
        self.assertEqual((problem["kind"], problem["offset"]), ("changed", len(data)))

    def test_truncated_only_if_prefix(self):
        self.pair("a", b"abcdef", b"abc")
        self.pair("b", b"abcdef", b"abd")
        self.pair("c", b"abc", b"abcdef")
        issues = self.check("different")["issues"]
        self.assertEqual(
            [i["kind"] for i in issues], ["truncated", "changed", "larger"]
        )
        self.assertEqual(issues[1]["offset"], 2)

    def test_missing_directory_and_file(self):
        (self.a / "empty").mkdir()
        (self.a / "photo").touch()
        self.assertEqual(self.check("different")["counts"]["missing"], 2)

    def test_case_hint_is_not_proof(self):
        (self.a / "img").write_bytes(b"A")
        (self.b / "IMG").write_bytes(b"B")
        issues = self.check("different")["issues"]
        self.assertEqual(
            next(i for i in issues if i["kind"] == "missing")["candidate"], "IMG"
        )

    def test_empty_source_needs_review(self):
        self.check("review")

    def test_destination_extras_need_review(self):
        self.pair()
        (self.b / "extra").touch()
        self.assertEqual(self.check("review")["counts"]["extra"], 1)

    def test_directory_file_conflict(self):
        (self.a / "foo").mkdir()
        (self.b / "foo").touch()
        self.assertEqual(self.check("different")["counts"]["conflict"], 1)

    def test_hardlinks_to_any_original_are_not_independent(self):
        self.pair()
        (self.a / "two").write_bytes(b"hello")
        os.link(self.a / "one", self.b / "two")
        self.assertTrue(self.check("different")["issues"][0]["shared"])

    def test_symlinks_are_not_followed(self):
        self.pair()
        try:
            (self.b / "link").symlink_to(self.a, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        self.assertEqual(self.check("incomplete")["counts"]["skipped"], 1)
        with self.assertRaises(ValueError):
            verify(self.b / "link", self.b)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX only")
    def test_special_files_not_opened(self):
        os.mkfifo(self.a / "pipe")
        self.assertEqual(self.check("incomplete")["counts"]["skipped"], 1)

    def test_unreadable_file(self):
        self.pair()
        with patch.object(engine, "_compare", side_effect=PermissionError):
            self.assertEqual(self.check("incomplete")["counts"]["unreadable"], 1)

    def test_unreadable_tree(self):
        self.pair()
        with patch.object(os, "scandir", side_effect=PermissionError):
            self.assertEqual(self.check("incomplete")["counts"]["unreadable"], 2)

    def test_rescan_catches_late_change(self):
        self.pair()

        def change(event):
            if event["phase"] == "rescan" and not event["path"]:
                (self.b / "one").write_bytes(b"more data")

        result = self.check("incomplete", progress=change)
        self.assertGreater(result["counts"]["unstable"], 0)

    def test_resume_only_finished_files(self):
        self.pair()
        self.pair("two")
        stop = threading.Event()
        compare = engine._compare

        def first(*args):
            match = compare(*args)
            stop.set()
            return match

        with patch.object(engine, "_compare", side_effect=first):
            result = self.check("incomplete", checkpoint=self.state, cancel=stop)
            self.assertTrue(result["cancelled"])
        with self.state.open("ab") as log:
            log.write(b'["partial')
        result = self.check("review", resume=self.state)
        self.assertEqual(result["counts"]["resumed"], 1)
        self.assertEqual(result["counts"]["matched"], 1)
        self.check("verified")

    def test_changed_size_invalidates_checkpoint(self):
        self.pair()
        self.check("verified", checkpoint=self.state)
        (self.b / "one").write_bytes(b"hel")
        self.assertEqual(
            self.check("different", resume=self.state)["counts"]["truncated"], 1
        )

    def test_wrong_pair_or_bad_record_rejected(self):
        self.pair()
        self.check("verified", checkpoint=self.state)
        with self.assertRaises(ValueError):
            verify(self.b, self.a, resume=self.state)
        with self.state.open("ab") as log:
            log.write(b"{}\n")
        with self.assertRaises(ValueError):
            verify(self.a, self.b, resume=self.state)

    def test_overlapping_folders_rejected(self):
        for src, dst in [
            (self.a, self.a),
            (self.folder, self.a),
            (self.b, self.folder),
        ]:
            with self.assertRaises(ValueError):
                verify(src, dst)

    def test_never_write_into_trees_or_overwrite(self):
        self.pair()
        for option, suffix in [("checkpoint", ".jsonl"), ("report", ".html")]:
            for root in (self.a, self.b):
                path = root / ("out" + suffix)
                with self.assertRaises(ValueError):
                    verify(self.a, self.b, **{option: path})
                self.assertFalse(path.exists())
            path = self.folder / ("out" + suffix)
            path.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                verify(self.a, self.b, **{option: path})
            self.assertEqual(path.read_bytes(), b"keep")

    def test_html_is_escaped_and_localized(self):
        self.pair("A&B", b"hello", b"hell")
        path = self.folder / "diff.html"
        self.check("different", lang="zh", report=path)
        html = path.read_text(encoding="utf-8")
        self.assertIn("A&amp;B", html)
        self.assertIn("副本较短", html)

    def test_cli_json_and_exit_codes(self):
        def run(code, status, *extra):
            result = subprocess.run(
                [sys.executable, "-m", "spaceproof", self.a, self.b, "--json", *extra],
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, code, result.stderr)
            doc = json.loads(result.stdout)
            self.assertEqual(doc["status"], status)
            return doc

        run(3, "review")
        self.pair()
        report = self.folder / "out.json"
        doc = run(0, "verified", "--report", report)
        self.assertEqual(json.loads(report.read_bytes()), doc)
        run(2, "incomplete", "--report", report)
        (self.a / "missing").touch()
        run(1, "different")


if __name__ == "__main__":
    unittest.main()
