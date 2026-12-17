#!/usr/bin/env python3
"""Summarise a prove TAP archive into counts and a Markdown table.

prove --archive stores the raw TAP output of every test file in a tar. This
script reads that tar and reports how many test files ran, how many passed,
failed or were skipped, and which files failed.
"""
import argparse
import re
import sys
import tarfile

PLAN = re.compile(r"^1\.\.(\d+)\s*(?:#\s*(SKIP|TODO)\b(.*))?$", re.I)
RESULT = re.compile(r"^(ok|not ok)\b(?:\s+\d+)?(?:\s+-\s+.*?)?(?:\s+#\s*(SKIP|TODO)\b.*)?$", re.I)


def summarize(path):
    files = passed = failed = skipped = 0
    skipped_files = []
    failed_files = []
    with tarfile.open(path) as tar:
        for member in tar.getmembers():
            if not member.isfile() or not member.name.endswith(".t"):
                continue
            files += 1
            raw = tar.extractfile(member).read().decode("utf-8", "replace")
            lines = raw.splitlines()
            file_skipped = False
            file_failed = False
            for line in lines:
                plan = PLAN.match(line.strip())
                if plan:
                    directive = (plan.group(2) or "").upper()
                    if directive == "SKIP" and plan.group(1) == "0":
                        file_skipped = True
                        skipped += 1
                    continue
                result = RESULT.match(line.strip())
                if not result:
                    continue
                verdict = result.group(1).lower()
                directive = (result.group(2) or "").upper()
                if directive == "SKIP":
                    skipped += 1
                elif directive == "TODO":
                    continue
                elif verdict == "ok":
                    passed += 1
                else:
                    failed += 1
                    file_failed = True
            if file_skipped:
                skipped_files.append(member.name)
            if file_failed:
                failed_files.append(member.name)
    return {
        "files": files,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "skipped_files": skipped_files,
        "failed_files": failed_files,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("archive", help="TAP archive written by prove --archive")
    ap.add_argument("--summary", help="append a Markdown table to this file")
    args = ap.parse_args()

    try:
        stats = summarize(args.archive)
    except FileNotFoundError:
        print(f"::error::TAP archive not found: {args.archive}", file=sys.stderr)
        sys.exit(1)

    print(f"files={stats['files']}")
    print(f"passed={stats['passed']}")
    print(f"failed={stats['failed']}")
    print(f"skipped={stats['skipped']}")

    if args.summary:
        lines = [
            "",
            "| item | count |",
            "| --- | --- |",
            f"| test files | {stats['files']} |",
            f"| passed | {stats['passed']} |",
            f"| failed | {stats['failed']} |",
            f"| skipped | {stats['skipped']} |",
        ]
        if stats["failed_files"]:
            lines.append("")
            lines.append("Failed files:")
            lines.append("")
            lines.extend(f"- `{name}`" for name in stats["failed_files"][:40])
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
