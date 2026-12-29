"""Integration tests use disposable directories, never a real backup."""

import itertools
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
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

    @unittest.skipUnless(os.name == "nt", "Windows volume metadata")
    def test_local_disk_overlap(self):
        from spaceproof import _winchange

        for first, second, expected in (
            ({0, 1}, {0}, [0]),
            ({1, 2, 3}, {3, 1}, [1, 3]),
            ({0}, {1}, []),
            ({0}, set(), None),
        ):
            with (
                self.subTest(first=first, second=second),
                patch.object(_winchange, "_disk_numbers", side_effect=(first, second)),
            ):
                self.assertEqual(_winchange.shared_disks(self.a, self.b), expected)
        with patch.object(
            _winchange, "_disk_numbers", side_effect=OSError("unavailable")
        ):
            self.assertIsNone(_winchange.shared_disks(self.a, self.b))

    def test_disk_advice_is_separate_from_file_verdict(self):
        from spaceproof.report import disk_note, render

        self.pair()
        row = self.check("verified")
        row.update(same_volume=False, shared_disks=[0])
        self.assertIn("共用磁盘 0", render(row, "zh"))
        self.assertIn("普通文件内容一致", render(row, "zh"))
        self.assertIn("Both volumes use disk 0", render(row, "en"))
        row["shared_disks"] = None
        self.assertIn("无法确认", render(row, "zh"))
        self.assertIn("could not identify", render(row, "en"))
        row["shared_disks"] = []
        self.assertEqual(disk_note(row, "en"), "")
        self.assertEqual(row["status"], "verified")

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

    def test_live_progress_counts_completed_paths_and_bytes(self):
        self.pair("large", b"123456789abc", b"123456789abc")
        events = []
        with patch.object(engine, "CHUNK", 4), patch.object(engine, "time") as clock:
            clock.monotonic.side_effect = itertools.count()
            self.check("verified", progress=events.append)
        blocks = [e for e in events if e["pair_bytes"]]
        self.assertEqual([e["offset"] for e in blocks], [4, 8])
        for event in blocks:
            self.assertEqual(event["phase"], "compare")
            self.assertEqual(event["path"], "large")
            self.assertEqual((event["done"], event["total"]), (0, 1))
            self.assertEqual(event["pair_bytes"], 12)

    def test_stop_inside_pair_cannot_resume_that_pair_as_matched(self):
        self.pair("large", b"123456789abc", b"123456789abc")
        stop = threading.Event()

        def interrupt(event):
            if event["offset"]:
                stop.set()

        with patch.object(engine, "CHUNK", 4), patch.object(engine, "time") as clock:
            clock.monotonic.side_effect = itertools.count()
            partial = self.check(
                "incomplete", progress=interrupt, cancel=stop, checkpoint=self.state
            )
        self.assertTrue(partial["cancelled"])
        self.assertEqual(partial["counts"]["matched"], 0)
        result = self.check("verified", resume=self.state)
        self.assertEqual(result["counts"]["resumed"], 0)

    def test_show_one_sided_sizes_even_when_zero(self):
        (self.a / "only here").touch()
        (self.a / "empty folder").mkdir()
        (self.b / "other").write_bytes(b"hi")
        by_path = {i["path"]: i for i in self.check("different")["issues"]}
        self.assertIsNone(by_path["empty folder"]["source_bytes"])
        self.assertEqual(by_path["only here"]["source_bytes"], 0)
        self.assertEqual(by_path["other"]["destination_bytes"], 2)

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

        self.assertTrue(any(row.get("candidate_differs") for row in issues))

    def test_secondary_read_failure_withholds_pair_and_list(self):
        (self.a / "first.jpg").write_bytes(b"original")
        (self.b / "second.jpg").write_bytes(b"original")
        listing = self.folder / "planned.txt"
        for problem in [OSError(), engine._Unstable()]:
            with (
                self.subTest(problem=type(problem)),
                patch.object(engine, "_compare", side_effect=problem),
            ):
                result = self.check("incomplete", recopy_list=listing)
                self.assertFalse(
                    any("same_content_at" in row for row in result["issues"])
                )
                self.assertIsNone(result["recopy_list"])
                self.assertFalse(listing.exists())

    def test_empty_source_needs_review(self):
        self.check("review")

    def test_destination_extras_need_review(self):
        self.pair()
        (self.b / "extra").touch()
        self.assertEqual(self.check("review")["counts"]["extra"], 1)

    def test_important_findings_precede_extra_paths(self):
        for i in range(501):
            (self.b / f"DSCF_{i:04}.jpg").touch()
        self.pair("ZZZ_RAW_1.NEF", b"X", b"Y")
        result = self.check("different")
        self.assertEqual(result["counts"]["extra"], 501)
        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["issues"][0]["path"], "ZZZ_RAW_1.NEF")
        output = self.folder / "result.html"
        with patch.object(engine, "_compare", side_effect=AssertionError):
            engine.save_report(result, output, "zh")
        document = output.read_text(encoding="utf-8")
        self.assertIn("首处差异", document)
        self.assertIn("DSCF_0500.jpg", document)
        with self.assertRaises(FileExistsError):
            engine.save_report(result, output)
        with self.assertRaises(ValueError):
            engine.save_report(result, self.a / "unsafe.html")

    def test_cancelled_report_does_not_suggest_a_clean_check(self):
        self.pair()
        event = threading.Event()
        event.set()
        output = self.folder / "interrupted.html"
        result = self.check("incomplete", cancel=event, report=output)
        self.assertTrue(result["cancelled"])
        document = output.read_text(encoding="utf-8")
        self.assertIn("Stopped early", document)
        self.assertNotIn("No path differences", document)

    def test_ambiguous_windows_names(self):
        for name in ("IMG.jpg.", "IMG.jpg ", "NUL", "COM1.txt", "prn.foo", "a:b"):
            with self.subTest(name=name):
                self.assertTrue(engine._unsafe_name(name))
        for name in (".git", "photo 2.jpg", "company", "prn-backup"):
            self.assertFalse(engine._unsafe_name(name))

    @unittest.skipUnless(os.name == "nt", "Win32 alias handling")
    def test_reserved_root_and_output_paths_are_rejected(self):
        self.pair()
        with self.assertRaises(ValueError):
            verify(str(self.a) + ".", self.b)
        with self.assertRaises(ValueError):
            self.check("verified", report=self.folder / "NUL.html")

    @unittest.skipUnless(os.name == "nt", "NTFS raw filenames")
    def test_trailing_dot_and_space_cannot_match_a_neighbor(self):
        self.pair("IMG.jpg", b"XY", b"XY")
        for suffix in (".", " "):
            for root, value in ((self.a, b"1234"), (self.b, b"9876")):
                raw = "\\\\?\\" + str(root / "IMG.jpg") + suffix
                try:
                    with open(raw, "xb") as fp:
                        self.addCleanup(os.unlink, raw)
                        fp.write(value)
                except OSError as exc:
                    self.skipTest(f"Cannot create raw NTFS names: {exc}")
        result = self.check("incomplete")
        self.assertEqual(result["counts"]["matched"], 1)
        self.assertEqual(result["counts"]["skipped"], 4)
        self.assertTrue(all(issue["unsafe_name"] for issue in result["issues"]))
        self.assertEqual(
            {issue["path"] for issue in result["issues"]}, {"IMG.jpg.", "IMG.jpg "}
        )

    @unittest.skipIf(os.name == "nt", "Valid POSIX filenames")
    def test_posix_names_are_still_byte_compared(self):
        self.pair("IMG.jpg", b"XY", b"XY")
        self.pair("IMG.jpg.", b"1234", b"9876")
        self.assertEqual(self.check("different")["counts"]["changed"], 1)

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

    @unittest.skipUnless(os.name == "nt", "Windows change time")
    def test_ntfs_late_rewrite_with_restored_mtime(self):
        self.pair()
        copy = self.b / "one"
        before = copy.stat()
        initial = engine._winchange.path_stamp(copy)
        if not initial:
            self.skipTest("Metadata change time unavailable")

        def change(event):
            if event["phase"] == "rescan" and not event["path"]:
                # Get past the tick that created the file.
                time.sleep(0.03)
                copy.write_bytes(b"other")
                os.utime(copy, ns=(before.st_atime_ns, before.st_mtime_ns))

        result = self.check("incomplete", progress=change, checkpoint=self.state)
        self.assertEqual(result["issues"][0]["kind"], "unstable")
        self.assertEqual(result["issues"][0]["side"], "destination")
        self.assertEqual(
            self.check("different", resume=self.state)["counts"]["changed"], 1
        )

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

    def test_renamed_data_stays_a_path_difference(self):
        from spaceproof.plan import recopy_indices

        (self.a / "before.nef").write_bytes(b"image")
        (self.b / "new").mkdir()
        (self.b / "new" / "after.nef").write_bytes(b"image")
        result = self.check("different", lang="zh")
        rows = {i["path"]: i for i in result["issues"]}
        self.assertEqual(rows["before.nef"]["same_content_at"], "new/after.nef")
        self.assertEqual(rows["new/after.nef"]["same_content_at"], "before.nef")
        self.assertIn("逐字节一致", rows["before.nef"]["detail"])
        self.assertEqual(result["counts"]["matched"], 0)
        self.assertEqual(recopy_indices(result), [])
        self.assertEqual(result["counts"]["extra"], 2)
        self.assertEqual(result["counts"]["missing"], 1)

    def test_equal_size_is_not_a_move_and_ambiguous_pairs_are_skipped(self):
        from spaceproof.plan import recopy_indices

        (self.a / "one").write_bytes(b"abc")
        (self.b / "two").write_bytes(b"abd")
        result = self.check("different")
        self.assertFalse(any("same_content_at" in i for i in result["issues"]))
        self.assertEqual(recopy_indices(result), [0])
        (self.b / "third").write_bytes(b"abc")
        (self.a / "zero").touch()
        (self.b / "empty").touch()
        with patch.object(engine, "_compare", side_effect=AssertionError):
            result = self.check("different")
        self.assertFalse(any("same_content_at" in i for i in result["issues"]))

    def test_file_list_skips_extra_ambiguous_and_conflicted_paths(self):
        from spaceproof.plan import recopy_indices

        self.pair("cut", b"whole", b"wh")
        self.pair("change", b"123", b"456")
        self.pair("long", b"a", b"ab")
        self.pair("keep")
        (self.a / "folder").mkdir()
        (self.a / "folder" / "zero").touch()
        (self.b / "other").touch()
        (self.a / "case").write_bytes(b"1")
        (self.b / "CASE").write_bytes(b"22")
        (self.a / "block").mkdir()
        (self.a / "block" / "child").touch()
        (self.b / "block").touch()
        result = self.check("different")
        expected = ["change", "cut", "long", "folder/zero"]
        self.assertEqual(
            [result["issues"][i]["path"] for i in recopy_indices(result)], expected
        )
        output = self.folder / "list.txt"
        engine.save_list(result, output)
        self.assertEqual(output.read_bytes(), ("\n".join(expected) + "\n").encode())
        with self.assertRaises(FileExistsError):
            engine.save_list(result, output)
        with self.assertRaises(ValueError):
            engine.save_list(result, self.a / "out.txt")
        with self.assertRaises(ValueError):
            engine.save_list(result, self.folder / "out.cmd")
        subset = self.folder / "subset.txt"
        indices = recopy_indices(result)
        engine.save_list(result, subset, indices=[indices[2], indices[0]])
        self.assertEqual(subset.read_bytes(), b"long\nchange\n")
        with self.assertRaises(ValueError):
            engine.save_list(result, self.folder / "out.txt", indices=[-1])
        result["status"] = "incomplete"
        self.assertEqual(recopy_indices(result), [])
        with self.assertRaises(ValueError):
            engine.save_list(result, self.folder / "partial.txt")

    def test_cancel_during_relocation_never_suggests_recopy(self):
        from spaceproof.plan import recopy_indices

        (self.a / "one").write_bytes(b"abc")
        (self.b / "two").write_bytes(b"abc")
        cancel = threading.Event()

        def interrupt(event):
            if event["phase"] == "locate":
                cancel.set()

        result = self.check("incomplete", progress=interrupt, cancel=cancel)
        self.assertTrue(result["cancelled"])
        self.assertFalse(any("same_content_at" in i for i in result["issues"]))
        self.assertEqual(recopy_indices(result), [])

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

        listing = self.folder / "missing.txt"
        empty = run(3, "review", "--recopy-list", listing)
        self.assertIsNone(empty["recopy_list"])
        self.assertFalse(listing.exists())
        self.pair()
        report = self.folder / "out.json"
        doc = run(0, "verified", "--report", report)
        self.assertEqual(json.loads(report.read_bytes()), doc)
        run(2, "incomplete", "--report", report)
        (self.a / "missing").touch()
        doc = run(1, "different", "--recopy-list", listing)
        self.assertEqual(Path(doc["recopy_list"]), listing.resolve())
        self.assertEqual(listing.read_bytes(), b"missing\n")
        run(2, "incomplete", "--recopy-list", listing)
        run(2, "incomplete", "--recopy-list", self.a / "list.txt")
        self.assertFalse((self.a / "list.txt").exists())
        run(1, "different")


if __name__ == "__main__":
    unittest.main()
