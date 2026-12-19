#!/usr/bin/env python3
"""Expand config/bases.tsv into a GitHub Actions matrix.

bases.tsv is the single source of truth for the (glibc base, openEuler
release, base image, status) mapping. This script turns it into the
`include` list consumed by the image, testenv and nginx workflows, so the
mapping rules live in one place and can be exercised locally without CI.
"""
import argparse
import json
import pathlib
import sys

IMAGE_REPO = "openeuler-nginx-build-env"
TEST_IMAGE_REPO = "openeuler-nginx-test-env"
RUNNERS = {"arm64": "ubuntu-24.04-arm", "x86_64": "ubuntu-24.04"}
ARCHES = list(RUNNERS)
DEFAULT_CONFIG = pathlib.Path(__file__).resolve().parent.parent / "config" / "bases.tsv"


def load_rows(path):
    rows = []
    for lineno, raw in enumerate(pathlib.Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in raw.split("\t")]
        if len(parts) != 4:
            sys.exit(f"{path}:{lineno}: expected 4 tab-separated columns")
        glibc, release, base_image, status = parts
        if status not in ("ready", "planned"):
            sys.exit(f"{path}:{lineno}: unknown status {status!r}")
        rows.append({"glibc": glibc, "release": release, "base_image": base_image, "status": status})
    return rows


def expand(rows, glibc, arch, owner, include_planned=False):
    if glibc == "all":
        selected = [r for r in rows if r["status"] == "ready"
                    or (include_planned and r["status"] == "planned")]
    else:
        selected = [r for r in rows if r["glibc"] == glibc]
    if not selected:
        known = ", ".join(r["glibc"] for r in rows)
        sys.exit(f"unknown glibc base {glibc!r} (known: {known})")

    archs = ARCHES if arch == "all" else [arch]
    for a in archs:
        if a not in RUNNERS:
            sys.exit(f"unknown arch {a!r} (known: {ARCHES})")

    owner = owner.lower()
    out = []
    for r in selected:
        for a in archs:
            tag = f"{r['release']}-glibc{r['glibc']}-{a}"
            out.append({
                "glibc": r["glibc"],
                "release": r["release"],
                "base_image": r["base_image"],
                "arch": a,
                "runner": RUNNERS[a],
                "tag": tag,
                "toolchain_image": f"ghcr.io/{owner}/{IMAGE_REPO}:{tag}",
                "test_image": f"ghcr.io/{owner}/{TEST_IMAGE_REPO}:{tag}",
            })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=("image", "testenv", "nginx"), required=True)
    ap.add_argument("--glibc", default="all")
    ap.add_argument("--arch", default="all")
    ap.add_argument("--owner", required=True)
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--include-planned", action="store_true",
                    help="include planned rows in the all matrix (toolchain image prebuilds)")
    args = ap.parse_args()

    rows = load_rows(args.config)
    matrix = expand(rows, args.glibc, args.arch, args.owner,
                    include_planned=args.include_planned)
    if args.kind == "nginx":
        for item in matrix:
            item.pop("tag")
    print("include=" + json.dumps(matrix, separators=(",", ":")))


if __name__ == "__main__":
    main()
