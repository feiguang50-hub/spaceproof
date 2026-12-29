"""Command line entry point for SpaceProof."""

import argparse
import json
import signal
import sys
import threading

from . import __version__, verify
from .report import LABELS, error_message, finding_label, notes, visible


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="spaceproof",
        description="Check a completed folder copy. Never copies or deletes files.",
        epilog="Exit codes: 0 freshly matched, 1 differences, 2 incomplete/error, 3 review needed.",
    )
    parser.add_argument(
        "--version", action="version", version="%(prog)s " + __version__
    )
    parser.add_argument("source", help="Original folder")
    parser.add_argument("destination", help="Copied folder")
    parser.add_argument(
        "--report",
        metavar="NEW.html",
        help="New .html or .json file outside both trees",
    )
    parser.add_argument(
        "--recopy-list",
        metavar="NEW.txt",
        help="Write relative file paths to review for recopy, only when available",
    )
    parser.add_argument(
        "--checkpoint", metavar="NEW.jsonl", help="Write progress to a new checkpoint"
    )
    parser.add_argument(
        "--resume", metavar="OLD.jsonl", help="Reuse prior matches (review status only)"
    )
    parser.add_argument(
        "--lang",
        choices=("en", "zh"),
        default="en",
        help="Report and terminal language",
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit the full result on stdout as JSON"
    )
    args = parser.parse_args(argv)
    cancel = threading.Event()
    old = signal.signal(signal.SIGINT, lambda *_: cancel.set())
    interactive = sys.stderr.isatty() and not args.json
    words = LABELS[args.lang]
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

    def progress(event):
        if interactive:
            count = f"{event['done']:,} / {event['total']:,}" if event["total"] else ""
            if event["pair_bytes"]:
                pct = 100 * event["offset"] // event["pair_bytes"]
                count += f"    {pct}% " + (
                    "当前文件" if args.lang == "zh" else "of this file"
                )
            print(
                f"\r{event['phase']:<8} {count:<48}",
                file=sys.stderr,
                end="",
                flush=True,
            )

    try:
        result = verify(
            args.source,
            args.destination,
            checkpoint=args.checkpoint,
            resume=args.resume,
            report=args.report,
            recopy_list=args.recopy_list,
            lang=args.lang,
            cancel=cancel,
            progress=progress,
        )
    except (ValueError, OSError, RuntimeError) as error:
        message = error_message(error, args.lang)
        if args.json:
            print(json.dumps({"status": "incomplete", "error": message}))
        else:
            print("\n" + words["incomplete"] + "\n" + message, file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGINT, old)
        if interactive:
            print(file=sys.stderr)
    status = result["status"]
    if args.json:
        print(json.dumps(result))
    else:
        print(words[status])
        print(words["files"], result["source_files"])
        for kind, count in result["counts"].items():
            if count or kind == "matched":
                print(f"  {words[kind]}  {count:,}")
        for item in result["issues"][:15]:
            print(
                visible(
                    f"{finding_label(item, args.lang)} · {item['path']} · {item['detail']}"
                )
            )
        if len(result["issues"]) > 15:
            print(
                "… 使用 --report 查看全部"
                if args.lang == "zh"
                else "… Use --report for all findings."
            )
        for line in notes(result, args.lang):
            print(line)
        if args.report:
            print(visible(args.report))
        if args.recopy_list:
            listing = result["recopy_list"]
            if listing:
                print(
                    ("补拷清单  " if args.lang == "zh" else "Recopy list  ")
                    + visible(listing)
                )
            else:
                print(
                    "未生成补拷清单。"
                    if args.lang == "zh"
                    else "No recopy list written."
                )
    return {"verified": 0, "different": 1, "incomplete": 2, "review": 3}[status]


if __name__ == "__main__":
    sys.exit(main())
