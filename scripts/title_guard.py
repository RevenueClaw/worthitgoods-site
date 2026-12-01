#!/usr/bin/env python3
"""Pre-publish title-similarity guard (2026-12-01 directive: >=0.80 overlap rejected).

Token-overlap (Jaccard) on content words, case/punctuation-insensitive.
Used by publish_comparison.py (hard reject) and as a CLI audit over all
public blog/comparison titles.
"""
import re
import sys
import html as _html
from pathlib import Path

STOP = {"the", "a", "an", "and", "or", "for", "that", "this", "with", "under",
        "over", "is", "are", "not", "but", "vs", "in", "on", "at", "to", "of",
        "it", "its", "s", "t", "best", "our", "new", "top", "2026", "worthit",
        "worth", "it", "goods", "picks", "guide"}


def words(title: str):
    t = _html.unescape(re.sub(r"<[^>]+>", " ", str(title or "")))
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in STOP and len(w) > 1}


def overlap(a: str, b: str) -> float:
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def max_overlap(title: str, titles):
    best, hit = 0.0, None
    for t in titles:
        if not t or words(t) == words(title):
            pass
        ov = overlap(title, t)
        if ov > best:
            best, hit = ov, t
    return best, hit


def strip_tags(s: str) -> str:
    return _html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def audit(root: Path, threshold: float = 0.80):
    """Fail if two public blog titles overlap >= threshold."""
    titles = []
    for f in sorted(root.glob("blog/*.html")):
        if f.name.startswith("custom-"):
            continue
        m = re.search(r"<title>(.*?)</title>", f.read_text(errors="ignore"), re.S)
        if m:
            titles.append((f.name, strip_tags(m.group(1)).replace(" - WorthIt Goods", "")))
    bad = []
    for i in range(len(titles)):
        for j in range(i + 1, len(titles)):
            ov = overlap(titles[i][1], titles[j][1])
            if ov >= threshold:
                bad.append((ov, titles[i][0], titles[j][0]))
    for ov, a, b in bad:
        print(f"DUP TITLE {ov:.2f}: {a}  <->  {b}")
    return bad


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    bad = audit(root)
    if bad:
        print(f"TITLE GUARD: {len(bad)} duplicate-title pair(s) >= 0.80 overlap")
        sys.exit(1)
    print("TITLE GUARD: OK")
