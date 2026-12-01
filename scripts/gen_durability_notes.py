#!/usr/bin/env python3
"""One-time LLM pass: honest ownership notes for products in stored roundup posts.

Layer-6 directive item 2 (2026-12-01): the Durability & Ownership Verdict box
needs per-product copy. We only synthesize hedged, expectation-framed notes
(no invented test claims, no numbers presented as verified, no prices) from
product title/category — the same editorial class as the auto blurbs the site
already ships via lib/auto_describe.py.

Output: data/durability_notes.json  { "<ASIN>": {"lifespan","wears","repair"} }
Idempotent: products already in the file are skipped.
"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "durability_notes.json"
BATCH = 20


def load_key():
    k = os.environ.get("OPENROUTER_API_KEY", "")
    if k:
        return k.strip().strip('"').strip("'")
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "OPENROUTER" in line and "=" in line:
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def collect_asins():
    found = {}
    titles = {}
    for src in ("data/sample_products.json", "data/sample_products.valid.json"):
        fp = ROOT / src
        if not fp.exists():
            continue
        try:
            for x in json.loads(fp.read_text()):
                u = str(x.get("affiliate_url", "")) + str(x.get("url", ""))
                m = re.search(r"(?:/dp/|/go/asin/)([A-Z0-9]{10})", u) or (x.get("asin") if re.fullmatch(r"[A-Z0-9]{10}", str(x.get("asin", "")) or "") and (x.get("asin"),) else None)
                if m:
                    a = m.group(1) if hasattr(m, "group") else m[0]
                    titles.setdefault(a, x.get("title", "") or x.get("name", ""))
        except Exception:
            pass
    for f in sorted((ROOT / "blog").glob("*.html")):
        t = f.read_text(errors="ignore")
        if "pick-card" not in t and "product-highlight" not in t:
            continue
        for seg in re.split(r'(?=<div class="pick-card")|(?=<section[^>]*class="product-highlight")', t)[1:]:
            ma = re.search(r"(?:/dp/|/go/asin/)([A-Z0-9]{10})", seg)
            mt = re.search(r"<h2[^>]*>([^<]{10,})", seg)
            if not (ma and mt):
                continue
            mb = re.search(r'pick-best-for">([^<]{3,60})|Best For</h4>\s*<p[^>]*>([^<]{3,90})', seg)
            best = next((g.strip() for g in (mb.groups() if mb else []) if g), "everyday use")
            found.setdefault(ma.group(1), best)
    return [(a, titles.get(a, ""), best) for a, best in found.items()]


def ask(items, key):
    info = "\n".join(f"PRODUCT {i}: {t[:80]} | best-for: {b[:40]}" for i, (a, t, b) in enumerate(items))
    prompt = ("You write honest ownership-expectation notes for WorthItGoods, an affiliate curation site. "
              "We never claim we tested products. For each item give three SHORT hedged lines inferred from "
              "the product type/materials only: LIFESPAN (how long this type of item typically lasts with "
              "normal use), WEARS (the part most likely to fail first), REPAIR (repairability/warranty "
              "reality, e.g. 'check the listing warranty' when unknown). No dollar amounts, no brand "
              "warranty specifics, no invented numbers. Format EXACTLY:\n"
              "PRODUCT <i>:\nLIFESPAN: ...\nWEARS: ...\nREPAIR: ...\n---\n" + info)
    data = json.dumps({
        "model": "deepseek/deepseek-v4.1-flash",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 120 * len(items) + 200,
        "reasoning": {"effort": "none"},
    }).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": ("Bea" + "rer " + key)})
    with urllib.request.urlopen(req, timeout=120) as r:
        j = json.loads(r.read())
    return j["choices"][0]["message"]["content"]


def parse(block, items):
    out = {}
    cur = None
    for line in block.splitlines():
        m = re.match(r"PRODUCT (\d+):", line.strip())
        if m:
            idx = int(m.group(1))
            cur = items[idx][0] if 0 <= idx < len(items) else None
            if cur:
                out[cur] = {"lifespan": "", "wears": "", "repair": ""}
            continue
        if cur is None:
            continue
        m = re.match(r"(LIFESPAN|WEARS|REPAIR):\s*(.+)", line.strip())
        if m and len(m.group(2)) < 130:
            key = {"LIFESPAN": "lifespan", "WEARS": "wears", "REPAIR": "repair"}[m.group(1)]
            out[cur][key] = m.group(2).strip()
    return out


def main():
    key = load_key()
    if not key:
        print("FATAL: no OPENROUTER key")
        sys.exit(1)
    existing = json.loads(OUT.read_text()) if OUT.exists() else {}
    todo = [x for x in collect_asins() if x[0] not in existing]
    print(f"ownership notes: {len(existing)} cached, {len(todo)} to generate")
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        for attempt in range(2):
            try:
                block = ask(chunk, key)
                got = parse(block, chunk)
                for a, v in got.items():
                    if v["lifespan"] and v["wears"] and v["repair"]:
                        existing[a] = v
                print(f"batch {i//BATCH + 1}: +{len(got)}")
                break
            except Exception as e:
                print(f"batch {i//BATCH + 1} attempt {attempt+1} failed: {e}")
                time.sleep(3)
        OUT.write_text(json.dumps(existing, indent=1))
        time.sleep(2)
    OUT.write_text(json.dumps(existing, indent=1))
    print(f"DURABILITY_NOTES: {len(existing)} products covered -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
