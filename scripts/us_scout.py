#!/usr/bin/env python3
"""Feed the Made-in-USA storefront from the curation pipeline — with honest verification.

v2 (owner 2026-12-18 13:39: page entries and USA tags must be GENUINELY verified —
not "made elsewhere, boxed in the US"; expected cadence 1-2 products/week, that's fine).

Evidence reality (probed 2026-12-18):
- Creators API exposes NO countryOfOrigin field (invalid resource; items return
  title/brand/features only).
- Amazon dp pages for our candidates carry no "Country of Origin" row.
So verification is tiered on the brand's OWN published words, context-vetoed:
  TIER "listed" (renders on /made-in-usa/, labeled "Brand listing states"):
     explicit MADE-IN-USA claim in the product TITLE, with no qualifier in the
     surrounding sentence (designed/assembled/packaged/printed/finished/
     decorated/sourced/imported/parts/materials/components/global...).
  TIER "pending" (data/made_in_usa_pending.json — NOT public, for owner review):
     claim found only in feature bullets, or claim near a qualifier word, or
     "made in the USA from globally sourced parts" style qualified claims.
  TIER rejected: no clean claim anywhere in title/features.
Amazon-sourced fields ONLY (title, features) are ever consulted — never our own
LLM-written description/blurb.

Existing "listed" collection entries are RE-VALIDATED every run and demoted to
pending if they no longer pass (retro-fix, idempotent).

Usage: us_scout.py [--dry]
"""
import datetime
import json
import pathlib
import re
import sys

R = pathlib.Path(__file__).resolve().parent.parent
CATALOG = R / "data" / "sample_products.valid.json"
COLLECTION = R / "_data/made_in_usa.json"
PENDING = R / "data" / "made_in_usa_pending.json"

CLAIM = re.compile(
    r"\b(made in (the )?(usa|u\.s\.a\.|united states( of america)?)|american[- ]made|made in america(?!n))\b",
    re.I,
)
# Qualifiers that turn "Made in USA" into "boxed/assembled/printed here" or
# partial-origin language — never publish these as page entries.
VETO = re.compile(
    r"(assembl|packag|finish(ed|ing)? in|final(ly)? (made|assembl)|print(ed|ing)|decorat|"
    r"design(ed|s|ing)? in|sourc\w+|import(ed|s)?|part[s]?\b|material[s]?\b|component|"
    r"global(ly)?|worldwide|international|world pen|manufactur\w+ (in|of) (china|overseas))",
    re.I,
)
STRONG_BRANDS = [  # known US manufacturers — title-claim corroboration boost only
    "fisher space pen", "lodge", "estwing", "channellock", "buck ", "zippo",
    "darn tough", "wrightsock", "red wing", "field notes", "nalgene", "bunn",
]

STATE_CLAIM = re.compile(
    r"\bmade in (Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming)\b",
    re.I,
)
STATE_TO_ABBR = {s.lower(): a for s, a in {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
    "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT",
    "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}.items()}
CAT_KEYS = {
    "tools": ["knife", "tool", "plier", "hammer", "wrench", "tape measure", "multitool", "screwdriver", "pen"],
    "apparel": ["shirt", "sock", "boot", "shoe", "jacket", "cap", "beanie", "apron", "belt", "wallet"],
    "kitchen": ["kitchen", "skillet", "pan ", "mug", "glass", "jar", "bottle", "cutting board", "colander",
                "coffee", "cook", "bak", "food", "recipe", "entree", "bucket"],
}


def catalog_items():
    raw = json.loads(CATALOG.read_text())
    return raw.get("products", raw) if isinstance(raw, dict) else raw


def collection():
    raw = json.loads(COLLECTION.read_text())
    return raw, (raw.get("products", raw) if isinstance(raw, dict) else raw)


def pending():
    try:
        return json.loads(PENDING.read_text())
    except Exception:
        return {"products": []}


def asin_of(p):
    if p.get("asin"):
        return str(p["asin"])
    m = re.search(r"/dp/([A-Z0-9]{10})", str(p.get("affiliate_url", "")) + " " + str(p.get("url", "")))
    return m.group(1) if m else None


def feat_list(p):
    f = p.get("features") or []
    return [str(x) for x in f] if isinstance(f, list) else [str(f)]


def classify(p):
    """Return ('listed'|'pending', reason) or (None, why-not)."""
    title = str(p.get("title", ""))
    feats = feat_list(p)
    tm = CLAIM.search(title)
    if tm:
        ctx = title[max(0, tm.start() - 80): tm.end() + 80]
        vm = VETO.search(ctx)
        if vm:
            return "pending", f"qualified title claim (context contains \"{vm.group(0)}\"): ...{ctx.strip()}..."
        brand_boost = any(b in title.lower() for b in STRONG_BRANDS)
        return "listed", f"title states \"{tm.group(0)}\", unqualified" + (" + strong brand" if brand_boost else "")
    for f in feats:
        fm = CLAIM.search(f)
        if fm:
            vm = VETO.search(f[max(0, fm.start() - 80): fm.end() + 80])
            if vm:
                return "pending", f"qualified feature claim (\"{vm.group(0)}\"): {f[:140]}"
            return "pending", f"feature-bullet claim only: {f[:140]}"
    sm = STATE_CLAIM.search(title)
    if sm:
        return "pending", f"state-level claim in title: \"{sm.group(0)}\""
    return None, "no Amazon-sourced USA claim"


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


def entry_from(p, asin, today, note):
    return {
        "id": asin.lower(), "name": nice_name(p.get("title", "")), "brand": str(p.get("brand", "") or ""),
        "asin": asin, "image": str(p.get("image") or p.get("image_url") or ""), "price_class": "",
        "category": guess_cat(p), "made_in_usa": True, "origin_flag": "US",
        "verification_status": "listed", "factory_city": "",
        "factory_state": (STATE_TO_ABBR.get(STATE_CLAIM.search(str(p.get("title", ""))).group(1).lower(), "")
                          if STATE_CLAIM.search(str(p.get("title", ""))) else ""),
        "verify_note": f"Amazon listing (unqualified): {note} (scouted {today})",
        "search_query": str(p.get("title", ""))[:120], "blurb": str(p.get("blurb", "") or ""),
        "description": str(p.get("description", "") or ""),
        "affiliate_url": p.get("affiliate_url", f"https://www.amazon.com/dp/{asin}?tag=worthitgoods-20"),
        "detail_page_url": p.get("affiliate_url", f"https://www.amazon.com/dp/{asin}"),
        "availability": "IN_STOCK", "card_attrs": 'data-origin="US"',
    }


def main():
    dry = "--dry" in sys.argv
    today = datetime.date.today().isoformat()
    items = catalog_items()
    raw, col = collection()
    praw = pending()
    pend_list = praw.get("products", praw) if isinstance(praw, dict) else praw
    pend_by_asin = {str(x.get("asin")): x for x in pend_list}
    col_by_asin = {str(i.get("asin", "")): i for i in col}

    log = []

    # --- retro-validate existing pipeline-added "listed" entries -------------
    demoted = []
    for i in list(col):
        if i.get("verification_status") != "listed":
            continue
        cat_p = next((c for c in items if asin_of(c) == i.get("asin")), None)
        tier, why = classify(cat_p) if cat_p else (None, "not in catalog anymore")
        if cat_p and tier == "listed" and VETO.search(str(cat_p.get("title", ""))):
            tier, why = "pending", "veto word appeared in live title"
        if tier != "listed":
            demoted.append(i.get("asin"))
            col.remove(i)
            col_by_asin.pop(str(i.get("asin", "")), None)
            entry = dict(i)
            entry["verification_status"] = "pending"
            entry["pending_reason"] = f"revalidated {today}: {why}"
            pend_by_asin[str(i.get("asin"))] = entry
            log.append(f"  v DEMOTED {i.get('asin')} -> pending ({why})")

    # --- scan catalog for new candidates ------------------------------------
    tried = set(col_by_asin) | set(pend_by_asin)
    for p in items:
        asin = asin_of(p)
        if not asin or asin in tried:
            continue
        if not CLAIM.search(str(p.get("title", ""))) and not any(CLAIM.search(f) for f in feat_list(p)) \
           and not STATE_CLAIM.search(str(p.get("title", "")) + " " + " ".join(feat_list(p))):
            continue
        tier, why = classify(p)
        if tier is None:
            tried.add(asin)
            continue
        img = str(p.get("image") or p.get("image_url") or "")
        if not img.startswith("http"):
            log.append(f"  ~ skip {asin} (no image) [{why}]")
            continue
        entry = entry_from(p, asin, today, why)
        if tier == "pending":
            entry["verification_status"] = "pending"
            entry["pending_reason"] = why
            pend_by_asin[asin] = entry
            log.append(f"  P queued {asin} | {entry['name'][:45]} | {why[:70]}")
        else:
            col.append(entry)
            col_by_asin[asin] = entry
            log.append(f"  + listed {asin} | {entry['name'][:45]} | {why}")

    if isinstance(raw, dict):
        raw["count"] = len(col)
        raw["last_scout"] = today
    pend_obj = praw if isinstance(praw, dict) else {"products": []}
    pend_obj["products"] = list(pend_by_asin.values())
    pend_obj["last_scout"] = today
    n_listed = sum(1 for l in log if "+ listed" in l)
    n_pend = sum(1 for l in log if "queued" in l)
    print(f"us_scout v2: collection={len(col)} (new +{n_listed}, demoted -{len(demoted)}) "
          f"pending_queue={len(pend_by_asin)} (new {n_pend})")
    for l in log:
        print(l)
    if dry:
        print("DRY RUN — nothing written")
        return 0
    COLLECTION.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    PENDING.parent.mkdir(exist_ok=True)
    PENDING.write_text(json.dumps(pend_obj, indent=2, ensure_ascii=False) + "\n")
    print("wrote", COLLECTION.name, "+ made_in_usa_pending.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
