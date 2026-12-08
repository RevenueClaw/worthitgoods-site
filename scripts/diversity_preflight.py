#!/usr/bin/env python3
"""
WorthItGoods — Diversity Pre-flight Gate (model-assisted, 2026-12-08).

Reads a curated batch JSON (post-``save()``) and blocks publishing when it
contains near-duplicates or mundane commodities. The model provides the
authoritative fine-grained product-type clustering; deterministic brand/pet
caps + rating/review/title/validation gates remain as fast safety checks.

Exit codes:
  0 = batch passes diversity + quality gates
  1 = blocked; offending clusters / commodities / gate failures written to a
      JSON report alongside the batch file, plus a human-readable summary.

Usage:
  python3 scripts/diversity_preflight.py <batch.json> [--report <path>]

Environment:
  OPENROUTER_API_KEY / LLM_API_KEY
  WIG_PREFLIGHT_MODEL   default: deepseek/deepseek-chat
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))
from title_guard import overlap as title_overlap
from validate_product_record import validate_record, asin_from_url

DEFAULT_MODEL = os.environ.get("WIG_PREFLIGHT_MODEL", "deepseek/deepseek-chat")
API_URL = "https://openrouter.ai/api/v1/chat/completions"
API_KEY = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("LLM_API_KEY", "")

MIN_RATING_STD = 4.5
MIN_REVIEWS_STD = 100
MIN_RATING_FUN = 4.3
MIN_REVIEWS_FUN = 100

COMMODITY_BLOCKLIST = [re.compile(p, re.I) for p in (
    r"\b(q[- ]?tips?|cotton balls?|cotton rounds?|cotton swabs?)\b",
    r"\b(toilet paper|paper towels?|napkins?|facial tissues?)\b",
    r"\b(trash bags?|garbage bags?|diaper|diapers|baby wipes?|wet wipes?)\b",
    r"\b(dish soap|hand soap|laundry detergent|fabric softener|bleach|all[- ]?purpose cleaner)\b",
    r"\b(toothpaste|toothbrush|floss|mouthwash|dental floss)\b",
    r"\b(shampoo|conditioner|body wash|deodorant|razor blades?)\b",
    r"\b(cleaning wipes?|disinfectant wipes?|sanitizing wipes?)\b",
    r"\b(vacuum bags?|coffee filters?|water filter replacements?)\b",
    r"\b(paper towels?\s+(bulk|pack|rolls?)|toilet paper\s+(bulk|pack|rolls?))\b",
    r"\b(AA|AAA|CR\d{3,4}|18650|9V)\s+batter(y|ies)\b",
    r"\b(light bulbs?|LED bulbs?)\b",
)]

_PET_RE = re.compile(
    r'\b(pet|pets|dog|dogs|cat|cats|puppy|puppies|kitten|kittens|leash|leashes|'
    r'collar|collars|feeder|feeders|kennel|litter|aquarium)\b'
)

def _brand_of(p):
    b = (p.get("brand") or "").strip().lower()
    if b:
        return b
    t = (p.get("title") or "").strip().lower()
    return t.split()[0] if t else ""

def _broad_cat(p):
    t = p.get("title", "").lower()
    if _PET_RE.search(t):
        return 'pets'
    if any(k in t for k in ['kitchen','cook','egg','scissors','herb','gadget','pan','pot','knife','spatula','bowl','measur','spoon','grater','baking','freezer']):
        return 'kitchen'
    if any(k in t for k in ['monitor','keyboard','tablet','charging','cable','usb','desk','mouse','lamp','plug','fan','charger','phone']):
        return 'desk_electronics'
    if any(k in t for k in ['camping','wipe','hammock','cooler','lantern','flashlight','backpack','hiking','tent','paddle','survival']):
        return 'outdoor'
    if any(k in t for k in ['car','automotive','truck','vehicle','dashboard','seat cover']):
        return 'automotive'
    if any(k in t for k in ['tool','screwdriver','drill','hammer','wrench','level','saw','sander','multitool']):
        return 'tools'
    if any(k in t for k in ['yoga','exercise','fitness','gym','workout','posture']):
        return 'fitness'
    if any(k in t for k in ['toy','game','puzzle','craft','art','stem','educational']):
        return 'toys_games'
    return 'other'

def _is_commodity_staple(p):
    title = str(p.get("title", ""))
    return any(rx.search(title) for rx in COMMODITY_BLOCKLIST)

def _quality_score(p):
    r = p.get("_rating") or p.get("rating")
    rc = p.get("_reviews_count") or p.get("reviews_count")
    if r is not None and rc is not None:
        try:
            return float(r) * int(rc)
        except Exception:
            pass
    return (
        (p.get("_gift_score", 0) * 1000)
        + (p.get("_utility_score", 0) * 500)
        + (p.get("_fun_score", 0) * 250)
        - (p.get("price", 0) or 0)
    )

def _shorten(p):
    return {"title": str(p.get("title", ""))[:100], "asin": asin_from_url(str(p.get("affiliate_url", "")))}

def _call_model(products, model=DEFAULT_MODEL):
    if not API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY / LLM_API_KEY not set")
    items = []
    for i, p in enumerate(products):
        items.append(f"ITEM {i}: ${p.get('price','?')} — {p.get('title','')}\n  {str(p.get('description',''))[:180]}")
    user_text = (
        "You are a product taxonomy assistant for WorthItGoods.com, a curated "
        "shop of fun/interesting/useful/engaging products.\n\n"
        "For each item below, assign ONE fine-grained product_type such as:\n"
        "trivia book, maker kit, Arduino kit, Raspberry Pi kit, puzzle book, "
        "turntable accessory, whiskey smoker, coffee percolator, notebook journal, "
        "mechanical calculator, spice grater, binoculars, gear case, bookbinding kit, "
        "Polaroid decor, dad handbook, record weight.\n\n"
        "Then decide is_commodity: true ONLY for mundane everyday consumables/staples "
        "(q-tips, cotton balls, toilet paper, paper towels, napkins, basic cleaning "
        "supplies, bulk staples, batteries-as-product, light bulbs-as-product).\n\n"
        "Return ONLY a JSON array (no markdown):\n"
        '[{"index":0,"product_type":"trivia book","is_commodity":false,"reason":"fun facts gift book"}]\n\n'
        "---\n" + "\n".join(items)
    )
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": user_text}],
        "temperature": 0,
        "max_tokens": max(800, 120 * len(products)),
    }
    data = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"}
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(API_URL, data=data, headers=headers, method="POST")
            resp = urllib.request.urlopen(req, timeout=120)
            raw = json.loads(resp.read())
            choice = raw.get("choices", [{}])[0].get("message", {}).get("content", "")
            if not choice.strip():
                raise RuntimeError(f"model returned empty content")
            m = re.search(r"\[.*\]", choice, re.S)
            if not m:
                raise RuntimeError("no JSON array in model response")
            rows = json.loads(m.group(0))
            out = {}
            for row in rows:
                idx = row.get("index")
                if not isinstance(idx, int):
                    continue
                pt = str(row.get("product_type", "")).strip().lower()
                out[idx] = {
                    "product_type": pt or "unknown",
                    "is_commodity": bool(row.get("is_commodity", False)),
                    "reason": str(row.get("reason", ""))[:80],
                }
            if len(out) < len(products) * 0.7:
                raise RuntimeError(f"parsed only {len(out)}/{len(products)} classifications")
            return out
        except Exception as e:
            last_err = e
            wait = 2 * (2 ** attempt)
            print(f"  [model] attempt {attempt+1}/3 failed: {e}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise last_err or RuntimeError("model call exhausted retries")

def _cluster_by_model(products, model_result):
    clusters = {}
    commodities = []
    for i, p in enumerate(products):
        meta = model_result.get(i, {"product_type": "unknown", "is_commodity": False})
        pt = meta["product_type"]
        clusters.setdefault(pt, []).append({"index": i, "product": p, "meta": meta})
        if meta["is_commodity"]:
            commodities.append({"index": i, "product": p, "reason": f"model commodity: {meta.get('reason', '')}"})
    return clusters, commodities

def _drop_record(p, reason):
    return {
        "title": p.get("title", "")[:100],
        "asin": asin_from_url(str(p.get("affiliate_url", ""))),
        "reason": reason,
    }

def run_preflight(batch_path, report_path=None):
    batch_file = Path(batch_path)
    if not batch_file.exists():
        print(f"FATAL: batch file not found: {batch_file}", file=sys.stderr)
        return 1, None

    products = json.loads(batch_file.read_text(encoding="utf-8"))
    if not isinstance(products, list):
        print("FATAL: batch is not a JSON array", file=sys.stderr)
        return 1, None

    if report_path is None:
        report_path = batch_file.with_suffix(batch_file.suffix + ".diversity_report.json")
    report_path = Path(report_path)

    timestamp = f"{date.today():%Y-%m-%dT%H:%M:%S}"
    report = {
        "batch": str(batch_file),
        "created_at": timestamp,
        "total": len(products),
        "model": DEFAULT_MODEL,
        "model_available": False,
        "violations": [],
        "suggested_drops": [],
        "kept_count": None,
        "blocked": False,
    }

    drop_idx = set()

    # 1) Deterministic commodity blocklist
    for i, p in enumerate(products):
        if _is_commodity_staple(p):
            drop_idx.add(i)
            report["suggested_drops"].append(_drop_record(p, "blocklist commodity/staple"))

    # 2) Model-assisted classification
    model_result = {}
    clusters = {}
    model_commodities = []
    if API_KEY and products:
        try:
            model_result = _call_model(products)
            report["model_available"] = True
        except Exception as e:
            report["model_error"] = str(e)
            print(f"⚠️  DIVERSITY PREFLIGHT: model unavailable after retries: {e}", file=sys.stderr)
    else:
        report["model_error"] = "no API key; model cannot run"
        print("⚠️  DIVERSITY PREFLIGHT: OPENROUTER_API_KEY / LLM_API_KEY not set. "
              "Model clustering skipped; deterministic gates only.", file=sys.stderr)

    if report["model_available"]:
        clusters, model_commodities = _cluster_by_model(products, model_result)

    # Model-authoritative near-duplicate clusters
    for pt, items in clusters.items():
        if len(items) > 1:
            scored = sorted(items, key=lambda x: _quality_score(x["product"]), reverse=True)
            keep = scored[0]
            for x in scored[1:]:
                drop_idx.add(x["index"])
                report["suggested_drops"].append(_drop_record(
                    x["product"],
                    f"near-duplicate cluster '{pt}' ({len(items)} items); keep best by rating×reviews"
                ))
            report["violations"].append({
                "kind": "near_duplicate_cluster",
                "product_type": pt,
                "count": len(items),
                "members": [_shorten(x["product"]) for x in items],
                "suggested_keep": [_shorten(keep["product"])],
            })

    # Model-flagged commodities
    blocklist_idx = {i for i, p in enumerate(products) if _is_commodity_staple(p)}
    for c in model_commodities:
        if c["index"] not in blocklist_idx and c["index"] not in drop_idx:
            drop_idx.add(c["index"])
            report["suggested_drops"].append(_drop_record(c["product"], c["reason"]))

    # 3) Deterministic brand + pet caps
    seen_brands = {}
    seen_pets = 0
    for i, p in enumerate(products):
        brand = _brand_of(p)
        if brand:
            if brand in seen_brands:
                other_i, other_p = seen_brands[brand]
                if _quality_score(p) >= _quality_score(other_p):
                    drop_idx.add(other_i)
                    report["suggested_drops"].append(_drop_record(other_p, f"brand cap '{brand}'"))
                    seen_brands[brand] = (i, p)
                else:
                    drop_idx.add(i)
                    report["suggested_drops"].append(_drop_record(p, f"brand cap '{brand}'"))
            else:
                seen_brands[brand] = (i, p)
        if _broad_cat(p) == 'pets':
            seen_pets += 1
            if seen_pets > 1:
                drop_idx.add(i)
                report["suggested_drops"].append(_drop_record(p, "pet cap <=1/batch"))

    # 4) Rating/review floor failures
    for i, p in enumerate(products):
        r = p.get("_rating") or p.get("rating")
        rc = p.get("_reviews_count") or p.get("reviews_count")
        if r is None or rc is None:
            continue
        try:
            r_f = float(r)
            rc_i = int(rc)
        except Exception:
            continue
        is_fun = any(t in str(p.get("_found_in", "")).lower() for t in ("fun", "tier", "gift"))
        min_r = MIN_RATING_FUN if is_fun else MIN_RATING_STD
        min_rc = MIN_REVIEWS_FUN if is_fun else MIN_REVIEWS_STD
        if r_f < min_r or rc_i < min_rc:
            drop_idx.add(i)
            report["suggested_drops"].append(_drop_record(p, f"rating/review floor {r_f}☆/{rc_i} reviews (need {min_r}☆/{min_rc})"))
            report["violations"].append({
                "kind": "rating_floor",
                "title": p.get("title", "")[:100],
                "rating": r_f,
                "reviews": rc_i,
                "required": f"{min_r}☆/{min_rc}",
            })

    # 5) In-batch title-guard duplicates
    for i in range(len(products)):
        for j in range(i + 1, len(products)):
            ov = title_overlap(products[i].get("title", ""), products[j].get("title", ""))
            if ov >= 0.80:
                if _quality_score(products[i]) >= _quality_score(products[j]):
                    drop_idx.add(j)
                    report["suggested_drops"].append(_drop_record(products[j], f"title duplicate overlap {ov:.2f} with '{products[i].get('title','')[:50]}'"))
                else:
                    drop_idx.add(i)
                    report["suggested_drops"].append(_drop_record(products[i], f"title duplicate overlap {ov:.2f} with '{products[j].get('title','')[:50]}'"))
                report["violations"].append({
                    "kind": "title_duplicate",
                    "overlap": round(ov, 2),
                    "a": _shorten(products[i]),
                    "b": _shorten(products[j]),
                })

    # 6) Validation gate
    for i, p in enumerate(products):
        ok, reasons = validate_record(p)
        if not ok:
            drop_idx.add(i)
            report["suggested_drops"].append(_drop_record(p, f"validation: {'; '.join(reasons[:3])}"))
            report["violations"].append({"kind": "validation", "title": p.get("title", "")[:100], "reasons": reasons})

    # Finalize
    blocked = bool(report["violations"])
    report["blocked"] = blocked
    report["kept_count"] = len(products) - len(drop_idx)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if not blocked:
        print("✅ Diversity preflight: PASS (0 violations)", file=sys.stderr)
        if not report["model_available"]:
            print("⚠️  Note: model clustering was unavailable; deterministic gates only. "
                  f"Report written to {report_path}", file=sys.stderr)
        return 0, report

    print(f"❌ DIVERSITY PREFLIGHT BLOCKED {len(products)} products -> {report['kept_count']} keepers",
          file=sys.stderr)
    print(f"   Report: {report_path}", file=sys.stderr)

    cluster_violations = [v for v in report["violations"] if v["kind"] == "near_duplicate_cluster"]
    if cluster_violations:
        print("\n🔴 Near-duplicate clusters flagged:", file=sys.stderr)
        for v in cluster_violations:
            print(f"   '{v['product_type']}' ({v['count']} items) -> keep "
                  f"'{v['suggested_keep'][0]['title'][:50]}'", file=sys.stderr)
            keep_title = v['suggested_keep'][0]['title']
            for m in v["members"]:
                if m["title"] != keep_title:
                    print(f"      drop  '{m['title'][:55]}'", file=sys.stderr)

    other = [v for v in report["violations"] if v["kind"] != "near_duplicate_cluster"]
    label_map = {
        "rating_floor": "Rating/review floor fail",
        "title_duplicate": "Title duplicate",
        "validation": "Validation gate failure",
    }
    if other:
        print("\n🔴 Other gate failures:", file=sys.stderr)
        for v in other:
            label = label_map.get(v["kind"], v["kind"])
            if v["kind"] == "rating_floor":
                print(f"   {label}: {v['title'][:55]} → {v['rating']}☆/{v['reviews']} reviews "
                      f"(need {v['required']})", file=sys.stderr)
            elif v["kind"] == "title_duplicate":
                print(f"   {label} (overlap {v['overlap']:.2f}): {v['a']['title'][:55]} <-> {v['b']['title'][:55]}", file=sys.stderr)
            elif v["kind"] == "validation":
                print(f"   {label}: {v['title'][:55]} → {'; '.join(v['reasons'][:2])}", file=sys.stderr)

    if report["suggested_drops"]:
        print("\n📝 Suggested drops summary:", file=sys.stderr)
        for d in report["suggested_drops"]:
            print(f"   - {d['title'][:55]} ({d['reason']})", file=sys.stderr)

    return 1, report

def main():
    parser = argparse.ArgumentParser(description="WorthItGoods diversity pre-flight gate")
    parser.add_argument("batch", help="path to the curated batch JSON")
    parser.add_argument("--report", help="path for the JSON report (default: <batch>.diversity_report.json)")
    args = parser.parse_args()
    rc, _ = run_preflight(args.batch, args.report)
    sys.exit(rc)

if __name__ == "__main__":
    main()
