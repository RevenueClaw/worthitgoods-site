#!/usr/bin/env python3
"""Layer-6 build-time roundup enrichment (2026-12-01 directive, items 1/2/4/5/7c).

Runs over built pages (_site/blog/*.html) right before the lint gates:

  1. AT-A-GLANCE MATRIX — any roundup post with >=4 pick-cards gets a
     3-column summary table (Pick / Best For / Action) prepended under the
     intro: Pick links to the item anchor (#pick-N), Action links through
     the tracked /go/asin rail. Zero dollar figures, zero star icons.
  2. DURABILITY & OWNERSHIP VERDICT — left-accented box per card (Expected
     Lifespan / What Wears Out First / Repairability & Warranty) rendered
     from data/durability_notes.json (honest, hedged expectations only).
  4. USA CALLOUT — at most one "🇺🇸 Built in the USA Alternative" card per
     matching post (tools/kitchen/outdoor/everyday-carry), linking
     /made-in-usa/ + the weekly roundup subscribe page.
  5. SMART PAIRING — one subtle accessory cross-link under matching product
     CTAs, resolved dynamically against the catalog.
  7c. Injects the Layer-6 CSS block once per file (720px reading measure,
     matrix + verdict + callout styling, uniform pick-card image frame).

Idempotent via marker strings; runs every build (cheap). Guards href counts.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site").resolve()
NOTES = ROOT / "data" / "durability_notes.json"

MATRIX_MARK = "at-a-glance pick-matrix"
VERDICT_MARK = "verdict-box"
CALLOUT_MARK = "usa-callout"
PAIR_MARK = "smart-pair"
CSS_MARK = "layer6-css"

US_RE = re.compile(r"(kitchen|tool|outdoor|survival|trail|camp|edc|everyday|pocket|carry)", re.I)

LAYER6_CSS = ('<style id="' + CSS_MARK + '">\n'
              'main.blog-post{max-width:720px}\n'
              '.at-a-glance.pick-matrix,.pick-matrix{max-width:720px;margin:0 auto 2.2rem;overflow-x:auto}\n'
              '.pick-matrix h2{font-size:1.25rem;margin:0 0 .6rem}\n'
              '.pick-matrix table{width:100%;border-collapse:collapse;font-size:.92rem;background:#fff;'
              'border:1px solid #e5e7eb;border-radius:10px;overflow:hidden}\n'
              '.pick-matrix th{background:#f8f9fa;text-align:left;padding:.55rem .8rem;color:#374151}\n'
              '.pick-matrix td{padding:.55rem .8rem;border-top:1px solid #f0f0f0}\n'
              '.pick-matrix a{color:#16a34a;text-decoration:none;font-weight:600}\n'
              '.matrix-cta{color:#ff6b35!important}\n'
              f'.{VERDICT_MARK}{{max-width:720px;margin:.7rem 0;background:#f8fafc;border-left:4px solid #ff6b35;'
              'border-radius:0 10px 10px 0;padding:.7rem 1rem}}\n'
              f'.{VERDICT_MARK} h4{{margin:0 0 .35rem;font-size:.95rem;color:#1a1a1a}}\n'
              f'.{VERDICT_MARK} p{{margin:.15rem 0;font-size:.86rem;line-height:1.5;color:#374151}}\n'
              f'.{CALLOUT_MARK}{{max-width:720px;margin:2rem auto;border:1px solid #d1fae5;background:#f0fdf4;'
              'border-radius:12px;padding:.9rem 1.2rem}}\n'
              f'.{CALLOUT_MARK} h4{{margin:0 0 .3rem;font-size:1rem;color:#166534}}\n'
              f'.{CALLOUT_MARK} p{{margin:0;font-size:.9rem;line-height:1.55;color:#374151}}\n'
              f'.{CALLOUT_MARK} a{{color:#166534;font-weight:700}}\n'
              f'.{PAIR_MARK}{{margin:.5rem 0 0;font-size:.82rem}} .{PAIR_MARK} a{{color:#16a34a;text-decoration:none;font-weight:600}}\n'
              '.pick-card-img{height:260px;object-fit:contain;background:#fff}\n'
              '@media(max-width:600px){.pick-matrix{font-size:.85rem}}\n'
              '</style>\n')
CATS = ["skillet", "hammer", "knife", "grater", "zester", "peeler", "can opener", "tongs",
        "spatula", "measuring", "whisk", "flashlight", "spotlight", "lantern", "headlamp",
        "light", "charger", "power bank", "multitool", "screwdriver", "wrench", "pliers",
        "tape measure", "level", "drill", "wallet", "backpack", "bag", "watch", "belt",
        "bottle", "mug", "thermos", "speaker", "headphone", "earbud", "cable", "case",
        "stand", "holder", "organizer", "rack", "hook", "brush", "scrubber", "sheath",
        "screen", "coaster", "tripod", "remote", "mouse", "keyboard", "camera", "lens",
        "kit", "set", "tool"]


def load_notes():
    if NOTES.exists():
        try:
            return json.loads(NOTES.read_text())
        except Exception:
            pass
    return {}


def load_pairs():
    """keyword -> (partner keyword) resolved against the catalog by title match."""
    try:
        prods = json.loads((ROOT / "data" / "sample_products.valid.json").read_text())
    except Exception:
        prods = json.loads((ROOT / "data" / "sample_products.json").read_text())
    idx = {}
    for p in prods:
        u = str(p.get("affiliate_url", "")) + " " + str(p.get("url", ""))
        m = re.search(r"/dp/([A-Z0-9]{10})", u)
        if m:
            idx[m.group(1)] = (p.get("title", "") or p.get("name", ""), m.group(1))
    hay = " \n ".join(t.lower() for t, _ in idx.values())
    pairs = []
    for a_kw, b_kw in (("skillet", "chainmail scrubber"), ("skillet", "scrubber"),
                       ("multitool", "sheath"), ("projector", "screen"),
                       ("stemless", "coaster"), ("wine glass", "coaster"),
                       ("lantern", "power bank"), ("flashlight", "batteries"),
                       ("charger", "cable"), ("headlamp", "battery pack"),
                       ("grater", "cutting board"), ("tongs", "spatula"),
                       ("tape measure", "pencil"), ("knife", "cutting board"),
                       ("hammer", "nail set"), ("backpack", "dry bag")):
        a = next((v for v in idx.values() if a_kw in v[0].lower()), None)
        b = next((v for v in idx.values() if b_kw in v[0].lower() and v[1] != (a[1] if a else "")), None)
        if a and b and b_kw.split()[0] in hay:
            pairs.append((a[1], b[0], b[1]))
    return {a: (t, b) for a, t, b in pairs}


def clip(s, n=48):
    s = re.sub(r"\s+", " ", str(s)).strip()
    if len(s) <= n:
        return s
    return s[:s.rfind(" ", 0, n)] if " " in s[:n] else s[:n]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def enrich(file: Path, notes, pairs):
    t = file.read_text(errors="ignore")
    if "pick-card" not in t or MATRIX_MARK in t:
        return False
    cards = list(re.finditer(r'<div class="pick-card">', t))
    if len(cards) < 4:
        return False
    href_before = t.count("href=")

    # split into segments, renumber cards with anchors
    parts = t.split('<div class="pick-card">')
    rebuilt = [parts[0]]
    rows = []
    for i, seg in enumerate(parts[1:], 1):
        body = seg
        h2 = re.search(r"<h2>([^<]+)</h2>", body)
        bf = re.search(r'<span class="pick-best-for">([^<]+)</span>', body)
        asin = re.search(r"/dp/([A-Z0-9]{10})", body)
        a = asin.group(1) if asin else ""
        title = h2.group(1) if h2 else f"Pick {i}"
        best = bf.group(1) if bf else "Everyday use"
        go = f"/go/asin/{a}" if a else (re.search(r'href="([^"]+)"', body).group(1) if re.search(r'href="([^"]+)"', body) else "#")
        rows.append((i, title, best, go))
        seg = f'<div class="pick-card" id="pick-{i}">' + seg
        # verdict box
        if a and a in notes and VERDICT_MARK not in body:
            n = notes[a]
            box = (f'<div class="{VERDICT_MARK}"><h4>Durability &amp; Ownership Verdict</h4>'
                   f'<p><strong>Expected lifespan:</strong> {esc(n["lifespan"])}</p>'
                   f'<p><strong>What wears out first:</strong> {esc(n["wears"])}</p>'
                   f'<p><strong>Repairability / warranty:</strong> {esc(n["repair"])}</p></div>')
            seg = seg.replace('<span class="pick-best-for">', box + '\n        <span class="pick-best-for">', 1)
        # smart pairing
        if a and a in pairs and PAIR_MARK not in body:
            pt, pa = pairs[a]
            link = (f'<p class="{PAIR_MARK}">🔗 Smart pairing: <a href="/go/asin/{pa}" '
                    f'rel="nofollow sponsored" target="_blank">{clip(pt, 42)}</a></p>')
            seg = re.sub(r'(<a[^>]*class="pick-cta"[^>]*>Shop on Amazon →</a>)', r"\1\n        " + link, seg, count=1)
        rebuilt.append(seg)
    t2 = "".join(rebuilt)

    # matrix under the intro (before the first anchored pick-card)
    first = t2.find('<div class="pick-card" id="pick-1">')
    if first != -1:
        rows_html = "".join(
            f'<tr><td><a href="#pick-{i}">{esc(clip(title))}</a></td><td>{esc(best)}</td>'
            f'<td><a class="matrix-cta" href="{go}" rel="nofollow sponsored" target="_blank">See it →</a></td></tr>'
            for i, title, best, go in rows)
        matrix = (f'<div class="pick-matrix">\n<h2 class="{MATRIX_MARK}">⚡ At a Glance</h2>\n'
                  f'<table>\n<tr><th>Pick</th><th>Best For</th><th>Action</th></tr>\n'
                  f'{rows_html}\n</table>\n</div>\n')
        t2 = t2[:first] + matrix + t2[first:]

    # USA callout (once, only for matching topics)
    if CALLOUT_MARK not in t2 and US_RE.search(file.name + " " + (re.search(r"<title>([^<]+)", t2).group(1) if "<title>" in t2 else "")):
        callout = (f'<div class="{CALLOUT_MARK}">\n'
                   f'<h4>🇺🇸 Built in the USA Alternative</h4>\n'
                   f'<p>Want this category sourced from American factories? Our '
                   f'<a href="/made-in-usa/">Made-in-USA collection</a> lists verified '
                   f'US-made everyday goods — and every new verified find goes out in the '
                   f'weekly American-Made Roundup (<a href="/newsletter.html">subscribe free</a>).</p>\n'
                   f'</div>\n')
        anchor = t2.rfind("</main>")
        if anchor != -1:
            t2 = t2[:anchor] + callout + t2[anchor:]

    # layer-6 CSS (once)
    if CSS_MARK not in t2 and "</head>" in t2:
        t2 = t2.replace("</head>", LAYER6_CSS + "</head>", 1)

    # guard: original hrefs preserved (we only ADD)
    if t2.count("href=") < href_before:
        print(f"GUARD-ABORT {file}: lost hrefs")
        return False
    file.write_text(t2)
    return True


def enrich_legacy(file: Path, notes, pairs):
    """Old-format guides: product blocks start at an <h2> whose body carries a
    /dp/ or /go/asin link. 4+ such blocks -> inject anchors, matrix, verdicts,
    USA callout and pair lines (Layer-6 item 1/2/4/5)."""
    t = file.read_text(errors="ignore")
    if MATRIX_MARK in t or 'class="pick-matrix"' in t or '<div class="pick-card">' in t:
        return False
    blocks = list(re.finditer(r"<h([23])[^>]*>([^<]{10,})</h\1>", t))
    # product-looking headings; sub-headings like "Why It's Worth It" are absorbed
    # into the parent product's segment instead of becoming their own rows
    SKIP = re.compile(r"(?i)^(why (it'?s? ?worth|we)|best ?for|pros|cons|quick (take|verdict|specs)|specs|final|bottom line|verdict|faq|wrapping|conclusion|our take|who it'?s for|the details|related|at a glance|introduction|what (we|you))")
    cands = []
    for i, m in enumerate(blocks):
        title = re.sub(r"\s+", " ", m.group(2)).strip()
        if SKIP.match(title):
            continue
        rank = int(m.group(1))
        end = len(t)
        for j in range(i + 1, len(blocks)):
            if int(blocks[j].group(1)) <= rank:
                end = blocks[j].start()
                break
        seg = t[m.end():end]
        ma = re.search(r"(?:/dp/|/go/asin/)([A-Z0-9]{10})", seg)
        if ma:
            cands.append([m, seg, ma.group(1), end])
    # parent wrapper: drop a candidate that contains another candidate's heading
    cards = []
    for c in cands:
        if any(o is not c and c[0].end() < o[0].start() < c[3] for o in cands):
            continue
        cards.append(c)
    if len(cards) < 4:
        return False
    href_before = t.count("href=")
    parts = [t[:cards[0][0].start()]]
    rows = []
    for i, (m, seg, a, _end) in enumerate(cards, 1):
        title = re.sub(r"\s+", " ", m.group(2)).strip()
        mp = re.search(r"(?i)\bbest for\b", seg)
        best = "Everyday use"
        if mp:
            tail = re.sub(r"<[^>]+>", " ", seg[mp.end():mp.end() + 180])
            tail = re.sub(r"\s+", " ", tail).strip(" :\u00b7\u2014-")
            if tail:
                best = tail.split(".")[0][:70].strip()
        go = "/go/asin/" + a
        rows.append((i, title, best, go))
        mo = re.match(r"<h[23][^>]*>", m.group(0))
        open_tag = mo.group(0)
        if "id=" not in open_tag:
            open_tag = open_tag[:-1] + f' id="pick-{i}">'
        ins = ""
        nd = notes.get(a)
        if nd and (nd.get("lifespan") or nd.get("wears")):
            ins += (f'<div class="{VERDICT_MARK}"><h4>Durability &amp; Ownership Verdict</h4>'
                    f'<p><strong>Expected lifespan:</strong> {esc(nd.get("lifespan") or "Depends on use.")}</p>'
                    f'<p><strong>What wears out first:</strong> {esc(nd.get("wears") or "Check recent reviews.")}</p>'
                    f'<p><strong>Repairability / warranty:</strong> {esc(nd.get("repair") or "Confirm terms on the live listing.")}</p></div>\n        ')
        if a in pairs:
            pt, pa = pairs[a]
            ins += (f'<p class="{PAIR_MARK}">🔗 Smart pairing: <a href="/go/asin/{pa}" '
                    f'rel="nofollow sponsored" target="_blank">{clip(pt, 42)}</a></p>\n        ')
        nxt = t[m.end():] if i == len(cards) else t[m.end():cards[i][0].start()]
        parts.append(open_tag + m.group(2) + re.search(r"</h[23]>$", m.group(0)).group(0) + "\n        " + ins + nxt)
    rebuilt = "".join(parts)
    p1 = rebuilt.find('id="pick-1"')
    if p1 == -1:
        return False
    first = rebuilt.rfind("<h2", 0, p1)
    # ensure anchor ids survived
    if 'id="pick-1"' not in rebuilt:
        return False
    rows_html = "".join(
        f'<tr><td><a href="#pick-{i}">{esc(clip(title))}</a></td><td>{esc(best)}</td>'
        f'<td><a class="matrix-cta" href="{go}" rel="nofollow sponsored" target="_blank">See it →</a></td></tr>'
        for i, title, best, go in rows)
    matrix = (f'<div class="{MATRIX_MARK}">\n<h2>⚡ At a Glance</h2>\n<table>\n'
              f'<tr><th>Pick</th><th>Best For</th><th>Action</th></tr>\n{rows_html}\n</table>\n</div>\n')
    rebuilt = rebuilt[:first] + matrix + rebuilt[first:]
    # USA callout
    if CALLOUT_MARK not in rebuilt and US_RE.search(file.name + " " + (re.search(r"<title>([^<]+)", rebuilt).group(1) if "<title>" in rebuilt else "")):
        callout = (f'<div class="{CALLOUT_MARK}">\n'
                   f'<h4>🇺🇸 Built in the USA Alternative</h4>\n'
                   f'<p>Want this category sourced from American factories? Our '
                   f'<a href="/made-in-usa/">Made-in-USA collection</a> lists verified '
                   f'US-made everyday goods — and every new verified find goes out in the '
                   f'weekly American-Made Roundup (<a href="/newsletter.html">subscribe free</a>).</p>\n'
                   f'</div>\n')
        for anchor in ("</main>", "</article>", "<footer"):
            p = rebuilt.rfind(anchor)
            if p != -1:
                rebuilt = rebuilt[:p] + callout + rebuilt[p:]
                break
    # CSS block
    if CSS_MARK not in rebuilt and "</head>" in rebuilt:
        rebuilt = rebuilt.replace("</head>", LAYER6_CSS + "</head>", 1)
    if rebuilt.count("href=") < href_before:
        print(f"GUARD-ABORT {file.name}: lost hrefs")
        return False
    if rebuilt != t:
        file.write_text(rebuilt)
        return True
    return False


def main():
    notes = load_notes()
    pairs = load_pairs()
    n = 0
    for f in sorted((SITE / "blog").glob("*.html")) + [SITE / "blog.html"]:
        if f.exists() and (enrich(f, notes, pairs) or enrich_legacy(f, notes, pairs)):
            n += 1
            print("enriched:", f.relative_to(ROOT))
    print(f"ROUNDUP_ENRICH: {n} post(s) | notes={len(notes)} pairs={len(pairs)}")


if __name__ == "__main__":
    main()
