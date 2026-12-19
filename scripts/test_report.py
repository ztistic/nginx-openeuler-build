#!/usr/bin/env python3
"""Generate release notes and per-combination reports from nginx-tests TAP logs.

Reads the per-combination test artifacts (metadata.env, status.tsv and the
.tap files), verifies that every ready combination from config/bases.tsv is
present with zero failed files and zero failed assertions, then renders the
release/RC notes and stages one report directory per combination, ready to
be packed as tests-report-*.tar.gz assets.
"""
import argparse
import pathlib
import shutil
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


def package_stem(nginx, openssl, glibc, arch):
    return f"nginx-{nginx}-openssl{openssl}-glibc{glibc}-linux-{arch}"


def report_stem(nginx, openssl, glibc, arch):
    return f"tests-report-nginx-{nginx}-openssl{openssl}-glibc{glibc}-linux-{arch}"


def base_label(row):
    tag = row["base_image"].rsplit(":", 1)[-1]
    parts = tag.split("-")
    if len(parts) == 3 and parts[1] == "lts" and parts[2].startswith("sp"):
        return f"openEuler {parts[0]} LTS {parts[2].upper()}"
    return row["base_image"]


def render_combo_report(meta, stats, profile, run_url):
    glibc = meta["glibc"]
    arch = meta["arch"]
    lines = [
        f"# nginx-tests 报告：glibc {glibc} / {arch}",
        "",
        "| 项目 | 值 |",
        "| --- | --- |",
        f"| nginx | {meta['nginx_version']} |",
        f"| OpenSSL | {meta['openssl_version']} |",
        f"| profile | {profile} |",
        f"| glibc 基线 | {glibc} |",
        f"| 架构 | {arch} |",
        f"| nginx-tests commit | `{meta['nginx_tests_commit']}` |",
        f"| 测试镜像 | `{meta['test_image_ref']}` |",
        f"| 测试镜像 digest | `{meta['test_image_digest']}` |",
        "",
        "| 统计项 | 数量 |",
        "| --- | --- |",
        f"| 测试文件 | {stats['files']} |",
        f"| 通过文件 | {stats['passed_files']} |",
        f"| 失败文件 | {stats['failed_files']} |",
        f"| 跳过文件 | {stats['skipped_files']} |",
        f"| 通过断言 | {stats['passed_asserts']} |",
        f"| 失败断言 | {stats['failed_asserts']} |",
        f"| 跳过断言 | {stats['skipped_asserts']} |",
        "",
        "结果：通过；失败文件 0、失败断言 0。跳过项为测试套件按可用模块或依赖缺失产生的 skip。",
    ]
    if run_url:
        run_id = run_url.rstrip("/").rsplit("/", 1)[-1]
        lines += ["", f"Actions 运行：[Actions run #{run_id}]({run_url})"]
    lines += ["", "完整 TAP 日志位于本目录。"]
    return "\n".join(lines) + "\n"


def render_notes(args, rows, expected, reports):
    ngx = args.nginx_version
    ssl = args.openssl_version
    ready_rows = [r for r in rows if r["status"] == "ready"]
    baselines = "、".join(f"{r['glibc']}（{base_label(r)}）" for r in ready_rows)
    archs = "、".join(matrix.ARCHES)
    commits = {key: reports[key][0]["nginx_tests_commit"] for key in expected}
    unique_commits = sorted(set(commits.values()))
    if len(unique_commits) == 1:
        commit_text = f"`{unique_commits[0]}`"
    else:
        commit_text = "；".join(f"{g}/{a} `{commits[(g, a)]}`" for g, a in expected)
    first_g, first_a = expected[0]
    pkg = package_stem(ngx, ssl, first_g, first_a)
    rpt = report_stem(ngx, ssl, first_g, first_a)
    image_ref = reports[expected[0]][0]["test_image_ref"]
    image_repo = image_ref.rsplit(":", 1)[0]

    lines = []
    if args.prerelease:
        lines.append(
            f"> **预发布版本（Release Candidate）**：用于提前验证 nginx {ngx} 与 OpenSSL {ssl} 的构建产物，不是稳定版本。")
    else:
        lines.append(f"> **正式版本**：nginx {ngx} 与 OpenSSL {ssl} 的非官方、可重定位构建产物。")
    lines += [
        "",
        f"本发布提供 nginx {ngx} 与 OpenSSL {ssl} 的非官方、可重定位构建产物：OpenSSL 静态嵌入二进制，glibc 动态链接，无需 root 运行，默认监听 8080。共提供 {len(expected)} 个 glibc 基线 × 架构组合。",
        "",
        "## 版本与构建",
        "",
        "| 项目 | 值 |",
        "| --- | --- |",
        f"| nginx | {ngx}（上游 Stable） |",
        f"| OpenSSL | {ssl}（上游 LTS，静态嵌入） |",
        f"| profile | {args.profile} |",
        f"| glibc 基线 | {baselines} |",
        f"| 架构 | {archs} |",
        "",
        "## 下载与校验",
        "",
        "资产包含：",
        "",
        f"- {len(expected)} 个二进制包（如 `{pkg}.tar.gz`），每个包对应一个同名 `.tar.gz.sha256`",
        f"- {len(expected)} 个测试报告包（如 `{rpt}.tar.gz`），每个包对应一个同名 `.tar.gz.sha256`",
        "",
        "```bash",
        f"sha256sum --check {pkg}.tar.gz.sha256",
        f"sha256sum --check {rpt}.tar.gz.sha256",
        f"tar xzf {pkg}.tar.gz",
        f"cd {pkg}",
        "./sbin/nginx -p \"$PWD/\" -c conf/nginx.conf -t",
        "./sbin/nginx -p \"$PWD/\" -c conf/nginx.conf",
        "```",
        "",
        "完整说明见项目 README。",
        "",
        "## 验证",
        "",
        "测试使用：",
        "",
        f"- 测试套件：[nginx/nginx-tests](https://github.com/nginx/nginx-tests)（上游 `master`，commit {commit_text}）",
        f"- 测试环境：`{image_repo}`（与构建环境镜像同 tag，如 `<openEuler LTS 版本线>-glibc<基线>-<架构>`；digest 见下表）；镜像内置 Perl 测试栈（`prove`、`Test::More`、`IO::Socket::SSL`、`JSON::PP`、`FCGI` 等）",
        f"- 被测对象：上述 {len(expected)} 个 `profile={args.profile}` 的二进制包",
        "- 执行方式：GitHub Actions 托管 runner；以普通用户 `nobody` 逐个运行全部 `.t` 测试文件",
        "",
        "| glibc | arch | 测试镜像 digest | 文件（通过/失败/跳过） | 断言（通过/失败/跳过） |",
        "| --- | --- | --- | --- | --- |",
    ]
    for g, a in expected:
        meta, stats, _ = reports[(g, a)]
        files = f"{stats['passed_files']} / {stats['failed_files']} / {stats['skipped_files']}"
        asserts = f"{stats['passed_asserts']} / {stats['failed_asserts']} / {stats['skipped_asserts']}"
        lines.append(f"| {g} | {a} | `{meta['test_image_digest']}` | {files} | {asserts} |")
    lines += [
        "",
        f"全部 {len(expected)} 个组合通过；失败文件 0、失败断言 0。跳过项为测试套件按可用模块或依赖缺失产生的 skip。",
        "",
    ]
    if args.run_url:
        run_id = args.run_url.rstrip("/").rsplit("/", 1)[-1]
        lines.append(f"- Actions 运行：[Actions run #{run_id}]({args.run_url})")
    lines.append(f"- 完整 TAP 日志与每组合摘要：见 `tests-report-nginx-{ngx}-openssl{ssl}-glibc<基线>-linux-<架构>.tar.gz` 资产（内含 `REPORT.md`、`metadata.env`、`status.tsv` 和全部 `.tap`）")
    return "\n".join(lines) + "\n"


def stage_reports(stage_dir, expected, reports, args):
    stage = pathlib.Path(stage_dir)
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    for g, a in expected:
        meta, stats, source_dir = reports[(g, a)]
        stem = report_stem(args.nginx_version, args.openssl_version, g, a)
        target = stage / stem
        shutil.copytree(source_dir, target)
        (target / "REPORT.md").write_text(
            render_combo_report(meta, stats, args.profile, args.run_url),
            encoding="utf-8",
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tapdir", help="directory containing one subdirectory per test artifact")
    ap.add_argument("--nginx-version", required=True)
    ap.add_argument("--openssl-version", required=True)
    ap.add_argument("--profile", default="standard")
    ap.add_argument("--run-url", default="", help="link to the Actions run shown in the report")
    ap.add_argument("--prerelease", action="store_true", help="use Release Candidate wording")
    ap.add_argument("--notes-out", help="write the release notes to this file")
    ap.add_argument("--stage-dir", help="stage per-combination report directories here")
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
        reports[key] = (meta, stats, directory)

    if not reports:
        die(f"no nginx-tests reports found under {root}")

    rows = matrix.load_rows(matrix.DEFAULT_CONFIG)
    expected = [(r["glibc"], a) for r in rows if r["status"] == "ready"
                for a in matrix.ARCHES]
    missing = [f"{g}/{a}" for g, a in expected if (g, a) not in reports]
    if missing:
        die("missing nginx-tests report for: " + ", ".join(missing))

    notes = render_notes(args, rows, expected, reports)
    if args.stage_dir:
        stage_reports(args.stage_dir, expected, reports, args)
    if args.notes_out:
        pathlib.Path(args.notes_out).write_text(notes, encoding="utf-8")
    else:
        print(notes, end="")


if __name__ == "__main__":
    main()
