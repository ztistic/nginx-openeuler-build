#!/usr/bin/env python3
"""Detect the upstream versions to build and decide whether a build is needed.

Sources:
  nginx   - https://nginx.org/en/download.html, the row labelled "Stable version"
  OpenSSL - https://openssl-library.org/source/, the release table row marked [LTS]

Both pages are parsed as HTML; an unexpected layout fails loudly instead of
producing an empty version. The tag under check is
"nginx-<nginx>-openssl-<openssl>" plus TAG_SUFFIX ("-rc" by default, empty
for the stable release flow). The result is written to stdout in key=value
form, ready to be appended to $GITHUB_OUTPUT.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

NGINX_URL = "https://nginx.org/en/download.html"
OPENSSL_URL = "https://openssl-library.org/source/"
UA = "nginx-openeuler-build"


def log(msg):
    print(msg, file=sys.stderr)


def die(msg):
    print(f"::error::{msg}", file=sys.stderr)
    sys.exit(1)


def fetch(url, token=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def nginx_stable():
    """Return the version in the "Stable version" row of the download page."""
    html = fetch(NGINX_URL)
    idx = html.find("Stable version")
    if idx < 0:
        die("nginx download page has no \"Stable version\" marker")
    match = re.search(r"nginx-(\d+\.\d+\.\d+)\.tar\.gz", html[idx:idx + 2000])
    if not match:
        die("could not read the stable nginx version from the download page")
    return match.group(1)


def openssl_lts():
    """Return the version in the [LTS] row of the OpenSSL source table."""
    html = fetch(OPENSSL_URL)
    for row in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        if "[LTS]" not in row:
            continue
        match = re.search(r"openssl-(\d+\.\d+\.\d+)\.tar\.gz", row)
        if match:
            return match.group(1)
        die("the [LTS] row has no openssl-<version>.tar.gz link")
    die("OpenSSL source page has no row marked [LTS]")


def release_exists(repo, tag, token):
    """True if the release exists, False on 404, exit on any other failure."""
    url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            json.load(resp)
            return True
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        # A rate limit or an outage must not look like "no release yet":
        # that would rebuild and republish on every failed API call.
        die(f"GitHub API returned HTTP {exc.code} for {tag}; refusing to guess")
    return False


def main():
    repo = os.environ.get("REPO", "")
    token = os.environ.get("GH_TOKEN", "")
    force = os.environ.get("FORCE", "0") == "1"
    if not repo or not token:
        die("REPO and GH_TOKEN are required")

    # A manual override replaces the detected value, but detection still runs
    # so a broken upstream page is reported instead of silently ignored.
    detected_nginx = nginx_stable()
    detected_openssl = openssl_lts()
    log(f"detected nginx {detected_nginx} / openssl {detected_openssl}")

    nginx_version = os.environ.get("NGINX_OVERRIDE") or detected_nginx
    openssl_version = os.environ.get("OPENSSL_OVERRIDE") or detected_openssl
    suffix = os.environ.get("TAG_SUFFIX", "-rc")
    tag = f"nginx-{nginx_version}-openssl-{openssl_version}{suffix}"
    log(f"nginx stable: {nginx_version}")
    log(f"openssl LTS:  {openssl_version}")
    log(f"tag:          {tag}")

    # An override means the caller asked for this exact pair, so build it even
    # when the RC tag already exists; force does the same for the detected pair.
    overridden = bool(os.environ.get("NGINX_OVERRIDE") or os.environ.get("OPENSSL_OVERRIDE"))
    if force or overridden:
        log("force/override requested; building regardless of existing releases")
        should_build = True
    else:
        should_build = not release_exists(repo, tag, token)
        log(f"release {tag} exists: {not should_build}")

    print(f"should_build={str(should_build).lower()}")
    print(f"nginx_version={nginx_version}")
    print(f"openssl_version={openssl_version}")
    print(f"tag={tag}")


if __name__ == "__main__":
    main()
