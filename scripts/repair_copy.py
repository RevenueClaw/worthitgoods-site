#!/usr/bin/env python3
"""Stored-copy repair for the 2026-12-01 blog pipeline directive.

Fixes the artifact classes that shipped to the live site, in SOURCE files
(blog.html, blog/*.html, comparisons/*.html), then renames the internal
"Batch NN" posts to buyer-intent titles and retires duplicate roundup posts:

  1. Price-phrase collisions  ("Which the current price on Amazon Sprayer",
     "sub-the current price on Amazon", "for 4.99", "(98.49)")  -> clean copy
  2. Static star icons (★★★★★ / pick-stars)  -> removed (Amazon ToS)
  3. Mid-word truncated <h2>/<h3> product titles -> word-boundary, <=65 chars
  4. "Batch NN" jargon in titles -> descriptive buyer-intent titles (+301)
  5. Duplicate roundup posts (older Outdoor/gift editions) -> retired (+301)

Per-file guards: href / /dp/ / tag= / disclosure counts must be byte-stable
across passes 1-3 (renames/retires adjust link counts intentionally).
"""
import html as htmllib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from gate_blog_dates import today_est  # noqa: E402

PH = r"the current price on Amazon"

# ── pass 1: price-phrase + orphan-decimal repair (ordered) ───────────────────
# 2026-12-01 Pinterest RSS prep: legacy "the current Amazon price" insertions
# (from earlier scrub passes) collapsed into grammatical copy before $ handling.
LEGACY_PRICEPHRASE = [
    (re.compile(r"\((?:&lt;|<)strong(?:&gt;|>)\s*the current Amazon price\s*(?:&lt;|/)strong(?:&gt;|>)\s*\)", re.I), ""),
    (re.compile(r"\(\s*the current Amazon price\s*\)", re.I), ""),
    (re.compile(r"(?:&lt;|<)strong(?:&gt;|>)\s*the current Amazon price\s*(?:&lt;|/)strong(?:&gt;|>)\s+(?:versus|vs\.?)\s+(?:&lt;|<)strong(?:&gt;|>)\s*the current Amazon price\s*(?:&lt;|/)strong(?:&gt;|>)", re.I), "comparable price points"),
    (re.compile(r"\bsub-\s*the current Amazon price\b", re.I), "budget"),
    (re.compile(r"\bBest the current Amazon price\b", re.I), "Best Value"),
    (re.compile(r"\bUnder the current Amazon price\b"), "for Less"),
    (re.compile(r"\bunder the current Amazon price\b"), "for less"),
    (re.compile(r"~?\s*the current Amazon price set price", re.I), " a fair set price"),
    (re.compile(r"\bthe current Amazon price\b", re.I), "the going rate"),
]
PASS1 = LEGACY_PRICEPHRASE + [
    # 2026-12-03: repair merged-word artifacts from the $->phrase scrub ("high-valueicrofiber" etc.)
    (re.compile(r"\b(high-value|budget-friendly|affordable|listed)(?=[a-z])"), r"\1 "),
    (re.compile(r"\s*(?:as we (?:wrote|checked) this(?: is)?|as of [A-Za-z]+ \d{1,2},? \d{4}|prices? (?:shown |listed )?as of [A-Za-z]+ \d{1,2},? \d{4})", re.I), ""),
    (re.compile(r"\bsub-?\s*" + PH, re.I), "sub-budget"),
    (re.compile(r"\b([A-Za-z]{1,12})-" + PH, re.I), r"\1-budget"),
    (re.compile(r"\b(Which|What|How|One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Both|Several|Many)"
                r"\s+" + PH + r"\s+", re.I), r"\1 "),
    (re.compile(r"\b(costs|priced|around|about|roughly|approximately)\s+" + PH, re.I), r"\1 the going rate"),
    (re.compile(r"\b(for|under|just|only|at)\s+" + PH, re.I), r"\1 a budget price"),
    (re.compile(r"\bthe current price on Amazon\b", re.I), "the going rate"),
    (re.compile(r"\((?:was |now |only |just )?\$[\d,.]+(?:\s*[^)\s<]{0,12})?\)", re.I), ""),
    (re.compile(r"(?<![Uu]nder\s)\$\s?\d[\d,]*(?:\.\d{1,2})?(?:\s*\/\s*(?:mo|month|yr|year))?"), "the going rate"),
    (re.compile(r"\((?:was |now |only |just )?\$?\d{1,4}(?:,\d{3})*\.\d{2}\)", re.I), ""),
    (re.compile(r"\b(for|at|under|to|was|now|just|only|around|about|or|and|costs|charges|charging)"
                r"\s+\$?\d{1,4}(?:,\d{3})*\.\d{2}\b(?!\s*(?:%|stars?|out of|/|x\b|W\b))", re.I),
     r"\1 less"),
    (re.compile(r">\s*(?:✅\s*)?the going rate\s*([✓★🏆]?)\s*<"), r">Check current price \1<"),
    (re.compile(r"(the current Amazon price|the going rate) on Amazon", re.I), r"\1"),
    (re.compile(r"(the going rate|the current Amazon price) (price|value)\b", re.I), r"\2"),
    (re.compile(r"\bat\s+the current Amazon price\b", re.I), "at its current Amazon price"),
    # article collapses (some introduced by the earlier $→phrase pass itself)
    (re.compile(r"\ba (?:the)\b", re.I), "the"),
    (re.compile(r"\ban (?:the)\b", re.I), "the"),
    (re.compile(r"\b(the)\s+the\b", re.I), r"\1"),
    (re.compile(r"\b(a)\s+a\b", re.I), r"\1"),
    (re.compile(r"\b(at)\s+at\b", re.I), r"\1"),
    (re.compile(r"\bto\s+to\b", re.I), r"to"),
    (re.compile(r" {2,}"), " "),
    (re.compile(r" \n"), "\n"),
]

# ── pass 2: static stars ─────────────────────────────────────────────────────
PASS2 = [
    (re.compile(r'\s*<span class="pick-card-meta">[\s\S]{0,300}?</span>\s*</span>', re.I), ""),
    (re.compile(r'\s*<span class="pick-rating">[\s\S]{0,160}?</span>', re.I), ""),
    (re.compile(r"\s*★+"), ""),
    (re.compile(r"\*+", re.M), lambda m: m.group(0) if len(m.group(0)) <= 2 else ""),
]

STAR_ONLY = re.compile(r"★|pick-stars")
BANNED_AFTER = re.compile(PH, re.I)


def clip_words(s: str, n: int = 65) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    sp = cut.rfind(" ")
    if sp > 20:
        cut = cut[:sp]
    return cut.rstrip(" ,;:|/-&(") + "…"


def guard_snapshot(t):
    return {
        "hrefs": t.count("href="),
        "dp": len(re.findall(r"amazon\.com/dp/[A-Z0-9]{10}", t)),
        "tag": t.count("tag=worthitgoods-20"),
        "disc": t.count("As an Amazon Associate"),
        "ext": len(re.findall(r'href="https?://(?!www\.amazon\.com|amazon\.com|worthitgoods\.com|www\.worthitgoods\.com|m\.media-amazon\.com)', t)),
    }


def apply_file(path: Path, dry=False):
    orig = path.read_text(errors="ignore")
    t = orig
    for rx, rep in PASS1:
        t = rx.sub(rep, t)
    for rx, rep in PASS2:
        t = rx.sub(rep, t)
    if not t.count("As an Amazon Associate"):
        t = t.replace("Prices and availability are set by Amazon and change often — whatever shows on click is the real one.",
                      "Prices and availability are set by Amazon and change often — check the live listing.")

    def fix_h2(m):
        open_tag, inner, close = m.group(1), m.group(2), m.group(3)
        if "<" in inner or "</a" in inner:
            return m.group(0)
        return open_tag + clip_words(inner, 65) + close

    t = re.sub(r"(<h2[^>]*>)([^<]{40,})(</h2>)", fix_h2, t)
    t = re.sub(r"(<h3[^>]*>\s*<a[^>]*>)([^<]{60,})(</a>)", fix_h2, t)
    t = re.sub(r'alt="([^"]{70,})"', lambda m: 'alt="' + clip_words(htmllib.unescape(m.group(1)), 80) + '"', t)

    before, after = guard_snapshot(orig), guard_snapshot(t)
    changed = t != orig
    if before != after:
        print(f"GUARD-ABORT {path}: {before} -> {after}")
        return False, 0
    if changed and not dry:
        path.write_text(t)
    return changed, 0


RENAME_MAP = {  # old slug -> (new slug, new title) — batch10 folds into the party/trail post
    "2026-04-29-batch10-latest-picks": (
        "2026-04-29-party-trail-everyday-picks", "Party & Trail Essentials: Summer Picks Worth Grabbing"),
    "2026-04-29-batch12-latest-picks": (
        "2026-04-29-party-trail-everyday-picks", "Party & Trail Essentials: Summer Picks Worth Grabbing"),
    "2026-04-30-batch13-latest-picks": (
        "2026-04-30-tools-toys-and-treats", "Tools, Toys & Treats: Quirky Finds Worth a Look"),
    "2026-05-08-batch14-latest-picks": (
        "2026-05-08-summer-gear-and-upgrades", "Summer Gear Refresh: Fast Chargers, Mess-Free Fun & Kitchen Wins"),
}
# retired duplicates: older editions 301 to the newer roundup
REPLACE_MAP = {
    "2026-08-02-outdoor-trail": "2026-10-11-outdoor-trail",
    "2026-07-26-gift-ideas": "2026-10-25-gift-ideas",
}

OLD_TITLES = {
    "2026-04-29-batch10-latest-picks": "Batch 10: Latest Worth-It Picks",
    "2026-04-29-batch12-latest-picks": "Batch 12: Newest Worth-It Picks",
    "2026-04-30-batch13-latest-picks": "Batch 13: Freshest Worth-It Picks",
    "2026-05-08-batch14-latest-picks": "Batch 14: Newest Worth-It Picks",
}


def rename_batch_posts():
    """blog.html cards retitle/relink + drop stale generated files (_redirects added in redirects()).
    generate-blogs.js defs already carry the new slugs/titles — build regenerates the posts."""
    # 1) drop stale batch post files (rebuild regenerates clean ones under new slugs)
    for old, _ in RENAME_MAP.items():
        for base in (ROOT / "blog", ROOT / "_site" / "blog"):
            src = base / f"{old}.html"
            if not src.exists():
                continue
            if base == ROOT / "blog":
                subprocess.run(["git", "rm", "-q", "-f", str(src.name)], cwd=base, check=False)
            else:
                src.unlink()
        print(f"dropped stale {old}.html")

    # 2) blog.html cards: relink + retitle (batch10 card then slug-dedups against batch12 card)
    blog = ROOT / "blog.html"
    b = blog.read_text()
    for old, (new, title) in RENAME_MAP.items():
        b = b.replace(f'href="blog/{old}.html"', f'href="blog/{new}.html"')
        old_title = OLD_TITLES.get(old)
        if old_title:
            b = b.replace(f">{old_title}</a>", f">{title}</a>")
    b = re.sub(r"\bBatch \d+\b", "new arrivals", b)
    blog.write_text(b)
    print("blog.html batch cards relinked/retitled")

    # 3) blog.html cards: retitle + relink, and fix any 'Batch N' prose
    blog = ROOT / "blog.html"
    b = blog.read_text()
    for old, (new, title) in RENAME_MAP.items():
        old_href = f"blog/{old}.html"
        new_href = f"blog/{new}.html"
        b = re.sub(r'href="' + re.escape(old_href) + r'"', f'href="{new_href}"', b)
        b = re.sub(r">\s*" + re.escape(OLD_TITLES[old]) + r"\s*<", f">{title}<", b)
    b = re.sub(r"Batch \d+(:\s*[A-Z][^<]{0,40})?", "new arrivals", b)  # residual prose jargon
    blog.write_text(b)


def retire_duplicates():
    """Delete older duplicate roundup posts + cards; 301 via _redirects."""
    blog = ROOT / "blog.html"
    b = blog.read_text()
    lines = b.split("\n")
    out = []
    i = 0
    dropped = 0
    while i < len(lines):
        ln = lines[i]
        if CARD_RE.search(ln) and any(old in "\n".join(lines[i:i + 12]) for old in REPLACE_MAP):
            depth = 1
            j = i + 1
            while j < len(lines) and depth > 0:
                depth += lines[j].count("<div") - lines[j].count("</div>")
                j += 1
            dropped += 1
            i = j
            continue
        out.append(ln)
        i += 1
    b2 = "\n".join(out)
    for old, new in REPLACE_MAP.items():
        b2 = b2.replace(f"blog/{old}.html", f"blog/{new}.html")
    if b2 != b:
        blog.write_text(b2)
    print(f"retired {dropped} duplicate card(s) from blog.html")
    for old in REPLACE_MAP:
        for p in ((ROOT / "blog" / f"{old}.html"), (ROOT / "blog" / f"custom-{old}.html"),
                  (ROOT / "_site" / "blog" / f"{old}.html")):
            if p.exists():
                subprocess.run(["rm", "-f", str(p)])
                print("deleted", p.relative_to(ROOT))


CARD_RE = re.compile(r'blog-card">|product-card blog-card|"<div class="product-card blog-card')


def redirects():
    rd = ROOT / "_redirects"
    existing = rd.read_text() if rd.exists() else ""
    lines = []
    for old, (new, _) in RENAME_MAP.items():
        lines.append(f"/blog/{old}.html /blog/{new}.html 301")
    for old, new in REPLACE_MAP.items():
        lines.append(f"/blog/{old}.html /blog/{new}.html 301")
        lines.append(f"/blog/{old} /blog/{new} 301")
    add = "\n".join(l for l in lines if l.split()[0] not in existing)
    if add:
        rd.write_text(existing.rstrip("\n") + "\n" + add + "\n")
        print(f"_redirects +{len(add.splitlines())} rules")


def main():
    dry = "--dry" in sys.argv
    today = today_est()
    files = [ROOT / "blog.html"] + sorted((ROOT / "blog").glob("*.html")) \
        + sorted((ROOT / "comparisons").glob("*.html"))
    changed = 0
    for f in files:
        ch, _ = apply_file(f, dry=dry)
        if ch:
            changed += 1
            if not dry:
                print("repaired:", f.relative_to(ROOT))
    print(f"REPAIR: {changed} file(s) cleaned")
    # residual report
    for f in files:
        t = f.read_text(errors="ignore")
        for rx, label in ((BANNED_AFTER, "phrase"), (STAR_ONLY, "stars")):
            n = len(rx.findall(t))
            if n:
                print(f"RESIDUAL {label} x{n}: {f.relative_to(ROOT)}")
    # future cards stay OUT of blog.html: move Dec-29 iniu card to blog_scheduled
    if not dry:
        rename_batch_posts()
        retire_duplicates()
        redirects()
        subprocess.run(["python3", str(ROOT / "scripts" / "gate_blog_dates.py")], check=False)
    if "--dry" in sys.argv:
        print("(dry run — nothing written)")


if __name__ == "__main__":
    main()
