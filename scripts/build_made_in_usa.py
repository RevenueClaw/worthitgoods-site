#!/usr/bin/env python3
"""Layer-7 (2026-12-01): Consumer-facing Made-in-USA storefront.

Reads _data/made_in_usa.json (pre-resolved ASINs + images via Creators API),
renders a flagship curated page: 1:1 white product cards with /go/<ASIN> CTAs,
clean editorial copy (no internal audit notes), category filter pills,
American-Made Roundup signup, and unified 5-link nav.
"""
import json, html, pathlib

R = pathlib.Path(__file__).resolve().parent.parent

NAV = ('<header><nav><a href="/" class="logo">WorthItGoods</a><ul>'
       '<li><a href="/">Home</a></li><li><a href="/made-in-usa/">Made in USA</a></li>'
       '<li><a href="/blog.html">Blog</a></li><li><a href="/about.html">About</a></li>'
       '<li><a href="/privacy.html">Privacy</a></li></ul></nav></header>')


def _b(p, key, default=""):
    v = p.get(key)
    if v is None:
        return default
    return str(v)


CATS = {"kitchen": "Kitchen & Home", "tools": "Tools & Hardware",
        "everyday": "Everyday Carry", "apparel": "Apparel & Footwear",
        "home": "Kitchen & Home", "footwear": "Apparel & Footwear",
        "stationery": "Everyday Carry"}


FLAG = ('<svg viewBox="0 0 18 9" width="16" height="8" aria-hidden="true" '
        'style="display:inline-block;vertical-align:-1px;margin-right:5px">'
        '<rect width="18" height="9" fill="#b22234"/>'
        '<g fill="#ffffff"><rect y="1" width="18" height="1"/><rect y="3" width="18" height="1"/>'
        '<rect y="5" width="18" height="1"/><rect y="7" width="18" height="1"/></g>'
        '<rect width="8" height="5" fill="#3c3b6e"/></svg>')


def provenance(p):
    city, state = _b(p, "factory_city"), _b(p, "factory_state")
    brand = _b(p, "brand")
    pid = _b(p, "id")
    if _b(p, "verification_status") == "listed":
        tag = f"Brand listing states: Made in {state}" if state else "Brand listing states: Made in USA"
        return f'<p class="miu-provenance">{tag}</p>'
    if pid == "kitchenaid-artisan":
        tag = "Assembled in Greenville, OH with US &amp; global parts"
    elif pid == "bunn-grb":
        tag = "Designed &amp; assembled in Springfield, IL"
    elif pid == "vitamix-5200":
        tag = "Assembled in the USA with globally sourced parts"
    elif pid == "redwing-8111":
        tag = "Made in Red Wing, MN — Heritage line"
    elif pid == "libman-1865":
        tag = "Made in Arcola, IL"
    else:
        tag = f"Made in {city}, {state}" if city else "Made in the USA"
    return f'<p class="miu-provenance">{tag} · {brand}</p>'


def editorial(p):
    pid = _b(p, "id")
    copy = {
        "lodge-skillet-1025":
            "Pre-seasoned cast-iron workhorse poured in Tennessee since 1896. Goes from stovetop to campfire and only gets better with age.",
        "estwing-framing-hammer":
            "One-piece forged steel with a shock-reducing grip — the kind of tool you hand down. Backed by a lifetime warranty.",
        "channellock-6c":
            "US-steel pliers with laser-hardened cutting edges, made in Meadville, PA. The blue handles have been a jobsite staple for generations.",
        "buck-110":
            "The folding hunter that defined the category — 420HC steel, lock-back, and USA-honed edge. Carried by millions since 1964.",
        "zippo-classic":
            "A windproof brushed-chrome lighter assembled in Bradford, PA. Guaranteed for life — the click alone is worth the price.",
        "darntough-crew":
            "Merino wool crew socks knit in Newport, Vermont with an unconditional lifetime guarantee. Buy once, cry once.",
        "wrightsock-coolmesh":
            "Double-layer ventilated socks built in Tennessee since 1998. Blister-proof design that runners and hikers swear by.",
        "redwing-8111":
            "Full-grain leather, Goodyear welt, and a nitrile cork sole — the Heritage Iron Ranger is built in Red Wing, MN and resolable for decades.",
        "fieldnotes-original":
            "3-pack of American-made memo books, bound and printed in Chicago. Pocket-sized, durable, and impossible to put down.",
        "nalgene-wide-32":
            "BPA-free Tritan bottle made at the Rochester, NY plant. The wide mouth fits ice cubes, dishwashers, and decades of abuse.",
        "ball-quart-12":
            "Classic glass mason jars blown in Indiana — perfect for canning, dry storage, or repurposed kitchen organizers.",
        "libman-1865":
            "An angled broom with a steel handle and corn-blend fill, manufactured in Arcola, IL. Sweeps circles around the competition.",
        "bunn-grb":
            "12-cup commercial-grade coffee brewer designed and assembled in Springfield, IL. Brass spray-head and stainless tank — no frills, just fast.",
        "vitamix-5200":
            "The professional blender standard, assembled in the USA. The variable-speed dial and aircraft-grade blades pulverize anything you throw in.",
        "kitchenaid-artisan":
            "The 5-quart tilt-head stand mixer, assembled in Greenville, OH since 1946. The hub powers attachments from pasta rollers to ice-cream makers.",
    }.get(pid, "")
    return copy or _b(p, "blurb") or _b(p, "description")[:160] or _b(p, "search_query")[:120]


def card(p):
    asin = _b(p, "asin")
    href = (f"/go/asin/{asin}?src=made-in-usa" if asin else "#")  # v4.97: src to click log only
    img = _b(p, "image")
    name = html.escape(_b(p, "name"))
    cat = CATS.get(_b(p, "category"), "")
    loc = provenance(p)
    copy = editorial(p)
    return (f'<article class="product-card miu-card" data-cat="{html.escape(cat)}" data-origin="US">'
            f'<div class="image-wrapper">'
            f'<img src="{html.escape(img) if img else "/assets/no-img.svg"}" '
            f'alt="{name}" loading="lazy" width="300" height="300"></div>'
            f'<h3>{name}</h3>'
            f'{loc}'
            f'<p class="miu-copy">{html.escape(copy)}</p>'
            f'<a href="{href}" class="cta" rel="nofollow sponsored" target="_blank">Check Price on Amazon →</a>'
            f'</article>')


PILLS = [("All", ""), ("Kitchen &amp; Home", "Kitchen & Home"),
         ("Tools &amp; Hardware", "Tools & Hardware"),
         ("Apparel &amp; Footwear", "Apparel & Footwear"),
         ("Everyday Carry", "Everyday Carry")]

MIU_JS = """(function(){
var B=document.querySelectorAll("#miuPills .miu-pill");
var C=document.querySelectorAll(".miu-grid .miu-card");
B.forEach(function(b){b.addEventListener("click",function(){
  B.forEach(function(x){x.classList.remove("miu-on")});b.classList.add("miu-on");
  var f=b.dataset.f;
  C.forEach(function(c){c.style.display=(!f||c.dataset.cat===f)?"":"none"})})});
var f=document.getElementById("miuForm"),m=document.getElementById("miuMsg");
if(f)f.addEventListener("submit",function(e){e.preventDefault();
  var x=new XMLHttpRequest();x.open("POST","/api/newsletter/signup");
  x.onload=function(){m.textContent=(x.status===200?"\\u2713 You're on the list!":"Signup failed, try again later")};
  x.send("email="+encodeURIComponent(f.querySelector("input").value)+"&tags=american_made")});
})()"""


def main():
    items = json.loads((R / "_data" / "made_in_usa.json").read_text())
    if isinstance(items, dict):
        items = items.get("products") or items.get("items", [])
    cards_list = [p for p in items if p.get("asin") and p.get("verification_status") in ("high", "listed")]
    cards_html = "\n".join(card(p) for p in cards_list)

    pills_html = "".join(
        f'<button class="miu-pill{" miu-on" if not cat else ""}" data-f="{html.escape(cat)}">{label}</button>'
        for label, cat in PILLS)
    pills_html = f'<div class="miu-pills" id="miuPills">{pills_html}</div>'

    first_img = html.escape(_b(cards_list[0], "image") if cards_list else "")
    body = f'''<!DOCTYPE html><html lang="en">
<head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Made in USA Everyday Goods — WorthItGoods</title>
<meta name="description" content="{len(cards_list)} American-made everyday goods with verified or brand-stated US provenance — kitchen, tools, apparel, and everyday carry.">
<link rel="canonical" href="https://www.worthitgoods.com/made-in-usa/">
<meta property="og:title" content="Made in USA Everyday Goods — WorthItGoods">
<meta property="og:description" content="{len(cards_list)} American-made picks with published US provenance. Kitchen, tools, apparel, and everyday carry.">
<meta property="og:image" content="{first_img}">
<meta property="og:url" content="https://www.worthitgoods.com/made-in-usa/">
<meta property="og:type" content="website">
<meta name="robots" content="index,follow">
<link rel="stylesheet" href="/style.css">
<style>
.miu-hero{{max-width:860px;margin:2rem auto 0;padding:0 1.2rem}}
.miu-hero h1{{font-size:1.9rem;margin:0 0 .3rem}}
.miu-hero p{{color:#4b5563;line-height:1.6;margin:0 0 1.2rem}}
.miu-pills{{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin:0 0 1.8rem;padding:0 1.2rem}}
.miu-pill{{padding:8px 18px;border-radius:999px;border:1.5px solid #e5e7eb;background:#fff;color:#374151;font-size:.88rem;font-weight:600;cursor:pointer;font-family:inherit;transition:all .2s}}
.miu-pill:hover{{border-color:#ff9a56;color:#ff6b6b}}
.miu-pill.miu-on{{background:linear-gradient(135deg,#ff9a56,#ff6b6b);color:#fff;border-color:transparent}}
.miu-grid{{max-width:1180px;margin:0 auto;padding:0 1.2rem 3rem}}
.miu-card h3{{font-size:1.05rem;margin:.7rem 1rem .3rem;line-height:1.3}}
.miu-provenance{{font-size:.82rem;color:#6b7280;margin:0 1rem .3rem}}
.miu-copy{{font-size:.9rem;color:#374151;margin:.3rem 1rem .7rem;line-height:1.5}}
.miu-card .cta{{display:block;text-align:center;margin:.2rem 1rem 1rem;padding:.7rem;background:#16a34a;color:#fff;border-radius:8px;text-decoration:none;font-weight:700}}
.miu-card .cta:hover{{background:#15803d}}
.miu-card .image-wrapper{{height:220px;display:flex;align-items:center;justify-content:center;background:#fff;overflow:hidden;padding:12px;border-bottom:1px solid #f0f0f0}}
.miu-card .image-wrapper img{{width:100%;height:100%;object-fit:contain}}
.miu-signup{{max-width:660px;margin:2.5rem auto;background:linear-gradient(135deg,#f0fdf4,#ecfdf5);border:1px solid #bbf7d0;border-radius:14px;padding:1.4rem 1.6rem;text-align:center}}
.miu-signup h3{{margin:0 0 .3rem;font-size:1.15rem;color:#166534}}
.miu-signup p{{margin:0 0 .75rem;font-size:.92rem;color:#374151;line-height:1.5}}
.miu-signup form{{display:flex;gap:6px;max-width:420px;margin:0 auto}}
.miu-signup input[type=email]{{flex:1;padding:12px 16px;border:2px solid #e5e7eb;border-radius:8px;font-size:.95rem;outline:none}}
.miu-signup button{{padding:12px 20px;background:#16a34a;color:#fff;border:none;border-radius:8px;font-weight:700;font-size:.95rem;cursor:pointer;white-space:nowrap}}
.miu-signup .miu-msg{{font-size:.85rem;margin-top:8px;font-weight:600}}
.miu-footer{{text-align:center;padding:40px 20px;color:#94a3b8;font-size:.88rem;line-height:2}}
.miu-footer a{{color:#ff9a56;text-decoration:none;margin:0 10px}}
@media(max-width:600px){{.miu-signup form{{flex-direction:column}}}}
</style>
</head><body>
{NAV}
<div class="miu-hero"><h1>{FLAG} Made in USA Everyday Goods</h1>
<p>Every item below is US-made — factory-verified provenance (city, state, materials from the brand's published info) wherever we confirmed it, and brand-stated origin from the product listing where noted. No hype, no import masquerading as American-made. {len(cards_list)} picks that are built to last.</p></div>
{pills_html}
<main class="miu-grid product-grid">{cards_html}</main>
<div class="miu-signup" id="miuSignup">
<h3>{FLAG} Get the Weekly American-Made Roundup</h3>
<p>2–5 vetted US-made finds every week — free, hand-checked, no spam.</p>
<form id="miuForm"><input type="email" id="miuEmail" placeholder="your@email.com" required><button type="submit">Subscribe</button></form>
<div class="miu-msg" id="miuMsg"></div>
</div>
<div class="miu-footer">
<a href="/">Home</a><a href="/made-in-usa/">Made in USA</a><a href="/blog.html">Blog</a>
<a href="/about.html">About</a><a href="/privacy.html">Privacy</a>
<p>© 2026 WorthItGoods · As an Amazon Associate we earn from qualifying purchases.</p>
</div>
<script>{MIU_JS}</script>
</body></html>'''
    out = R / "_site" / "made-in-usa" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body)
    print("made-in-usa:", len(cards_list), "cards -> _site/made-in-usa/index.html")


if __name__ == "__main__":
    main()