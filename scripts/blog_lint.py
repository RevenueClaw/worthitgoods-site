#!/usr/bin/env python3
"""Post-render lint gate (2026-12-01 directive item 2/3/4).

Fails the build (exit 1) on the artifact classes that shipped to the live site:

  blog scope (_site/blog.html + _site/blog/*.html):
    - literal "the current price on Amazon" anywhere (titles/excerpts/body)
    - orphan naked price decimals: "(98.49)", "for 4.99", "charges 9.99"
    - static star blocks (★★… / pick-stars) in product cards
    - "Batch NN" jargon in visible text
    - future-dated cards/files (publish_date > today EST), incl. sitemap.xml
  comparisons scope: collision-phrase variants + orphan decimals + stars
  site-wide pass: article-collision grammar ("a the", "-the current price",
    "which the current price" …) and foreign affiliate storeIDs.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from blog_dates import parse_date, today_est

PHRASE = "the current price on Amazon"
COLLISION = [
    re.compile(r"\bsub-? ?the current price on Amazon", re.I),
    re.compile(r"([A-Za-z])-the current price", re.I),
    re.compile(r"\b(which|what|how|one|two|three|four|five|six|seven|eight|nine|ten|both|just|only|costs?|charges?|for|at)\s+the current price on Amazon", re.I),
    re.compile(r"\ba the current\b|\bthe the current\b|\bat at a\b", re.I),
]
ORPHAN = re.compile(r"\((?:was |now |only |just )?\$?\d{1,4}(?:,\d{3})*\.\d{2}\)", re.I)
ORPHAN2 = re.compile(r"\b(for|at|under|around|about|costs|charges?|charging)\s+\$?\d{1,4}\.\d{2}\b(?!\s*(?:%|stars?|out of|/|x\b|W\b|oz|lb|kg|sq|cm|mm|mi))", re.I)
STARS = re.compile(r"★{2,}|pick-stars")
DOLLAR = re.compile(r"(?i)(?<!under )(?<!sub-)\$\s?\d")
SEARCH_URL = re.compile(r"amazon\.com/s\?k=", re.I)
BATCH = re.compile(r"\bbatch[- ]?\d+\b", re.I)
FOREIGN = re.compile(r"vhicklegar|affiliateseoagent")
CARD_DATE = re.compile(
    r">((?:[A-Za-z]+day, )?(?:\d{4}-\d{2}-\d{2}|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})\s*[·|—-]\s*[A-Za-z ]+)<", re.I)


def body(t):
    return re.sub(r"<(script|style)\b.*?</\1>", " ", t, flags=re.S)


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("_site")
    today = today_est()
    errors = []

    def add(f, msg):
        errors.append(f"{f}: {msg}")

    strict_files = ([root / "blog.html"] + sorted((root / "blog").glob("*.html"))
                    + [root / s / "index.html" for s in
                       ("under-25", "under-50", "gifts-for-him", "gifts-for-her")])
    for f in strict_files:
        if not f.exists():
            continue
        t = body(f.read_text(errors="ignore"))
        n = len(re.findall(PHRASE, t, re.I))
        if n:
            m = re.search(PHRASE, t, re.I)
            add(f, f"banned price-phrase artifact x{n} -> …{t[max(0, m.start()-45):m.end()+30]}…".replace("\n", " "))
        for rx, label in ((ORPHAN, "orphan (XX.XX)"), (ORPHAN2, "orphan naked decimal"),
                          (DOLLAR, "cached dollar price"),
                          (STARS, "static star block"), (BATCH, "Batch NN jargon")):
            hits = list(rx.finditer(t))
            for m in hits[:3]:
                add(f, f"{label} -> {m.group(0)[:50]!r}")
            if len(hits) > 3:
                add(f, f"{label}: +{len(hits)-3} more")

    for f in sorted((root / "blog").glob("*.html")):
        iso = parse_date(f.name)
        if iso and iso > today:
            add(f, f"future-dated blog file ({iso} > {today})")

    if (root / "blog.html").exists():
        t = body((root / "blog.html").read_text(errors="ignore"))
        for m in CARD_DATE.finditer(t):
            iso = parse_date(m.group(1))
            if iso and iso > today:
                add("_site/blog.html", f"future-dated visible card: {m.group(1).strip()!r}")

    if (root / "sitemap.xml").exists():
        sx = (root / "sitemap.xml").read_text(errors="ignore")
        for m in re.finditer(r"worthitgoods\.com/blog/(\d{4}-\d{2}-\d{2})[^<]*", sx):
            if m.group(1) > today:
                add("sitemap.xml", f"future blog url {m.group(1)}")

    for f in sorted((root / "comparisons").glob("*.html")):
        t = body(f.read_text(errors="ignore"))
        for rx, label in ((ORPHAN, "orphan (XX.XX)"), (ORPHAN2, "orphan naked decimal"),
                          (DOLLAR, "cached dollar price"), (STARS, "static stars")):
            for m in list(rx.finditer(t))[:3]:
                add(f, f"{label} -> {m.group(0)[:40]!r}")
        for rx in COLLISION[:3]:
            m = rx.search(t)
            if m:
                add(f, f"collision price phrase -> {m.group(0)[:50]!r}")
    # made-in-usa: zero search URLs allowed (Layer-7 2026-12-01)
    miu = root / "made-in-usa" / "index.html"
    if miu.exists():
        t = body(miu.read_text(errors="ignore"))
        for m in SEARCH_URL.finditer(t):
            add(miu, f"Amazon search URL on /made-in-usa/ -> {m.group(0)[:60]!r}")

    for f in root.rglob("*.html"):
        t = f.read_text(errors="ignore")
        if FOREIGN.search(t):
            add(f, "foreign affiliate storeID present")
        for rx in COLLISION:
            m = rx.search(t)
            if m:
                add(f, f"broken grammar collision -> {m.group(0)[:50]!r}")

    uniq = list(dict.fromkeys(errors))
    if uniq:
        print(f"BLOG LINT: {len(uniq)} violation(s):")
        for e in uniq[:40]:
            print(" -", e)
        sys.exit(1)
    print("BLOG LINT: OK (0 violations)")


if __name__ == "__main__":
    main()
