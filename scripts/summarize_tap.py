#!/usr/bin/env python3
"""Summarise per-file TAP logs from nginx-tests into counts and a Markdown table.

Each test file is run on its own and its combined output is written to
<name>.tap; the exit status is recorded in status.tsv as "<name>\t<rc>".
This script reads that directory and reports how many test files passed,
failed or were skipped, how many assertions passed, failed or were skipped,
and which files failed.
"""
import argparse
import pathlib
import re
import sys

PLAN = re.compile(r"^1\.\.(\d+)\s*(?:#\s*(SKIP|TODO)\b(.*))?$", re.I)
RESULT = re.compile(r"^(ok|not ok)\b(?:\s+\d+)?(?:\s+-\s+.*?)?(?:\s+#\s*(SKIP|TODO)\b.*)?$", re.I)


def read_status(directory):
    status_path = directory / "status.tsv"
    if not status_path.exists():
        return {p.stem: 0 for p in sorted(directory.glob("*.tap"))}
    status = {}
    for line in status_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name, _, rc = line.partition("\t")
        status[name] = int(rc) if rc.strip().lstrip("-").isdigit() else 1
    return status


def summarize(directory):
    status = read_status(directory)
    files = passed_files = failed_files = skipped_files = 0
    passed_asserts = failed_asserts = skipped_asserts = 0
    failed_names = []
    skipped_names = []
    for name, rc in status.items():
        tap = directory / f"{name}.tap"
        files += 1
        raw = tap.read_text(encoding="utf-8", errors="replace") if tap.exists() else ""
        file_skipped = False
        file_failed = rc != 0
        for line in raw.splitlines():
            stripped = line.strip()
            plan = PLAN.match(stripped)
            if plan:
                directive = (plan.group(2) or "").upper()
                if directive == "SKIP" and plan.group(1) == "0":
                    file_skipped = True
                    skipped_asserts += 1
                continue
            result = RESULT.match(stripped)
            if not result:
                continue
            verdict = result.group(1).lower()
            directive = (result.group(2) or "").upper()
            if directive == "SKIP":
                skipped_asserts += 1
            elif directive == "TODO":
                continue
            elif verdict == "ok":
                passed_asserts += 1
            else:
                failed_asserts += 1
                file_failed = True
        if file_failed:
            failed_files += 1
            failed_names.append(name)
        elif file_skipped:
            skipped_files += 1
            skipped_names.append(name)
        else:
            passed_files += 1
    return {
        "files": files,
        "passed_files": passed_files,
        "failed_files": failed_files,
        "skipped_files": skipped_files,
        "passed_asserts": passed_asserts,
        "failed_asserts": failed_asserts,
        "skipped_asserts": skipped_asserts,
        "failed_names": failed_names,
        "skipped_names": skipped_names,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tapdir", help="directory with <name>.tap files and status.tsv")
    ap.add_argument("--summary", help="append a Markdown table to this file")
    ap.add_argument("--commit", default="", help="nginx-tests commit recorded in the summary")
    args = ap.parse_args()

    directory = pathlib.Path(args.tapdir)
    if not directory.is_dir():
        print(f"::error::TAP directory not found: {directory}", file=sys.stderr)
        sys.exit(1)
    stats = summarize(directory)
    if stats["files"] == 0:
        print(f"::error::no TAP logs found in {directory}", file=sys.stderr)
        sys.exit(1)

    print(f"files={stats['files']} passed_files={stats['passed_files']} "
          f"failed_files={stats['failed_files']} skipped_files={stats['skipped_files']}")
    print(f"assertions: passed={stats['passed_asserts']} failed={stats['failed_asserts']} "
          f"skipped={stats['skipped_asserts']}")

    if args.summary:
        lines = [
            "",
            "| item | count |",
            "| --- | --- |",
        ]
        if args.commit:
            lines.append(f"| nginx-tests commit | `{args.commit}` |")
        lines += [
            f"| test files | {stats['files']} |",
            f"| passed files | {stats['passed_files']} |",
            f"| failed files | {stats['failed_files']} |",
            f"| skipped files | {stats['skipped_files']} |",
            f"| passed assertions | {stats['passed_asserts']} |",
            f"| failed assertions | {stats['failed_asserts']} |",
            f"| skipped assertions | {stats['skipped_asserts']} |",
        ]
        if stats["failed_names"]:
            lines += ["", "Failed files:", ""]
            lines += [f"- `{name}`" for name in stats["failed_names"][:60]]
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
