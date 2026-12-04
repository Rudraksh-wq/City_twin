"""Shared helpers: skip files that already exist unless --force is given."""

import argparse
import sys
import urllib.request
from pathlib import Path

from citycare.config import ROOT


def force_flag(description: str) -> bool:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--force", action="store_true", help="download even if the file exists")
    return parser.parse_args().force


def should_skip(target: Path, force: bool) -> bool:
    if target.exists() and not force:
        print(f"skip: {target.name} already exists (use --force to replace)")
        return True
    return False


def manual(target: Path, page: str, what: str) -> None:
    print(f"manual download needed: open {page}\n  save {what} as {target.relative_to(ROOT)}")


def download(url: str, target: Path, force: bool) -> bool:
    if should_skip(target, force):
        return True
    request = urllib.request.Request(url, headers={"User-Agent": "citycare-fetch"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
    except OSError as error:
        print(f"failed: {url}: {error}", file=sys.stderr)
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    print(f"saved: {target.relative_to(ROOT)} ({len(body)} bytes)")
    return True
