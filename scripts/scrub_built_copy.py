#!/usr/bin/env python3
"""Build-time copy scrub for GENERATED pages (2026-12-01 pipeline directive).

generate-blogs.js re-renders the category/batch posts from data/*.json on every
build — data JSON intentionally keeps raw $ figures, so source-only repair can't
hold for those files. This runs the same PASS1/PASS2 cascade from repair_copy.py
over generated outputs right after node generate-blogs.js, before they are
copied into _site. Idempotent; guards href/dp/tag/disclosure counts per file.

Usage: python3 scripts/scrub_built_copy.py <dir> [<dir> ...]   (only *.html)
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from repair_copy import PASS1, PASS2, guard_snapshot  # noqa: E402


def scrub(path: Path) -> bool:
    orig = path.read_text(errors="ignore")
    t = orig
    for rx, rep in PASS1:
        t = rx.sub(rep, t)
    for rx, rep in PASS2:
        t = rx.sub(rep, t)
    if guard_snapshot(orig) != guard_snapshot(t):
        print(f"SCRUB-ABORT {path}: guard counts changed")
        return False
    if t != orig:
        path.write_text(t)
        return True
    return False


def main():
    changed = 0
    for arg in sys.argv[1:]:
        p = Path(arg)
        files = sorted(p.glob("*.html")) if p.is_dir() else ([p] if p.is_file() else [])
        for f in files:
            if f.name.startswith("custom-"):
                continue
            if scrub(f):
                changed += 1
                print("scrubbed:", f)
    print(f"SCRUB_BUILT: {changed} file(s) cleaned")


if __name__ == "__main__":
    main()
