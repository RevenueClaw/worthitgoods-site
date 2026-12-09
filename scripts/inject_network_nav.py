#!/usr/bin/env python3
"""Inject the cross-network contextual nav block into every built HTML page.

Batch C (Item 3, 2026-12-07) — additive. Faithful copy of the block rendered by
`cross_network.py --site worthitgoods` (6-property network map). Only the 6 LIVE
properties; disclosure-safe; no money-page template/copy touched.

Idempotent (marker "Part of our network"), runs at build time like
inject_exit_capture.py so all ~300 pages get it.

Usage: python3 scripts/inject_network_nav.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "_site"
MARKER = "Part of our network"

# Updated for 6-property network: each property links the other five.
BLOCK = (
    '<div class="network-nav" style="margin-top:12px;padding-top:10px;'
    'border-top:1px solid rgba(255,255,255,0.12);font-size:0.85em">'
    '<span style="opacity:0.7">Part of our network:</span>\n'
    '                <a href="https://toolcompare.co/comparisons/" '
    'title="Honest SaaS & AI tool comparisons" rel="noopener">ToolCompare.co</a>\n'
    '                <a href="https://chipradar.io/" '
    'title="SBC & AI-hardware price tracker" rel="noopener">ChipRadar.io</a>\n'
    '                <a href="https://automatecompare.com/comparisons/" '
    'title="Automation & workflow tools" rel="noopener">AutomateCompare.com</a>\n'
    '                <a href="https://devtoolrank.com/comparisons/" '
    'title="Developer tool rankings" rel="noopener">DevToolRank.com</a>\n'
    '                <a href="https://shaynesailab.com/" '
    'title="AI engineering products & AgentKit" rel="noopener">Shayne\'s AI Lab</a>\n'
    '            </div>'
)


def inject(path: Path) -> bool:
    try:
        s = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return False
    if MARKER in s:
        return False
    foot = list(re.finditer(r"</footer>", s, re.I))
    if foot:
        i = foot[-1].start()
    else:
        body = list(re.finditer(r"</body>", s, re.I))
        if not body:
            return False
        i = body[-1].start()
    path.write_text(s[:i] + BLOCK + "\n" + s[i:], encoding="utf-8")
    return True


def main() -> int:
    if not ROOT.is_dir():
        print(f"no _site dir at {ROOT}", file=sys.stderr)
        return 1
    changed = total = 0
    for p in ROOT.rglob("*.html"):
        total += 1
        if inject(p):
            changed += 1
    print(f"network-nav: injected into {changed}/{total} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
