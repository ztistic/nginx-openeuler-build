#!/usr/bin/env python3
"""Build the nginx-tests section of the release notes from downloaded TAP logs.

Each test job uploads its TAP directory together with metadata.env, which
holds the nginx/OpenSSL versions, the test image and the nginx-tests commit.
This script verifies that every ready glibc/architecture combination is
present, reuses the TAP parser from summarize_tap.py for the counts, and
refuses to render a report when any test file or assertion failed.
"""
import argparse
import pathlib
import sys

import matrix
from summarize_tap import summarize


META_KEYS = (
    "nginx_version",
    "openssl_version",
    "glibc",
    "arch",
    "nginx_tests_commit",
    "test_image_ref",
    "test_image_digest",
)


def die(message):
    print(f"::error::{message}", file=sys.stderr)
    sys.exit(1)


def read_metadata(path):
    meta = {}
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        key, sep, value = raw.partition("=")
        if not sep:
            die(f"{path}:{lineno}: expected key=value")
        meta[key.strip()] = value.strip()
    for key in META_KEYS:
        if not meta.get(key):
            die(f"{path}: missing {key}")
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tapdir", help="directory containing one subdirectory per test artifact")
    ap.add_argument("--nginx-version", required=True)
    ap.add_argument("--openssl-version", required=True)
    ap.add_argument("--run-url", default="", help="link to the Actions run shown in the report")
    args = ap.parse_args()

    root = pathlib.Path(args.tapdir)
    if not root.is_dir():
        die(f"TAP directory not found: {root}")

    reports = {}
    for meta_path in sorted(root.rglob("metadata.env")):
        meta = read_metadata(meta_path)
        directory = meta_path.parent
        key = (meta["glibc"], meta["arch"])
        if key in reports:
            die(f"duplicate nginx-tests report for glibc {key[0]} {key[1]}")
        if (meta["nginx_version"] != args.nginx_version
                or meta["openssl_version"] != args.openssl_version):
            die(f"{meta_path}: metadata is for nginx {meta['nginx_version']} / "
                f"OpenSSL {meta['openssl_version']}, expected nginx {args.nginx_version} / "
                f"OpenSSL {args.openssl_version}")
        if not (directory / "status.tsv").is_file():
            die(f"{directory}: status.tsv is missing")
        stats = summarize(directory)
        if stats["files"] == 0:
            die(f"{directory}: no TAP logs found")
        if stats["failed_files"] or stats["failed_asserts"]:
            die(f"{meta['glibc']}/{meta['arch']}: {stats['failed_files']} test files and "
                f"{stats['failed_asserts']} assertions failed; refusing to write a passing report")
        reports[key] = (meta, stats)

    if not reports:
        die(f"no nginx-tests reports found under {root}")

    rows = matrix.load_rows(matrix.DEFAULT_CONFIG)
    expected = [(r["glibc"], a) for r in rows if r["status"] == "ready"
                for a in matrix.ARCHES]
    missing = [f"{g}/{a}" for g, a in expected if (g, a) not in reports]
    if missing:
        die("missing nginx-tests report for: " + ", ".join(missing))

    lines = ["## 验证", ""]
    if args.run_url:
        run_id = args.run_url.rstrip("/").rsplit("/", 1)[-1]
        lines.append(f"运行：[Actions run #{run_id}]({args.run_url})")
        lines.append("")

    lines += ["| 项目 | 值 |", "| --- | --- |"]
    commits = {key: reports[key][0]["nginx_tests_commit"] for key in expected}
    unique_commits = sorted(set(commits.values()))
    if len(unique_commits) == 1:
        lines.append(f"| nginx-tests commit | `{unique_commits[0]}` |")
    else:
        detail = "<br>".join(f"{g}/{a}: `{commits[(g, a)]}`" for g, a in expected)
        lines.append(f"| nginx-tests commit | {detail} |")

    lines += [
        "",
        "| glibc | arch | 文件（通过/失败/跳过） | 断言（通过/失败/跳过） | 测试镜像 digest |",
        "| --- | --- | --- | --- | --- |",
    ]
    for g, a in expected:
        meta, stats = reports[(g, a)]
        files = f"{stats['passed_files']} / {stats['failed_files']} / {stats['skipped_files']}"
        asserts = f"{stats['passed_asserts']} / {stats['failed_asserts']} / {stats['skipped_asserts']}"
        lines.append(f"| {g} | {a} | {files} | {asserts} | `{meta['test_image_digest']}` |")

    lines += [
        "",
        f"全部 {len(expected)} 个组合通过；跳过项为测试套件按可用模块或依赖缺失产生的 skip。",
        "",
        f"完整 TAP 日志见 Release 资产 `nginx-tests-tap-nginx-{args.nginx_version}-openssl-{args.openssl_version}.tar.gz`。",
    ]
    print("\n".join(lines))


if __name__ == "__main__":
    main()
