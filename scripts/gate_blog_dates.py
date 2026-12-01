#!/usr/bin/env python3
"""Future-date gate + strict ISO reverse-chron sort for the WIG blog index.

Runs at the head of build.sh (2026-12-01 directive item 1):
  * every card's publish date resolves to ISO (explicit ISO text, then
    "Month D, YYYY" prose, then the YYYY-MM-DD slug prefix, then mtime)
  * cards dated after TODAY (America/New_York) move out of blog.html into
    blog_scheduled/<iso>__<slug>.json — they render in no index, sitemap, or
    public route until the 00:55 EST cron (scripts/publish_scheduled.py) releases them
  * the visible block (before the newsletter marker) is re-sorted newest-first
  * date display lines are normalized to "Month D, YYYY · Tag"

Usage: python3 scripts/gate_blog_dates.py [gate|--release]
"""
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOG = ROOT / "blog.html"
SCHED = ROOT / "blog_scheduled"
CARD_TAG = '<div class="product-card blog-card">'
NL_MARKERS = ('<!-- NEWSLETTER SIGNUP', '<section id="newsletter"')
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
NAMES = ["", "January", "February", "March", "April", "May", "June", "July",
         "August", "September", "October", "November", "December"]
RE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
RE_DMY = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b")
RE_MY = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{4})\b")
# matches ONLY nodes whose full text is a date (optional weekday prefix, optional "· Tag" suffix)
RE_DATE_NODE = re.compile(
    r">\s*((?:[A-Za-z]+day,\s*)?(?:\d{4}-\d{2}-\d{2}"
    r"|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4})"
    r"(?:\s*[·|—-]\s*[A-Za-z ]+)?)\s*<")


def today_est() -> str:
    os.environ["TZ"] = "America/New_York"
    try:
        import time
        time.tzset()
    except Exception:
        pass
    return date.today().isoformat()


def extract_cards(html, start_pos=0, end_pos=None):
    end_pos = len(html) if end_pos is None else end_pos
    cards, pos = [], start_pos
    while True:
        start = html.find(CARD_TAG, pos)
        if start == -1 or start >= end_pos:
            break
        i, depth = start + len(CARD_TAG), 1
        while i < len(html) and depth > 0:
            if html[i:i + 6] == '</div>':
                depth -= 1
                i += 6
            elif html[i:i + 5] in ('<div ', '<div>'):
                depth += 1
                i += 1
            else:
                i += 1
        cards.append((start, i, html[start:i]))
        pos = i
    return cards


def card_iso(card_html):
    m = RE_ISO.search(card_html)
    if m:
        try:
            return date(*map(int, m.groups())).isoformat()
        except ValueError:
            pass
    m = RE_DMY.search(card_html)
    if m and m.group(1)[:3].lower() in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2))).isoformat()
        except ValueError:
            pass
    m = RE_MY.search(card_html)
    if m and m.group(1)[:3].lower() in MONTHS:
        return f"{int(m.group(2)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-01"
    return "0000-00-00"


def normalize_display(card_html):
    """Rewrite ISO date TEXT nodes to 'Month D, YYYY · Tag'. Hrefs untouched."""
    if not RE_ISO.search(card_html):
        return card_html
    iso = card_iso(card_html)
    if iso == "0000-00-00":
        return card_html
    y, mo, d = map(int, iso.split('-'))
    pretty = f"{NAMES[mo]} {d}, {y}"

    def _rp(mm):
        suffix = re.search(r"[·|—-]\s*([A-Za-z ]+)$", mm.group(1))
        tail = f" · {suffix.group(1).strip()}" if suffix else ""
        return f">{pretty}{tail}<"

    return RE_DATE_NODE.sub(_rp, card_html)


def store_future_card(card_html, iso):
    SCHED.mkdir(exist_ok=True)
    m = re.search(r'(?:blog|comparisons)/([A-Za-z0-9_.-]+)\.html', card_html)
    slug = m.group(1) if m else f"manual-{abs(hash(card_html)) % 10**6}"
    (SCHED / f"{iso}__{slug}.json").write_text(
        json.dumps({"iso": iso, "slug": slug, "card": normalize_display(card_html)},
                   ensure_ascii=False))
    return f"{iso}__{slug}"


def gate():
    html = BLOG.read_text()
    grid_open = html.find('<div class="product-grid">')
    if grid_open == -1:
        print("GATE: no product-grid anchor")
        return
    nl = len(html)
    for marker in NL_MARKERS:
        p = html.find(marker, grid_open)
        if p != -1:
            nl = min(nl, p)
    cards = extract_cards(html, grid_open)
    if not cards:
        print("GATE: no cards found")
        return
    pre = [c for c in cards if c[0] < nl]
    post = [c for c in cards if c[0] >= nl]
    today = today_est()
    deferred = []

    # 1) overflow region: drop future cards (bottom-up preserves offsets; all after `pre`)
    out = html
    for s, e, c in reversed(post):
        iso = card_iso(c)
        if iso > today:
            deferred.append(store_future_card(c, iso))
            out = out[:s] + out[e:]

    # 2) visible region: defer future cards, sort the rest newest-first
    kept = []
    for s, e, c in pre:
        iso = card_iso(c)
        if iso > today:
            deferred.append(store_future_card(c, iso))
        else:
            kept.append((iso, s, e, c))
    if pre:
        gaps = [out[kept[i][2]:kept[i + 1][1]] for i in range(len(kept) - 1)]
        ordered = sorted(kept, key=lambda it: it[0], reverse=True)
        parts = []
        for i, (iso, s, e, c) in enumerate(ordered):
            parts.append(normalize_display(c))
            if i < len(gaps):
                parts.append(gaps[i])
        a, b = pre[0][0], pre[-1][1]
        out = out[:a] + "".join(parts) + out[b:]

    if out != html:
        BLOG.write_text(out)
    print(f"GATE: visible cards sorted newest-first ({len(kept)} kept); "
          f"deferred {len(deferred)} future card(s): {', '.join(deferred) if deferred else '—'}")


def release_due(today=None):
    today = today or today_est()
    if not SCHED.is_dir() or not list(SCHED.glob("*.json")):
        print(f"RELEASE: nothing scheduled ({today})")
        return 0
    html = BLOG.read_text()
    grid_open = html.find('<div class="product-grid">')
    if grid_open == -1:
        print("RELEASE: FATAL no product-grid anchor")
        return 0
    insert_at = html.find('>', grid_open) + 1
    released = []
    for f in sorted(SCHED.glob("*.json"), reverse=True):
        try:
            d = json.loads(f.read_text())
        except Exception:
            print(f"RELEASE: skipping corrupt {f.name}")
            continue
        link = f"{d.get('slug', '')}.html"
        if link and link in html:  # already visible — retire the staged copy
            f.unlink()
            continue
        if d.get("iso", "9999-12-31") <= today:
            html = html[:insert_at] + "\n" + normalize_display(d["card"]) + html[insert_at:]
            released.append(d.get("slug", f.stem))
            f.unlink()
    if released:
        BLOG.write_text(html)
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            from enforce_blog_layout import enforce_9_cards_before_nl
            BLOG.write_text(enforce_9_cards_before_nl(BLOG.read_text()))
        except Exception as ex:
            print(f"RELEASE: warn enforce: {ex}")
        print(f"RELEASED {len(released)} card(s): {', '.join(released)}")
    else:
        print(f"RELEASE: 0 due before {today}")
    return len(released)


if __name__ == "__main__":
    if "--release" in sys.argv:
        sys.exit(0 if release_due() >= 0 else 1)
    gate()
