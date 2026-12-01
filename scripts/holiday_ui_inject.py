#!/usr/bin/env python3
"""WIG holiday conversion UI (Dec 12-23 EST window). Build-time date gate: outside the
window the markup ships collapsed AND the embedded guard removes it from the DOM entirely —
auto-sunset Dec 24 00:00 EST with zero manual intervention. Static bar, no animated CSS."""
import datetime, pathlib, json, re, sys

R = pathlib.Path(__file__).resolve().parent.parent

def est_now():
    return datetime.datetime.utcnow() - datetime.timedelta(hours=5)  # December = EST (UTC-5)

def in_window(d=None):
    d = d or est_now()
    return d.year == 2026 and d.month == 12 and 12 <= d.day <= 23

def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")

def pills_block():
    pills = [("Under $25", "/categories/gifts/?budget=25"), ("Under $50", "/categories/gifts/?budget=50"),
             ("Stocking Stuffers", "/categories/gifts/?budget=25&type=stocking"), ("For Him", "/categories/gifts/?for=him"),
             ("For Her", "/categories/gifts/?for=her"), ("🇺🇸 Made in USA", "/made-in-usa/")]
    spans = "".join(
        '<a class="pill" style="display:inline-block;border:1px solid #d1d5db;border-radius:999px;'
        'padding:6px 14px;margin:4px;text-decoration:none;color:#111;background:#fff;font-size:14px" '
        'href="' + u + '">' + t + '</a>' for t, u in pills)
    return '<div id="wig-gift-pills" style="text-align:center;margin:10px 0">' + spans + '</div>'

def cutoff_block(show):
    style = "" if show else ' style="display:none"'
    return ('<div id="wig-cutoff-bar"' + style + '><p style="background:#111827;color:#fff;text-align:center;'
            'margin:0;padding:10px 14px;font-size:15px">📦 Prime &amp; Fast-Ship Picks — Order by Dec 21 for Christmas Delivery</p></div>')

def spotlight_block(show):
    try:
        items = json.loads((R / "_data/made_in_usa.json").read_text())
        if isinstance(items, dict):
            items = items.get("products") or items.get("items")
    except Exception:
        items = []
    picks = [str(i["name"]) for i in items][:12]
    days = "".join(
        '<div class="wig-spot day-' + str(i + 1) + '" data-day="' + str(i + 1) + '" style="display:none;'
        'border:1px solid #eee;border-radius:12px;padding:14px;margin:12px 0;background:#fff">'
        '<strong>🎁 12 Days of Worth-It Gifts — Day ' + str(i + 1) + ':</strong> ' + _esc(n) +
        ' — <a href="/made-in-usa/">see all USA picks</a></div>' for i, n in enumerate(picks))
    if not picks:
        days = '<div class="wig-spot" data-day="1" style="display:none">No spotlight picks.</div>'
    style = "" if show else ' style="display:none"'
    guard = ("(function(){try{var g=new Date(Date.now()+new Date().getTimezoneOffset()*60000+5*3600000);"
             "var ok=g.getUTCFullYear()===2026&&g.getUTCMonth()===11&&g.getUTCDate()>=12&&g.getUTCDate()<=23;"
             "if(!ok){var x=document.getElementById('wig-holiday-spotlight');if(x&&x.parentNode)x.parentNode.removeChild(x);return;}"
             "var d=g.getUTCDate()-11;"
             "var s=document.querySelectorAll('.wig-spot');"
             "for(var i=0;i<s.length;i++){s[i].style.display=(+s[i].getAttribute('data-day')===d)?'':'none';}"
             "}catch(e){}})();")
    return '<div id="wig-holiday-spotlight"' + style + '><h2>🎁 12 Days of Worth-It Gifts</h2>' + days + '<script>' + guard + '</script></div>'

def main():
    show = in_window()
    if "--force-show" in sys.argv:
        show = True
    if "--force-hide" in sys.argv:
        show = False
    blocks = pills_block() + cutoff_block(show) + spotlight_block(show)
    fac = R / "scripts" / "usa_facet_snippet.html"
    facet_html = fac.read_text() if fac.exists() else ""
    guard_bar = ("<script>(function(){try{var g=new Date(Date.now()+new Date().getTimezoneOffset()*60000+5*3600000);"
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
        t = p.read_text()
        if 'id="wig-gift-pills"' in t:
            continue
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
        print("holiday UI injected:", rel, "(visible=" + ("yes" if show else "no — outside Dec 12-23 EST window") + ")")
    if not done:
        print("WARN: no holiday UI targets found")

if __name__ == "__main__":
    main()
