#!/usr/bin/env python3
"""WIG holiday conversion UI (Dec 12-23 EST window). Build-time date gate: outside the
window the markup ships collapsed AND the embedded guard removes it from the DOM entirely —
auto-sunset Dec 24 00:00 EST with zero manual intervention. Static bar, no animated CSS.

2026-12-18 fixes (owner report: section "not displaying properly"):
- Day math bug: old guard did Date.now()+getTimezoneOffset()*60000+5*3600000, which
  double-shifted for US viewers => evenings showed the NEXT day's pick (Day 8 on Dec 18).
  Correct EST wall-clock = Date.now()-5*3600000 read via getUTC* (viewer-tz independent).
- Spotlight now renders a real product mini-card (image, name, provenance, CTA) instead
  of a bare text strip. Server marks the BUILD-day card visible so a JS failure still
  shows one pick; client guard re-picks the true viewing day and handles sunset/removal.
- 🇺🇸 regional-indicator pairs render as literal "us" on Windows font stacks — replaced
  with an inline SVG flag everywhere on injected surfaces.
- Idempotent RE-inject: previously injected blocks are stripped and re-rendered so
  re-running this script updates the design instead of skipping.
"""
import datetime, pathlib, json, re, sys

R = pathlib.Path(__file__).resolve().parent.parent

FLAG = ('<svg viewBox="0 0 18 9" width="16" height="8" aria-hidden="true" '
        'style="display:inline-block;vertical-align:-1px;margin-right:5px">'
        '<rect width="18" height="9" fill="#b22234"/>'
        '<g fill="#ffffff"><rect y="1" width="18" height="1"/><rect y="3" width="18" height="1"/>'
        '<rect y="5" width="18" height="1"/><rect y="7" width="18" height="1"/></g>'
        '<rect width="8" height="5" fill="#3c3b6e"/></svg>')


def est_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(hours=5)  # December = EST (UTC-5)


def in_window(d=None):
    d = d or est_now()
    return d.year == 2026 and d.month == 12 and 12 <= d.day <= 23


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")


def pool():
    try:
        raw = json.loads((R / "_data/made_in_usa.json").read_text())
        items = raw.get("products", raw) if isinstance(raw, dict) else raw
    except Exception:
        items = []
    return [i for i in items if i.get("made_in_usa")]


def pills_block():
    pills = [("Under $25", "/categories/gifts/?budget=25"), ("Under $50", "/categories/gifts/?budget=50"),
             ("Stocking Stuffers", "/categories/gifts/?budget=25&type=stocking"), ("For Him", "/categories/gifts/?for=him"),
             ("For Her", "/categories/gifts/?for=her"), ("Made in USA", "/made-in-usa/")]
    spans = ""
    for t, u in pills:
        label = FLAG + t if t == "Made in USA" else t
        spans += ('<a class="pill" style="display:inline-block;border:1px solid #d1d5db;border-radius:999px;'
                  'padding:6px 14px;margin:4px;text-decoration:none;color:#111;background:#fff;font-size:14px" '
                  'href="' + u + '">' + label + '</a>')
    return '<div id="wig-gift-pills" style="text-align:center;margin:10px 0">' + spans + '</div>'


def cutoff_block(show):
    style = "" if show else ' style="display:none"'
    return ('<div id="wig-cutoff-bar"' + style + '><p style="background:#111827;color:#fff;text-align:center;'
            'margin:0;padding:10px 14px;font-size:15px">📦 Prime &amp; Fast-Ship Picks — Order by Dec 21 for Christmas Delivery</p></div>')


def _item_location(it):
    city, state, brand = _esc(it.get("factory_city", "")), _esc(it.get("factory_state", "")), _esc(it.get("brand", ""))
    if city and state:
        loc = f"Made in {city}, {state}"
    elif it.get("verification_status") == "listed":
        loc = "Made in USA — per the brand's own listing"
    else:
        loc = "Made in the USA"
    if brand:
        loc += f" · {brand}"
    return loc


def spotlight_block(show):
    items = pool()[:12]
    day_now = (est_now().day - 11) if in_window() else 1
    cards = []
    for i, it in enumerate(items):
        n, asin, img = _esc(it.get("name", "")), it.get("asin", ""), it.get("image", "")
        cta = (f'<a href="/go/asin/{_esc(asin)}?src=12days" rel="nofollow sponsored" target="_blank" '
               'style="flex:0 0 auto;padding:10px 14px;border-radius:10px;background:#16a34a;color:#fff;'
               'font-weight:700;font-size:.9rem;text-decoration:none;white-space:nowrap">See the pick →</a>') if asin else ""
        imgtag = (f'<img src="{_esc(img)}" alt="{n}" loading="lazy" width="72" height="72" '
                  'style="flex:0 0 72px;width:72px;height:72px;object-fit:contain;border-radius:10px;background:#f9fafb">') if img else ""
        body = (f'<div style="flex:1;min-width:0">'
                f'<div style="font-size:.74rem;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#b91c1c">🎁 12 Days of Worth-It Gifts · Day {i + 1} of 12</div>'
                f'<div style="font-weight:700;font-size:1.02rem;margin:3px 0 2px">{n}</div>'
                f'<div style="font-size:.84rem;color:#6b7280">{_item_location(it)} — '
                f'<a href="/made-in-usa/" style="color:#7c3aed">see all USA picks</a></div></div>')
        disp = "" if (show and (i + 1) == day_now) else "display:none;"
        cards.append(f'<div class="wig-spot day-{i + 1}" data-day="{i + 1}" style="{disp}">'
                     '<div style="display:flex;gap:14px;align-items:center;max-width:660px;margin:12px auto;'
                     'border:1px solid #e5e7eb;border-radius:14px;padding:14px 16px;background:#fff;'
                     'box-shadow:0 2px 8px rgba(0,0,0,.06)">' + imgtag + body + cta + '</div></div>')
    days = "".join(cards) if cards else '<div class="wig-spot" data-day="1" style="display:none">No spotlight picks.</div>'
    style = "" if show else ' style="display:none"'
    guard = ("(function(){try{var g=new Date(Date.now()-5*3600000);"
             "var ok=g.getUTCFullYear()===2026&&g.getUTCMonth()===11&&g.getUTCDate()>=12&&g.getUTCDate()<=23;"
             "if(!ok){var x=document.getElementById('wig-holiday-spotlight');if(x&&x.parentNode)x.parentNode.removeChild(x);return;}"
             "var d=g.getUTCDate()-11;"
             "var s=document.querySelectorAll('.wig-spot');"
             "for(var i=0;i<s.length;i++){s[i].style.display=(+s[i].getAttribute('data-day')===d)?'':'none';}"
             "}catch(e){}})();")
    # 2026-12-18 owner pass 2: standalone h2 removed — the card's own red eyebrow label
    # already carries the campaign name; a left-aligned "12 Days…" line above a centered
    # card read rough/out of place. Container div stays (JS sunset targets it).
    return '<div id="wig-holiday-spotlight"' + style + '>' + days + '<script>' + guard + '</script></div>'


def _strip(t):
    """Remove previously injected holiday blocks so re-running updates the design."""
    t = re.sub(r'<div id="wig-gift-pills".*?</div>\s*', '', t, flags=re.S)
    t = re.sub(r'<div id="wig-cutoff-bar".*?</div>\s*', '', t, flags=re.S)
    t = re.sub(r'<div id="wig-holiday-spotlight".*?</script></div>\s*', '', t, flags=re.S)
    t = re.sub(r'<div class="facet" data-facet="made_in_usa">.*?</script>\s*', '', t, flags=re.S)
    t = re.sub(r'<script>\(function\(\)\{try\{var g=.*?</script>\s*', '', t, flags=re.S)
    return t


def main():
    show = in_window()
    if "--force-show" in sys.argv:
        show = True
    if "--force-hide" in sys.argv:
        show = False
    blocks = pills_block() + cutoff_block(show) + spotlight_block(show)
    fac = R / "scripts" / "usa_facet_snippet.html"
    facet_html = fac.read_text() if fac.exists() else ""
    guard_bar = ("<script>(function(){try{var g=new Date(Date.now()-5*3600000);"
                 "var ok=g.getUTCFullYear()===2026&&g.getUTCMonth()===11&&g.getUTCDate()>=12&&g.getUTCDate()<=23;"
                 "var bar=document.getElementById('wig-cutoff-bar');"
                 "if(!ok&&bar&&bar.parentNode){bar.parentNode.removeChild(bar);}}catch(e){}})();</script>")
    targets = ["_site/index.html", "_site/categories/gifts/index.html",
               "_site/best-of/index.html"]
    done = 0
    for rel in targets:
        p = R / rel
        if not p.exists():
            continue
        t0 = p.read_text()
        t = _strip(t0)
        was = 'id="wig-gift-pills"' in t0
        m = re.search(r"</section>", t)
        m2 = re.search(r"<h1[^>]*>.*?</h1>", t, re.S)
        if rel == "_site/index.html" and m:
            idx = m.end()
        elif m2:
            idx = m2.end()
        elif m:
            idx = m.end()
        else:
            idx = t.find("<body")
            idx = t.find(">", idx) + 1
        extra = facet_html if "gifts" in rel else ""
        t = t[:idx] + "\n" + blocks + extra + guard_bar + t[idx:]
        p.write_text(t)
        done += 1
        print("holiday UI injected:", rel, "(visible=" + ("yes" if show else "no — outside Dec 12-23 EST window") + (", replaced prior block" if was else "") + ")")
    if not done:
        print("WARN: no holiday UI targets found")


if __name__ == "__main__":
    main()
