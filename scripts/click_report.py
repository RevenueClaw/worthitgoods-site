#!/usr/bin/env python3
"""WorthItGoods click report — joins wig_clicks (chipradar /api/wig/click-stats) with
product titles from local data. Read-only, zero spend. Consumers:
  - scripts/american_made_digest.py  -> "Most clicked" HTML block in the weekly email
  - Dec-10 Top-25 Money-Page audit   -> markdown (CLI --out)
Usage: click_report.py [--days 30] [--top 10] [--out data/click_report.md]
"""
import argparse
import json
import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATS_URL = "https://chipradar.io/api/wig/click-stats"
TITLE_SOURCES = ("worthitgoods_products.json", "data/sample_products.valid.json",
                 "_data/made_in_usa.json")

def load_titles():
    t = {}
    for rel in TITLE_SOURCES:
        p = ROOT / rel
        if not p.exists():
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        items = d if isinstance(d, list) else (d.get("products") or d.get("items") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            a, ti = str(it.get("asin") or ""), (it.get("title") or it.get("name") or "")
            if a and ti and a not in t:
                t[a] = ti
    return t

def fetch_stats(days: int = 30):
    req = urllib.request.Request(
        f"{STATS_URL}?days={max(1, min(int(days), 90))}",
        headers={"User-Agent": "Mozilla/5.0 (wig-click-report)"})  # CF bot-fight blocks bare python-urllib (403)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
        return d if isinstance(d, dict) and d.get("asins") else None
    except Exception:
        return None

def build_html(days: int = 30, top: int = 5) -> str:
    """Email-safe block for the weekly digest; empty string when no data (never breaks a send)."""
    s = fetch_stats(days)
    if not s:
        return ""
    titles = load_titles()
    rows = ""
    for a in s["asins"][:top]:
        title = titles.get(a["asin"], a["asin"])
        srcs = ", ".join(f"{k} {v}" for k, v in sorted(a["by_src"].items(), key=lambda kv: -kv[1])[:2])
        rows += (f"<p style='margin:4px 0'><strong>{title}</strong> — {a['clicks']} clicks"
                 f" <span style='color:#777;font-size:12px'>({srcs})</span></p>")
    if not rows:
        return ""
    overall = s.get("overall", {})
    split = " / ".join(f"{k}: {v}" for k, v in sorted(overall.items(), key=lambda kv: -kv[1])[:4])
    return (f"<h4>&#128293; Most clicked in {s.get('window_days', days)} days</h4>{rows}"
            f"<p style='color:#777;font-size:12px'>All outbound clicks: {s.get('total', 0)} ({split})"
            " &middot; tracked via worthitgoods.com/go rail</p>")

def build_markdown(days: int = 30, top: int = 15) -> str:
    s = fetch_stats(days)
    if not s:
        return f"# WIG click report ({days}d)\n\nNo stats available (endpoint unreachable or empty).\n"
    titles = load_titles()
    lines = [f"# WorthItGoods click report — last {s.get('window_days', days)} days", "",
             f"Total outbound clicks: **{s.get('total', 0)}**", "",
             f"Source split: " + ", ".join(f"{k} {v}" for k, v in sorted(s.get('overall', {}).items(), key=lambda kv: -kv[1])), "",
             "| # | ASIN | Product | Clicks | Top source | Src split |", "|---|---|---|---|---|---|"]
    for i, a in enumerate(s["asins"][:top], 1):
        title = titles.get(a["asin"], "_unmatched ASIN_")
        srcs = ", ".join(f"{k}:{v}" for k, v in sorted(a["by_src"].items(), key=lambda kv: -kv[1]))
        lines.append(f"| {i} | {a['asin']} | {title} | {a['clicks']} | {a['top_src']} | {srcs} |")
    unmatched = [a["asin"] for a in s["asins"][:top] if a["asin"] not in titles]
    if unmatched:
        lines += ["", f"Unmatched ASINs (add to product JSON or refresh feed): {', '.join(unmatched)}"]
    lines += ["", "_src tagging live from 2026-12-02; earlier rows read as `direct`._"]
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--html", action="store_true", help="print email-safe HTML block")
    ap.add_argument("--out", help="write markdown report to path")
    args = ap.parse_args()
    if args.html:
        print(build_html(args.days, args.top))
    else:
        md = build_markdown(args.days, args.top)
        if args.out:
            op = ROOT / args.out if not pathlib.Path(args.out).is_absolute() else pathlib.Path(args.out)
            op.parent.mkdir(parents=True, exist_ok=True)
            op.write_text(md)
            print(f"wrote {op}")
        print(md[:800])
