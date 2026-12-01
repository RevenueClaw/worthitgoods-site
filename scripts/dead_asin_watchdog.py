#!/usr/bin/env python3
"""Layer-6 item 6: weekly dead-ASIN / out-of-stock guard (2026-12-01).

Checks availability of:
  * top clicked /go/asin ASINs (chipradar wig_clicks API — the real traffic set)
  * every ASIN present in data/sample_products.valid.json + made-in-usa items
    (verified via Creators API title search since MIU stores search links, not ASINs)

On any unavailable/missing product: Telegram alert to the owner (never silent),
plus a machine-readable report at data/asin_health.json for the next curation run.

Credentials: amazon_creators.env + chipradar.env (bot token) — read at runtime,
never embedded. Run weekly via crontab.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRED = Path.home() / ".openclaw" / "credentials"
CREATORS_DIR = Path.home() / "workspace" / "chipradar"   # hosts amazon_creators_api_v3.py
sys.path.insert(0, str(CREATORS_DIR))
API_MODULE = "amazon_creators_api_v3"
REPORT = ROOT / "data" / "asin_health.json"
CHIPRADAR_CLICKS = "https://chipradar.io/api/worthitgoods/clicks?format=json&limit=60"


def env_from(path, wanted):
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() in wanted:
                    out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def collect_asins():
    asins = {}
    # catalog + generated pages
    for src in ("data/sample_products.valid.json", "data/sample_products.json"):
        p = ROOT / src
        if not p.exists():
            continue
        try:
            for x in json.loads(p.read_text()):
                u = str(x.get("affiliate_url", "")) + str(x.get("url", ""))
                m = re.search(r"/dp/([A-Z0-9]{10})", u)
                if m:
                    asins.setdefault(m.group(1), x.get("title", "")[:60])
        except Exception:
            pass
    # top traffic click ASINs
    try:
        with urllib.request.urlopen(CHIPRADAR_CLICKS, timeout=20) as r:
            for row in json.loads(r.read()):
                a = row.get("asin")
                if re.fullmatch(r"[A-Z0-9]{10}", a or ""):
                    asins.setdefault(a, f"(traffic {row.get('clicks')} clicks)")
    except Exception as e:
        print(f"WARN: clicks API failed: {e}")
    return asins


def collect_miu_queries():
    p = ROOT / "_data" / "made_in_usa.json"
    if not p.exists():
        return []
    try:
        d = json.loads(p.read_text())
        return [(x.get("search_query") or x.get("name"), x.get("id", ""))
                for x in d.get("products", []) if x.get("search_query") or x.get("name")]
    except Exception:
        return []


def main():
    dry = "--dry" in sys.argv
    limit = 0
    for _a in sys.argv[1:]:
        if _a.startswith("--limit"):
            limit = int(_a.split("=")[-1]) if "=" in _a else int(sys.argv[sys.argv.index(_a) + 1])
    creds = env_from(CRED / "amazon_creators.env",
                     {"AMAZON_CREATORS_KEY_ID", "AMAZON_CREATORS_SECRET", "AMAZON_CREATORS_PARTNER_TAG", "AMAZON_ASSOCIATE_TAG", "PARTNER_TAG"})
    if not creds:
        print("FATAL: no Creators API creds"); sys.exit(1)
    for k, v in creds.items():
        os.environ.setdefault(k, v)
    from amazon_creators_api_v3 import AmazonCreatorsAPI  # noqa
    api = AmazonCreatorsAPI(partner_tag="worthitgoods-20")

    asins = collect_asins()
    if limit:
        asins = dict(list(asins.items())[:limit])
    dead, checked = [], 0

    ids = list(asins)
    for i in range(0, len(ids), 8):
        chunk = ids[i:i + 8]
        try:
            res = api.get_items(chunk)
            items = {k: v for k, v in res.items() if isinstance(v, dict)} if isinstance(res, dict) else {}
        except Exception as e:
            print(f"WARN: get_items chunk failed: {e}")
            items = {}
        for a in chunk:
            checked += 1
            it = items.get(a)
            if not it or it.get("error") or not it.get("detail_page_url"):
                dead.append({"asin": a, "title": asins[a], "why": "not returned by Creators API (delisted/blocked)"})
            else:
                av = str(it.get("availability") or "UNKNOWN").upper()
                if av not in ("NOW", "AVAILABLE", "AVAILABLE_DATE", "IN_STOCK", "GENERAL",
                              "AVAILABLE_IMPORTABLE", "BACKORDER_ORDERABLE", "AVAILABLE_ON_ORDER"):
                    dead.append({"asin": a, "title": asins[a], "why": "availability=" + av})
        time.sleep(1)

    # made-in-usa: verify via search (they link as searches, not ASINs)
    for q, pid in collect_miu_queries():
        try:
            hits = api.search_items(str(q)[:80], "All") or []
            if not hits:
                dead.append({"miu": pid, "query": q, "why": "no search results (verify SKU)"})
        except Exception as e:
            print(f"WARN: MIU search failed for {pid}: {e}")
        time.sleep(1)

    REPORT.write_text(json.dumps({"ts": time.strftime("%F %T"), "checked": checked, "dead": dead}, indent=1))
    print(f"ASIN HEALTH: {checked} asins + {len(collect_miu_queries())} MIU queries checked, {len(dead)} problem(s)")

    if dead and dry:
        print(f"DRY-RUN: {len(dead)} dead/unavailable product(s):")
        for d in dead[:10]:
            print("  -", d)
        return
    if dead:
        tg = env_from(CRED / "chipradar.env", {"CHIPRADAR_TELEGRAM_BOT_TOKEN"})
        tok = tg.get("CHIPRADAR_TELEGRAM_BOT_TOKEN") or os.environ.get("CHIPRADAR_TELEGRAM_BOT_TOKEN", "")
        chat = "8645083973"
        lines = "\n".join(f"- {d.get('title') or d.get('query') or d.get('miu')} :: {d['why']}" for d in dead[:12])
        msg = f"⚠️ WIG dead-ASIN watchdog: {len(dead)} unavailable product(s):\n{lines}\nFull report: data/asin_health.json"
        if tok:
            data = urllib.parse.urlencode({"chat_id": chat, "text": msg[:3900]}).encode()
            try:
                urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=20)
                print("TELEGRAM: alert sent")
            except Exception as e:
                print(f"WARN: telegram failed: {e}")
        else:
            print("WARN: no bot token for alert")
    print("WATCHDOG OK")


if __name__ == "__main__":
    main()
