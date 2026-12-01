#!/usr/bin/env python3
"""Budget & recipient hub pages (Layer-6 directive item 3, 2026-12-01).

Generates clean SEO-indexable landing pages from the ToS-clean catalog:
    /under-25/   /under-50/   /gifts-for-him/   /gifts-for-her/

Rules baked in:
  * price data is used ONLY for bucketing — no dollar figure is ever rendered
    on a card (Amazon Associates + site doctrine; page title tiers like
    "Under $25" are budget labels, not product prices)
  * no static star icons (2026-12-01 ToS rule)
  * every CTA goes through the tracked /go/asin rail (PROJECTS.md click rail)
  * unified 5-link nav (Home · Made in USA · Blog · About · Privacy)
  * deterministic sort: gift/fun score, capped 60 cards per hub

Run from build.sh before sitemap generation (output must exist for the
sitemap entries; build.sh also hard-links them in the sitemap block).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from repair_copy import clip_words as _trunc_words  # noqa: E402

CATALOG = ROOT / "data" / "sample_products.json"
NAV = ('<header><nav><a href="/" class="logo">WorthItGoods</a><ul>'
       '<li><a href="/">Home</a></li><li><a href="/made-in-usa/">Made in USA</a></li>'
       '<li><a href="/blog.html">Blog</a></li><li><a href="/about.html">About</a></li>'
       '<li><a href="/privacy.html">Privacy</a></li></ul></nav></header>')

HIM = {"tools & hardware", "electronics & tech", "outdoor & survival", "sports & fitness",
       "automotive", "cars", "tech_gadgets", "desk_gaming", "outdoor"}
HER = {"kitchen", "home & decor", "health & personal care", "home", "pets",
       "clothing & accessories", "kitchen-cooking", "home-lifestyle", "lighting_decor"}

HUBS = {
    "under-25": {
        "title": "Gifts & Gear Under $25",
        "lede": "Honest, hand-checked picks that punch way above their price — all in the "
                "sub-$25 tier. Live prices are whatever Amazon shows on click.",
        "pick": lambda p: _price(p) is not None and _price(p) <= 25,
    },
    "under-50": {
        "title": "Smart Picks Under $50",
        "lede": "Upgrades worth the slot in your cart, all in the sub-$50 tier — vetted for "
                "design, durability and real-world use, not Amazon's front page.",
        "pick": lambda p: _price(p) is not None and _price(p) <= 50,
    },
    "gifts-for-him": {
        "title": "Gifts for Him That He'll Actually Use",
        "lede": "Tools, tech, trail and desk gear with the hype filtered out — picks men "
                "keep reaching for, curated from our full catalog.",
        "pick": lambda p: _recipient(p, HIM),
    },
    "gifts-for-her": {
        "title": "Gifts for Her That Don't Feel Like a Chore",
        "lede": "Kitchen, home, comfort and everyday-luxury picks that get used daily — "
                "curated by our team, not by a gift-card default.",
        "pick": lambda p: _recipient(p, HER),
    },
}


def _price(p):
    try:
        return float(str(p.get("price", "")).replace("$", "").replace(",", ""))
    except (TypeError, ValueError):
        return None


def _recipient(p, cats):
    hay = " ".join([
        str(p.get("category", "")).lower(),
        str(p.get("title", "")).lower(),
        str(p.get("blurb", "")).lower(),
    ])
    for c in cats:
        if c in hay:
            return True
    return bool(re.search(r"\b(for him|men's|mens|his)\b" if cats is HIM else r"\b(for her|women's|womens|hers)\b", hay))


def _asin(p):
    m = re.search(r"/dp/([A-Z0-9]{10})", str(p.get("affiliate_url", "")) or str(p.get("url", "")))
    return m.group(1) if m else None


def card(p):
    asin = _asin(p)
    href = f"/go/asin/{asin}" if asin else str(p.get("affiliate_url", "#"))
    title = _trunc_words(re.sub(r"\$\s?\d[\d,.]*", "a budget price", str(p.get("title") or p.get("name") or "")), 65)
    img = p.get("image") or p.get("image_url") or ""
    blurb = _trunc_words(re.sub(r"\$\s?\d[\d,.]*", "a budget-friendly price", p.get("blurb") or ""), 110)
    safe = title.replace('"', "&quot;")
    return (f'<div class="product-card hub-card">'
            f'<div class="image-wrapper"><img src="{img}" alt="{safe}" loading="lazy"></div>'
            f'<h3>{title}</h3>'
            f'<p class="hub-blurb">{blurb}</p>'
            f'<a href="{href}" class="cta" rel="nofollow sponsored" target="_blank">See if it\u2019s worth it \u2192</a>'
            f'</div>')


def page(slug, meta, products):
    cards_html = "\n".join(card(p) for p in products)
    chips = " ".join(f'<a class="hub-chip" href="/{s}/">{HUBS[s]["title"]}</a>'
                     for s in HUBS if s != slug)
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{meta["title"]} - WorthIt Goods</title>
<link rel="canonical" href="https://www.worthitgoods.com/{slug}/">
<meta name="description" content="{meta["lede"][:155]}">
<meta property="og:title" content="{meta["title"]}">
<meta property="og:description" content="{meta["lede"]}">
<meta property="og:url" content="https://www.worthitgoods.com/{slug}/">
<meta property="og:type" content="website">
<meta name="robots" content="index,follow">
<link rel="stylesheet" href="/style.css">
<style>
.hub-hero {{ max-width:820px;margin:2.5rem auto 1rem;padding:0 1rem; }}
.hub-hero h1 {{ font-size:1.9rem;margin:0 0 .5rem; }}
.hub-hero p {{ color:#4b5563;line-height:1.6;margin:0 0 1rem; }}
.hub-chip {{ display:inline-block;margin:0 .5rem .5rem 0;padding:.5rem 1rem;border:1px solid #e5e7eb;border-radius:999px;color:#16a34a;text-decoration:none;font-weight:600;font-size:.9rem; }}
.hub-chip:hover {{ background:#f0fdf4; }}
.hub-grid {{ max-width:1180px;margin:1.5rem auto 3rem;padding:0 1rem; }}
.hub-card h3 {{ font-size:1rem;margin:.8rem 1rem .2rem;line-height:1.35; }}
.hub-blurb {{ font-size:.88rem;color:#4b5563;margin:0 1rem .8rem;line-height:1.5; }}
.hub-card .cta {{ display:block;text-align:center;margin:0 1rem 1rem;padding:.7rem;background:#ff6b35;color:#fff;border-radius:8px;text-decoration:none;font-weight:700; }}
</style>
</head>
<body>
{NAV}
<div class="hub-hero">
<h1>{meta["title"]}</h1>
<p>{meta["lede"]}</p>
<div>{chips}</div>
</div>
<main class="hub-grid product-grid">
{cards_html}
</main>
<footer style="text-align:center;padding:40px 20px;background:#1f2937;color:#aaa;">
<p>As an Amazon Associate we earn from qualifying purchases. Prices and availability are set by Amazon and change at any time — whatever shows on click is the real one.</p>
</footer>
</body>
</html>
'''


def main():
    products = json.loads(CATALOG.read_text())
    made = 0
    for slug, meta in HUBS.items():
        sel = [p for p in products if meta["pick"](p)]
        sel.sort(key=lambda p: -(float(p.get("_gift_score") or p.get("gift_score") or p.get("_fun_score") or 0)))
        sel = sel[:60]
        out = ROOT / "_site" / slug / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(slug, meta, sel))
        print(f"hub /{slug}/ -> {len(sel)} cards")
        made += 1
    print(f"BUILD_HUBS: {made} hub pages written")


if __name__ == "__main__":
    main()
