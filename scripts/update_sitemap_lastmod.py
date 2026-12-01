#!/usr/bin/env python3
"""Rewrite sitemap.xml <lastmod> from the real history of each file.

`lastmod` is a promise to crawlers. A hand-typed or blanket date is a false
signal, so this script derives it:

  * a file with uncommitted changes (or a brand-new file) counts as changed today;
  * every other file uses the author date of the last commit that touched it.

Run it before committing any change to a page, so the sitemap ships the same
date as the content it describes. `tests/test_seo_entity.py` checks that the
committed values are not older than the repository history, and the workflow
checks out with full history so that comparison means something.

Deliberately stdlib-only: it must run on the Mac Mini with the system Python.
"""

import datetime
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITEMAP = ROOT / "sitemap.xml"

LOC_PATTERN = re.compile(r"<url>\s*<loc>([^<]+)</loc>\s*<lastmod>([^<]*)</lastmod>", re.S)


def git(*args):
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def url_to_file(url):
    path = url.split("//", 1)[1]
    _, _, tail = path.partition("/")
    tail = tail.rstrip("/")
    if not tail:
        return ROOT / "index.html"
    candidate = ROOT / tail
    if candidate.is_dir():
        return candidate / "index.html"
    return ROOT / f"{tail}.html"


def is_shallow():
    return git("rev-parse", "--is-shallow-repository") == "true"


def real_lastmod(target):
    """Date this file last changed: today if dirty/untracked, else last commit date."""
    relative = target.relative_to(ROOT).as_posix()
    dirty = git("status", "--porcelain", "--", relative)
    if dirty:
        return datetime.date.today().isoformat()
    committed = git("log", "-1", "--format=%cs", "--", relative)
    if committed:
        return committed
    if is_shallow():
        # Shallow clone: history is not available, so keep whatever is published.
        return None
    return datetime.date.today().isoformat()


def main():
    if not SITEMAP.exists():
        print("no sitemap.xml", file=sys.stderr)
        return 1

    xml = SITEMAP.read_text(encoding="utf-8")
    changes = []

    def replace(match):
        url, current = match.group(1), match.group(2)
        target = url_to_file(url)
        if not target.exists():
            print(f"WARNING sitemap lists a page with no file: {url}", file=sys.stderr)
            return match.group(0)
        stamp = real_lastmod(target)
        if stamp is None:
            print(f"KEEP {url} {current} (shallow clone, no history)", file=sys.stderr)
            return match.group(0)
        if stamp != current:
            changes.append((url, current, stamp))
        return match.group(0).replace(f"<lastmod>{current}</lastmod>", f"<lastmod>{stamp}</lastmod>")

    updated = LOC_PATTERN.sub(replace, xml)
    if updated != xml:
        SITEMAP.write_text(updated, encoding="utf-8")

    for url, old, new in changes:
        print(f"{old} -> {new}  {url}")
    print(f"lastmod updated on {len(changes)} url(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
