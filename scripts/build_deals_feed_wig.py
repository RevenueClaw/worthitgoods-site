#!/usr/bin/env python3
"""U4 — /api/deals.json for worthitgoods.com (wave-4, 2026-12-01).

Real ranked content: latest published comparison articles (each page ranks a
winner between two catalog products). URLs are canonical same-site
/comparisons/ pages only — raw Amazon/affiliate URLs NEVER appear in the feed.
Validator = staged U4_deals_feed/deals_feed.py reference impl (imported).
"""
import json, re, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/home/rock/.openclaw/workspace/staging/next_wave/U4_deals_feed")
import deals_feed as ref

SITE = "worthitgoods.com"
SRC = Path(__file__).resolve().parent.parent / "comparisons"

def main():
    files = sorted([p for p in SRC.glob("*.html") if p.name != "index.html"],
                   key=lambda p: p.stat().st_mtime, reverse=True)
    picks = []
    for f in files:
        if not re.fullmatch(r"[a-z0-9-]+", f.stem):
            continue
        h = f.read_text(errors="ignore")
        m = re.search(r"<title>([^<]+)", h)
        if not m:
            continue
        title = re.sub(r"\s*[|–—-]*\s*WorthIt Goods.*$", "", m.group(1)).strip()
        d = re.search(r'name="description" content="([^"]+)"', h)
        why = (d.group(1) if d else title).replace("&amp;", "&")
        why = re.sub(r"\$[\d.,]+", " ", why)
        why = re.sub(r"\s+", " ", why).strip()[:100]
        picks.append({"rank": len(picks) + 1, "slug": f.stem, "title": title[:80],
                      "why": why, "affiliate": True})
        if len(picks) >= 10:
            break
    gen = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    feed = ref.build(SITE, picks, gen)
    errs = ref.validate(feed)
    out = Path(__file__).resolve().parent.parent / "_site" / "api"
    out.mkdir(exist_ok=True)
    (out / "deals.json").write_text(json.dumps(feed, indent=1), encoding="utf-8")
    print(f"{len(feed['deals'])} deals written, validator errors: {len(errs)}")
    for e in errs:
        print("ERR:", e)
    sys.exit(1 if errs else 0)

if __name__ == "__main__":
    main()
