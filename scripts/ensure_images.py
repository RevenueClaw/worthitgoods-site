#!/usr/bin/env python3
"""Backfill missing product images in a WIG products JSON file.

For every record with an empty/missing "image" but an Amazon /dp/ASIN in
affiliate_url, fetch the real image: PAAPI (chipradar AmazonCreatorsAPI)
first, curl og:image fallback second. Writes back in place.
Exit code is always 0 — this must never break a build; it prints status.
Usage: python3 scripts/ensure_images.py <products.json> [--dry]
"""
import json, re, subprocess, sys, time
from pathlib import Path

PAAPI_PATHS = ("/home/rock/workspace/chipradar", "/home/rock/.openclaw/workspace/chipradar")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"

def large_url(item):
    im = (item or {}).get("images") or {}
    prim = im.get("primary") or {}
    for size in ("large", "medium", "small"):
        u = (prim.get(size) or {}).get("url")
        if u:
            return u
    return None

def norm(u):
    return u if ("_SL" in u or "._" in u.split("/")[-1]) else re.sub(r"\.jpg$", "._SL400_.jpg", u)

def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/sample_products.json")
    dry = "--dry" in sys.argv
    d = json.loads(path.read_text())
    items = d if isinstance(d, list) else d.get("products", [])
    todo = []
    for it in items:
        if not (it.get("image") or it.get("image_url")):
            m = re.search(r'/dp/([A-Z0-9]{10})', it.get("affiliate_url", "")) or re.search(r'/dp/([A-Z0-9]{10})', it.get("link", ""))
            if m:
                todo.append((m.group(1), it))
    if not todo:
        print(f"ensure_images: 0 products missing images in {path.name}")
        return

    got = {}
    api = None
    for p in PAAPI_PATHS:
        if Path(p).is_dir():
            sys.path.insert(0, p)
    try:
        from amazon_creators_api_v3 import AmazonCreatorsAPI
        api = AmazonCreatorsAPI()
    except Exception as e:
        print(f"ensure_images: PAAPI unavailable ({type(e).__name__}), curl-only fallback")

    for i in range(0, len(todo), 10):
        batch = todo[i:i+10]
        if api:
            try:
                r = api.get_items([a for a, _ in batch]) or {}
                for a, _ in batch:
                    u = large_url(r.get(a))
                    if u:
                        got[a] = norm(u)
            except Exception as e:
                print(f"ensure_images: PAAPI batch error: {str(e)[:80]}")
            time.sleep(1.5)
    for a, _ in todo:
        if a in got:
            continue
        try:
            subprocess.run(["curl", "-sL", "-A", UA, "--compressed", "-H", "Accept-Language: en-US",
                            "-m", "15", "-o", "/tmp/_ei_dp.html", f"https://www.amazon.com/dp/{a}"], timeout=20)
            h = Path("/tmp/_ei_dp.html").read_text(errors="ignore")
            m = (re.search(r'id="landingImage"[^>]+src="(https://m\.media-amazon\.com/images/I/[^"]+)"', h)
                 or re.search(r'"hiRes":"(https://m\.media-amazon\.com/images/I/[^"]+)"', h)
                 or re.search(r'property="og:image"\s+content="(https://m\.media-amazon\.com/images/I/[^"]+)"', h))
            if m:
                got[a] = norm(m.group(1))
        except Exception:
            pass
        time.sleep(2)

    filled = 0
    for a, it in todo:
        if a in got:
            it["image"] = got[a]
            filled += 1
    miss = [a for a, _ in todo if a not in got]
    if not dry and filled:
        path.write_text(json.dumps(d, indent=2, ensure_ascii=False))
    print(f"ensure_images: {len(todo)} missing, {filled} backfilled"
          + (f", STILL MISSING: {miss} (product will keep placeholder — fix affiliate_url or remove record)" if miss else ""))

if __name__ == "__main__":
    main()
