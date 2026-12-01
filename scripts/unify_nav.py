#!/usr/bin/env python3
"""Unify site header/footer nav across index, blog index, posts, comparisons.

Canonical nav (2026-12-01): Home · Made in USA · Blog · About · Privacy
Idempotent — files already containing /made-in-usa/ in their nav are skipped.
"""
import re
import sys
from pathlib import Path

LOGO = '<a href="/" class="logo">WorthItGoods</a>'
ITEMS = [("/", "Home"), ("/made-in-usa/", "Made in USA"), ("/blog.html", "Blog"),
         ("/about.html", "About"), ("/privacy.html", "Privacy")]

NAV_MULTI = ('<nav>\n        ' + LOGO + '\n        <ul>\n'
             + "".join(f'          <li><a href="{h}">{t}</a></li>\n' for h, t in ITEMS)
             + '        </ul>\n      </nav>')
NAV_COMPACT = ('<header><nav>' + LOGO + '<ul>'
               + "".join(f'<li><a href="{h}">{t}</a></li>' for h, t in ITEMS)
               + '</ul></nav></header>')

RX_MULTI = re.compile(r'<nav>\s*' + re.escape(LOGO) + r'\s*<ul>.*?</ul>\s*</nav>', re.S)
RX_COMPACT = re.compile(r'<header><nav>\s*' + re.escape(LOGO) + r'\s*<ul>.*?</ul>\s*</nav></header>', re.S)


def fix_footer(t):
    def _f(m):
        block = m.group(0)
        if "/made-in-usa/" in block:
            return block
        mm = re.search(r'(<a href="/" style="color: #ff9a56[^"]*">Home</a>)', block)
        if not mm:
            return block
        add = ('\n            <a href="/made-in-usa/" style="color: #ff9a56; text-decoration: none; margin: 0 10px;">Made in USA</a>'
               '\n            <a href="/about.html" style="color: #ff9a56; text-decoration: none; margin: 0 10px;">About</a>')
        return block[:mm.end()] + add + block[mm.end():]
    return re.sub(r'<footer[\s\S]*?</footer>', _f, t)


def unify_file(path: Path):
    try:
        t = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    orig = t
    if RX_COMPACT.search(t):
        t = RX_COMPACT.sub(NAV_COMPACT, t)
    elif RX_MULTI.search(t) or ("<nav>" in t and LOGO in t):
        t = RX_MULTI.sub(NAV_MULTI, t)
    if "<footer" in t:
        t = fix_footer(t)
    if t != orig:
        path.write_text(t, encoding="utf-8")
        return True
    return False


def main():
    changed = 0
    for arg in sys.argv[1:]:
        p = Path(arg)
        files = sorted(p.glob("*.html")) if p.is_dir() else ([p] if p.is_file() else [])
        for f in files:
            if unify_file(f):
                changed += 1
                print("nav unified:", f)
    print(f"UNIFY_NAV: {changed} file(s) updated")


if __name__ == "__main__":
    main()
