#!/usr/bin/env python3
"""Feed the Made-in-USA storefront from the curation pipeline (2026-12-18).

Root cause it fixes: _data/made_in_usa.json was a hand-seeded 15-item collection
(Dec 1) and NOTHING in the weekly curation pipeline ever wrote to it, so the
/made-in-usa/ page could never grow even though the curate queries include a
"made_in_usa_gift" lane.

This scout runs inside build.sh (before build_made_in_usa.py) on every deploy:
scans the live catalog for products whose AMAZON-SOURCED fields (title, features)
state US origin, dedupes by ASIN, and appends new entries with
verification_status="listed" (the brand's own published listing claim — kept a
tier below "high" = our manual factory verification). No LLM involvement.

Usage: us_scout.py [--dry]
"""
import datetime
import json
import pathlib
import re
import sys
import textwrap

R = pathlib.Path(__file__).resolve().parent.parent
CATALOG = R / "data" / "sample_products.valid.json"
COLLECTION = R / "_data" / "made_in_usa.json"

CLAIM = re.compile(
    r"\b(made in (the )?(usa|u\.s\.a\.|united states)|american[- ]made|made in america(?!n))\b",
    re.I,
)
STATE_CLAIM = re.compile(
    r"\bmade in (Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming)\b",
    re.I,
)

CAT_KEYS = {
    "tools": ["knife", "tool", "plier", "hammer", "wrench", "tape measure", "multitool", "screwdriver"],
    "apparel": ["shirt", "sock", "boot", "shoe", "jacket", "cap", "beanie", "apron", "belt", "wallet"],
    "kitchen": ["kitchen", "skillet", "pan ", "mug", "jar", "bottle", "cutting board", "colander", "coffee", "cook", "bak", "food", "recipe", "entree"],
}
STATE_TO_ABBR = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA",
    "michigan": "MI", "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT",
    "nebraska": "NE", "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT",
    "virginia": "VA", "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}


def catalog_items():
    raw = json.loads(CATALOG.read_text())
    return raw.get("products", raw) if isinstance(raw, dict) else raw


def collection():
    raw = json.loads(COLLECTION.read_text())
    items = raw.get("products", raw) if isinstance(raw, dict) else raw
    return raw, items


def asin_of(p):
    if p.get("asin"):
        return str(p["asin"])
    m = re.search(r"/dp/([A-Z0-9]{10})", str(p.get("affiliate_url", "")) + " " + str(p.get("url", "")))
    return m.group(1) if m else None


def claim_blob(p):
    feats = p.get("features") or []
    if isinstance(feats, str):
        feats = [feats]
    return str(p.get("title", "")) + "\n" + "\n".join(str(f) for f in feats)


def nice_name(title):
    t = re.split(r"\s*\|\s*", str(title).strip())[0]
    words, out = t.split(), []
    for w in words:
        if sum(len(x) + 1 for x in out) + len(w) > 72:
            break
        out.append(w)
    return " ".join(out) or t[:72]


def guess_cat(p):
    t = (str(p.get("title", "")) + " " + str(p.get("category", ""))).lower()
    for cat, keys in CAT_KEYS.items():
        if any(k in t for k in keys):
            return cat
    return "everyday"


def main():
    dry = "--dry" in sys.argv
    today = datetime.date.today().isoformat()
    items = catalog_items()
    raw, col = collection()
    have = {str(i.get("asin", "")) for i in col} | {str(i.get("id", "")) for i in col}

    added, skipped_img = [], []
    seen_new = set()
    for p in items:
        blob = claim_blob(p)
        m = CLAIM.search(blob) or STATE_CLAIM.search(blob)
        if not m:
            continue
        asin = asin_of(p)
        if not asin or asin in have or asin in seen_new:
            continue
        img = str(p.get("image") or p.get("image_url") or "")
        if not img.startswith("http"):
            skipped_img.append((asin, str(p.get("title"))[:60]))
            continue
        seen_new.add(asin)
        state = ""
        ms = STATE_CLAIM.search(blob)
        if ms:
            state = STATE_TO_ABBR.get(ms.group(1).lower(), "")
        entry = {
            "id": asin.lower(),
            "name": nice_name(p.get("title", "")),
            "brand": str(p.get("brand", "") or ""),
            "asin": asin,
            "image": img,
            "price_class": "",
            "category": guess_cat(p),
            "made_in_usa": True,
            "origin_flag": "US",
            "verification_status": "listed",
            "factory_city": "",
            "factory_state": state,
            "verify_note": f"Brand's Amazon listing states \"{m.group(0)}\" (scouted {today})",
            "search_query": str(p.get("title", ""))[:120],
            "blurb": str(p.get("blurb", "") or ""),
            "description": str(p.get("description", "") or ""),
            "affiliate_url": p.get("affiliate_url", f"https://www.amazon.com/dp/{asin}?tag=worthitgoods-20"),
            "detail_page_url": p.get("affiliate_url", f"https://www.amazon.com/dp/{asin}"),
            "availability": "IN_STOCK",
            "card_attrs": 'data-origin="US"',
        }
        col.append(entry)
        added.append(entry)

    if isinstance(raw, dict):
        raw["count"] = len(col)
        raw["last_scout"] = today
    print(f"us_scout: catalog={len(items)} collection={len(col)} new_listed={len(added)}"
          + (f" (no-image skipped: {len(skipped_img)})" if skipped_img else ""))
    for e in added:
        print("  +", e["asin"], "|", e["name"], "|", e["category"], "|", e["verify_note"][:90])
    for a, t in skipped_img:
        print("  ~ no image:", a, t)
    if dry:
        print("DRY RUN — nothing written")
        return 0
    if added:
        COLLECTION.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
        print("wrote", COLLECTION)
    else:
        print("no new entries; collection unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
