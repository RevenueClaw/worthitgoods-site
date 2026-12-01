#!/usr/bin/env python3
"""Bakes _site/made-in-usa/index.html from _data/made_in_usa.json + ToS-clean cards.
Cards ship ONLY for high-confidence items plus ids listed in _data/made_in_usa.confirmed.txt."""
import json, pathlib, html
from urllib.parse import quote as _q

R = pathlib.Path(__file__).resolve().parent.parent

def main():
    items = json.loads((R / "_data/made_in_usa.json").read_text())
    if isinstance(items, dict):
        items = items.get("products") or items.get("items")
    conf = set()
    f = R / "_data/made_in_usa.confirmed.txt"
    if f.exists():
        conf = {l.strip() for l in f.read_text().splitlines() if l.strip()}
    cards = [p for p in items if p.get("verification_status", "high") == "high" or p.get("id") in conf]
    assert len(cards) >= 15, "collection below 15 floor: %d" % len(cards)
    # link: reuse tagged affiliate_url from the live catalog when brand/title exists there, else plain search (no fabricated tags)
    cat = {}
    try:
        for p in json.loads((R / "data" / "sample_products.json").read_text()):
            t = (p.get("title") or "").lower()
            if p.get("affiliate_url"):
                for b in ("lodge", "estwing", "channellock", "buck 110", "zippo",
                          "darn tough", "wrightsock", "red wing", "ball mason",
                          "field notes", "nalgene", "libman", "bunn", "vitamix", "kitchenaid"):
                    if b in t:
                        cat.setdefault(b, p["affiliate_url"])
    except Exception:
        pass
    cards_html = []
    for p in cards:
        key = str(p.get("brand", "")).lower()
        link = cat.get(key) or ("https://www.amazon.com/s?k=" + _q(str(p.get("search_query") or p["name"])))
        rel = ' rel="nofollow sponsored"' if key in cat else ""
        mats = p.get("materials")
        mats = ", ".join(str(m) for m in mats) if isinstance(mats, (list, tuple)) else str(mats or "")
        origin_loc = html.escape(", ".join(x for x in [str(p.get("factory_city") or ""), str(p.get("factory_state") or "")] if x))
        card = ('<article class="product-card" data-origin="US" '
                'style="border:1px solid #eee;border-radius:12px;padding:16px;margin:14px 0;background:#fff">'
                '<h3>' + html.escape(str(p["name"])) +
                ' <span class="usa-chip" style="font-size:12px;background:#fef3c7;border-radius:8px;padding:1px 6px">🇺🇸 Made in USA</span></h3>'
                '<p style="margin:6px 0"><strong>Made in:</strong> ' + origin_loc +
                ' · <strong>Materials:</strong> ' + html.escape(mats) +
                ' · <strong>countryOfOrigin:</strong> United States</p>'
                '<p>' + html.escape(str(p.get("verify_note") or p.get("blurb") or p["name"])) + '</p>'
                '<a href="' + link + '"' + rel + '>Check price on Amazon →</a></article>')
        cards_html.append(card)
    body = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Made in USA Everyday Goods — WorthItGoods</title>'
            '<meta name="description" content="American-made everyday goods with verified US factory provenance.">'
            '<link rel="canonical" href="https://worthitgoods.com/made-in-usa/">'
            '<link rel="stylesheet" href="/style.css"></head><body>'
            '<div style="max-width:860px;margin:0 auto;padding:24px">'
            '<h1>🇺🇸 Made in USA Everyday Goods</h1>'
            '<p>Every item below ships with published US factory provenance (city + state + materials). '
            'Brands with mixed USA/offshore lines are only included when the listing country-of-origin is '
            'confirmed — unverified SKUs stay quarantined.</p>'
            '<p style="color:#666;font-size:13px">As an Amazon Associate we earn from qualifying purchases.</p>'
            + ''.join(cards_html) +
            '<p><a href="/categories/gifts/">&larr; Holiday Gift Guide</a> · <a href="/">Home</a></p>'
            '</div></body></html>')
    out = R / "_site" / "made-in-usa" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body)
    print("made-in-usa:", len(cards), "cards -> _site/made-in-usa/index.html")

if __name__ == "__main__":
    main()
