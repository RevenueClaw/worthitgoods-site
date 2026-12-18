const fs = require('fs');
const path = require('path');

const productsDataPath = process.env.PRODUCTS_FILE || 'data/sample_products.json';
const siteDir = '_site';

// ── Made-in-USA provenance (Gate 1 2026-12-01; ASIN-strict rework 2026-12-18) ──
// Owner 13:39: USA chips/tags must be per-product verified. Brand-substring matching
// used to tag ANY product whose title contained a collection brand name (e.g. an
// imported "Lodge" accessory) — replaced with exact ASIN match against the curated
// collection. "pending"-tier entries are never tagged.
const wigUSAByAsin = (() => {
    const map = {};
    try {
        const raw = JSON.parse(fs.readFileSync('_data/made_in_usa.json', 'utf8'));
        (raw.products || raw.items || raw).forEach(p => {
            if (p && p.made_in_usa && ['high', 'listed'].includes(String(p.verification_status || '')) && p.asin) {
                map[String(p.asin).toUpperCase()] = p;
            }
        });
    } catch (e) { console.log('made_in_usa map unavailable:', e.message); }
    return map;
})();
function wigUSAFor(p) {
    let a = p.asin ? String(p.asin).toUpperCase() : '';
    if (!a) {
        const m = String(p.affiliate_url || p.url || '').match(/\/dp\/([A-Z0-9]{10})/);
        if (m) a = m[1];
    }
    return (a && wigUSAByAsin[a]) || null;
}

// 🇺🇸 regional indicators render as literal "us" on Windows font stacks — use inline SVG.
const FLAG_US = '<svg viewBox="0 0 18 9" width="16" height="8" aria-hidden="true" style="display:inline-block;vertical-align:-1px;margin-right:4px"><rect width="18" height="9" fill="#b22234"/><g fill="#ffffff"><rect y="1" width="18" height="1"/><rect y="3" width="18" height="1"/><rect y="5" width="18" height="1"/><rect y="7" width="18" height="1"/></g><rect width="8" height="5" fill="#3c3b6e"/></svg>';

// ── Seasonal Theme Configuration ──────────────────────────────────────────────
const SEASONAL_THEME = process.env.SEASONAL_THEME || (() => {
    try {
        // Check filesystem for .seasonal-active + .seasonal-theme-name
        // Cloudflare Pages checks out a fresh copy — these files are in git
        const fs = require('fs');
        const activePath = '.seasonal-active';
        const namePath = '.seasonal-theme-name';
        if (fs.existsSync(activePath) && fs.existsSync(namePath)) {
            const ts = parseInt(fs.readFileSync(activePath, 'utf8').trim(), 10);
            const now = Math.floor(Date.now() / 1000);
            const maxAge = 5 * 86400; // 5 days
            // Honor explicit expiry (commit 032877a added .seasonal-expires in build.sh
            // but this fallback ignored it — theme banner vanished mid-season on CF builds).
            const expPath = '.seasonal-expires';
            const explicitLive = fs.existsSync(expPath) && now < parseInt(fs.readFileSync(expPath, 'utf8').trim(), 10);
            if (now - ts < maxAge || explicitLive) {
                const theme = fs.readFileSync(namePath, 'utf8').trim();
                console.log('🎨 Seasonal theme detected:', theme);
                return theme;
            } else {
                console.log('⏳ Seasonal theme expired');
            }
        }
    } catch (_) {}
    return '';
})();

const THEMES = {
    back_to_school: {
        badge: '🎒 Back to School Picks',
        tagline: 'Smart dorm & school essentials that actually make campus life better',
    },
    fall_essentials: {
        badge: '🍂 Fall Essentials',
        tagline: 'Cozy up — warm throws, comfort food gear, and the best of sweater weather',
    },
    halloween: {
        badge: '🎃 Halloween Fun',
        tagline: 'Spooky season gear — decorations, costumes, party games, and treats',
    },
    thanksgiving_host: {
        badge: '🦃 Thanksgiving Hosting',
        tagline: 'Roasting pans, serving pieces & clever host gifts for the big day',
    },
    holiday_gifts: {
        badge: '🎁 Holiday Gift Guide',
        tagline: 'Gifts people actually want — hand-picked for everyone on your list',
    },
};

const activeTheme = THEMES[SEASONAL_THEME] || null;

if (!fs.existsSync(siteDir)) {
    fs.mkdirSync(siteDir, { recursive: true });
}

const products = JSON.parse(fs.readFileSync(productsDataPath, 'utf8'));

// AMZ-COMPLIANCE 2026-11-05: never display or cache Amazon prices.
// Replace baked dollar figures in product copy with neutral guidance.
// 2026-11-22 rewrite: context-aware substitutions so the neutral phrasing
// never lands mid-noun-phrase (no "a the current price…", "the the …",
// "At at a budget-friendly price", or stranded "K" from "$200K").
function sanitizePriceText(v) {
    let s = String(v == null ? '' : v);
    // Grammar repairs run ALWAYS: earlier scrub artifacts are already baked
    // into stored copy with no $ left to trigger the substitutions.
    const repair = (t) => t
        .replace(/\bthe current price on Amazon\s*[KkMm]\+?(?![A-Za-z0-9])/gi, 'high-value')
        .replace(/\bat the current price on Amazon\b/gi, 'at a budget-friendly price')
        .replace(/\b([Tt]he) the current price on Amazon\b/g, '$1 listed')
        .replace(/\b([Aa]) the current price on Amazon\b/g,
            (m) => (m.charAt(0) === 'A' ? 'An affordable' : 'an affordable'))
        .replace(/\b(your|our|his|her|their|my) a the\b/gi, '$1')
        .replace(/\b([Aa]) the (high-value|budget-friendly|affordable|listed)\b/g,
            (m) => m.replace(/\ba the\b/i, 'a'))
        .replace(/\bThe current price on Amazon (?=[A-Z])/g, 'The ')
        .replace(/\bthe current price on Amazon (?=[A-Z])/g, 'the ')
        .replace(/\bprice on Amazon\s+price\b/gi, 'price on Amazon')
        .replace(/\b([Aa]t)\s+at\b/g, '$1')
        .replace(/\b([Tt]he) the\b/g, '$1')
        .replace(/\b([Aa]) the\b(?= [a-z$])/g, '$1')
        .replace(/\b([Aa]) a\b/g, '$1')
        // 2026-12-01: kill the mid-phrase collisions the old blind scrub baked into copy
        // ("Which the current price on Amazon Sprayer…", "sub-the current price on…")
        // and the orphan naked decimals ("(98.49)", "for 4.99", "charges 9.99").
        .replace(/\bsub-? ?the current price on Amazon\b/gi, 'sub-budget')
        .replace(/\b([A-Za-z])-the current price on Amazon\b/g, '$1-budget')
        .replace(/\b([Ww]hich|[Ww]hat|[Hh]ow|[Oo]ne|[Tt]wo|[Tt]hree|[Ff]our|[Ff]ive|[Ss]ix|[Ss]even|[Ee]ight|[Nn]ine|[Tt]en|Both|Just|Only|Costs|charges)\s+the current price on Amazon\s+(?=[A-Z])/g, '$1 ')
        .replace(/\bthe current price on Amazon\b/gi, 'the going rate')
        .replace(/\((?:was |now |only |just )?\d{1,4}(?:,\d{3})*\.\d{2}\)/g, '')
        .replace(/\b([Ff]or|[Aa]t|[Uu]nder|[Jj]ust|[Oo]nly|[Cc]osts|[Cc]harges?)\s+\d{1,4}\.\d{2}\b/g, '$1 less')
        .replace(/ {2,}/g, ' ');
    if (!/\$\s?\d/.test(s)) return repair(s);
    // K/M magnitude tokens ($200K warranty) — consume the suffix so it can never strand.
    s = s.replace(/\$\s?\d[\d,]*(?:\.\d{1,2})?\s*[KkMm]\+?(?![A-Za-z0-9])/g, 'high-value');
    // "under $X": reuse an existing at/for preposition instead of doubling it.
    s = s.replace(/\b((?:at|for)\s+)?under\s+\$\s?\d[\d,]*(?:\.\d{1,2})?\b/gi,
        (m, pre) => (pre ? pre : 'for ') + 'a budget-friendly price');
    // at/for + price: predicate slot -> budget phrasing. The product-record
    // validator rejects "at the current price on Amazon", so never emit it.
    s = s.replace(/\b([Aa]t|[Ff]or)\s+\$\s?\d[\d,]*(?:\.\d{1,2})?\b/g,
        (m, p) => p + ' a budget-friendly price');
    // Determiner + price: "the $30 upgrade" -> "the upgrade"; "a $10 kit" -> "an affordable kit".
    s = s.replace(/\b([Tt]he)\s+\$\s?\d[\d,]*(?:\.\d{1,2})?\b/g, '$1');
    s = s.replace(/\b([Aa]n?)\s+\$\s?\d[\d,]*(?:\.\d{1,2})?\b/g,
        (m, art) => (art.charAt(0) === 'A' ? 'An affordable' : 'an affordable'));
    // Demonstrative + price: "this $28 gadget" -> "this budget-friendly gadget".
    s = s.replace(/\b([Tt]his|[Tt]hese|[Tt]hat|[Tt]hose)\s+\$\s?\d[\d,]*(?:\.\d{1,2})?(?=\s+[a-z])/g, '$1 budget-friendly');
    // Parenthetical / magnitude-prefixed prices consume the whole token (no orphans).
    s = s.replace(/\((?:was |now |only |just )?\$\s?\d[\d,]*(?:\.\d{1,2})?\)/gi, 'a budget price');
    s = s.replace(/\bsub-\s?\$\s?\d[\d,]*(?:\.\d{1,2})?\b/gi, 'sub-budget');
    s = s.replace(/\b([Ww]hich|[Ww]hat|[Oo]ne|[Tt]wo|[Tt]hree|[Ff]our|[Ff]ive|Both|Just|Only|Even)\s+\$\s?\d[\d,]*(?:\.\d{1,2})?(?=\s+[A-Za-z])/g, '$1');
    // Remaining bare prices (incl. "/mo" forms): neutral in-context phrase.
    // 2026-12-02: bare prices become the pipeline's canonical neutral placeholder
    // (repair_copy LEGACY + button rules collapse it contextually downstream).
    s = s.replace(/\$\s?\d[\d,]*(?:\.\d{1,2})?(?:\s*\/\s*(?:mo|month|yr|year))?/g,
        'the going rate');
    return repair(s);
}
products.forEach(function (p) {
    if (p.description) p.description = sanitizePriceText(p.description);
    if (p.blurb) p.blurb = sanitizePriceText(p.blurb);
});

// ── Category & seasonal routing ──
const SEASONAL_RE = {
  holiday: /\bhalloween|christmas|xmas|santa|holiday|stocking|festive|thanksgiving|easter\b/i,
  patriotic: /\bpatriotic|american flag|usa|4th of july|memorial day|independence|bunting|windsock|porch goose\b/i,
  ghillie: /\bghillie\b/i,
  crochet: /\bcrochet|handmade coaster|knit hand\b/i,
  gag_novelty: /\bfunny|gag|novelty|joke|prank|white elephant|burrito|tortilla|pickle|sasquatch|gnome|monica['\u2019\u2018]s door\b/i,
};
function classifySeasonal(p) {
  const t = (p.title || '') + ' ' + (p.blurb || '');
  for (const [cat, re] of Object.entries(SEASONAL_RE)) if (re.test(t)) return cat;
  return null;
}

const EVERGREEN_CATS = [
  { key: 'kitchen-cooking', label: 'Kitchen & Cooking', color: '#9a3412', re: /\bkitchen|cook|bake|blender|knife|spoon|spatula|bowl|egg|dish|food|grater|peeler|cutting board|mixing|soup|utensil|plate|cup|mug|coffee|brew|skillet|pan|pot|rice|cooker|soap|sponge\b/i },
  { key: 'outdoor-travel', label: 'Outdoor & Travel', color: '#166534', re: /\bbackpack|bag|tote|luggage|travel|camping|outdoor|tent|hiking|cooler|hammock|flashlight|lantern|survival|paddle|suitcase|camp|travelling\b/i },
  { key: 'desk-tech', label: 'Desk & Tech', color: '#1e40af', re: /\bdesk|lamp|speaker|charger|cable|usb|camera|keyboard|monitor|phone|laptop|webcam|headphone|earbud|mouse|tech|gadget|bluetooth|wifi|adapter|hub|ssd|power bank|earbuds|e-reader\b/i },
  { key: 'tools-diy', label: 'Tools & DIY', color: '#6b21a8', re: /\btool|screwdriver|drill|tape|multitool|wrench|level|clamp|saw|plier|scissors|hardware|measur|repair|sander|driver|hex|socket|fastener|knife\b/i },
  { key: 'home-lifestyle', label: 'Home & Lifestyle', color: '#155e75', re: /\bhome|organizer|shelf|drawer|room|office|fan|air purifier|towel|blanket|pillow|mirror|clean|laundry|shoe|trash|sweeper|mattress|curtain|rug|sofa|closet|storage|box|bin|stool\b/i },
  { key: 'health-fitness', label: 'Health & Fitness', color: '#9f123b', re: /\bfitness|massage|posture|exercise|yoga|workout|gym|resistance|health|pain|relief|muscle|recovery|walking|running|balance|stretch|foam roller|tens\b/i },
];
function evergreenCategory(p) {
  const t = p.title || '';
  for (const c of EVERGREEN_CATS) if (c.re.test(t)) return c;
  return null;
}

const evergreenProducts = products.filter(p => !classifySeasonal(p));
// Homepage seasonal shelf: curated seasonal products were invisible on the main page
// (scattered in evergreen categories), which read as "the holiday batch vanished".
function seasonalShelfHtml() {
  if (!activeTheme) return '';
  const picks = products.filter(p => p.theme === SEASONAL_THEME).slice(0, 12);
  if (!picks.length) return '';
  const cards = picks.map(p => `
    <div class="product-card" style="border:1px solid #eee;border-radius:12px;padding:14px;text-align:center;background:#fff;">
      <img src="${thumbnailUrl(p.image || p.image_url)}" alt="${p.title.replace(/"/g,'&quot;')}" loading="lazy" width="150" height="150" style="max-height:130px;object-fit:contain;">
      <h3 style="font-size:0.92rem;min-height:3em;margin:8px 0;">${p.title}</h3>
      <a href="${amzHref(p.affiliate_url, p.title, 'homepage')}" class="cta" rel="nofollow sponsored" target="_blank">See if it's worth it →</a>
    </div>`).join('');
  return `<section id="seasonal-shelf" style="max-width:1150px;margin:18px auto 30px;padding:0 16px;">
    <h2 style="text-align:center;margin:6px 0 16px;">${activeTheme.badge} — limited-time picks</h2>
    <p style="text-align:center;color:#6b7280;margin:-8px 0 16px;">${activeTheme.tagline}</p>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px;">${cards}</div>
  </section>`;
}
const seasonalProducts = products.filter(classifySeasonal);
const catCounts = {};
for (const p of evergreenProducts) {
  const c = evergreenCategory(p);
  if (c) catCounts[c.key] = (catCounts[c.key] || 0) + 1;
}
const topCategories = Object.entries(catCounts)
  .sort((a, b) => b[1] - a[1])
  .slice(0, 4)
  .map(([key]) => EVERGREEN_CATS.find(c => c.key === key));
const categoryMap = {};
for (const p of products) {
  const s = classifySeasonal(p);
  if (s === 'holiday' || s === 'patriotic') { categoryMap[s] = categoryMap[s] || []; categoryMap[s].push(p); }
  else if (s) { categoryMap['seasonal-novelty'] = categoryMap['seasonal-novelty'] || []; categoryMap['seasonal-novelty'].push(p); }
  else {
    const c = evergreenCategory(p);
    const key = c ? c.key : 'other';
    categoryMap[key] = categoryMap[key] || []; categoryMap[key].push(p);
  }
}


function cleanTitle(title) {
    if (title.length <= 55) return title;
    for (const sep of [' \u2013 ', ' \u2014 ', ' - ', ' | ', ' \u2013', ' \u2014']) {
        const idx = title.indexOf(sep);
        if (idx > 30 && idx < 100) return title.slice(0, idx).trim();
    }
    const comma = title.indexOf(', ', 45);
    if (comma > 40 && comma < 100) return title.slice(0, comma).trim();
    return title.slice(0, 55).trim() + '\u2026';
}

// Shrink Amazon image URLs for grid thumbnails: SL500->SL400, AC_SL1500->SL400
function thumbnailUrl(url) {
    if (!url) return 'data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 400 400%22><rect fill=%22%23f3f4f6%22 width=%22400%22 height=%22400%22/><text fill=%22%239ca3af%22 font-family=%22sans-serif%22 font-size=%2220%22 text-anchor=%22middle%22 x=%22200%22 y=%22210%22>Image</text></svg>';
    return url.replace(/_(SL|AC_SL|US)\d{3,4}_/g, '_SL400_');
}

// Extract ASIN from Amazon affiliate URL
function asinFromUrl(url) {
    if (!url) return '';
    const m = url.match(/\/dp\/([A-Z0-9]{10})(?:\?|$)/);
    return m ? m[1] : '';
}

// Click rail 2026-11-24: CTAs route /go/asin/:asin → Pages Function logs wig_clicks → 301 → tagged Amazon URL.
// 2026-12-01 RESTORE: the same-day "direct links" rewrite starved the live tracking rail
// (PROJECTS.md money rail; functions/go/asin/[asin].js verified live — 301 with tag).
function amzHref(u, name, src) {
    if (!u) return "https://www.amazon.com/s?k=" + encodeURIComponent(name || "gifts") + "&tag=worthitgoods-20";
    const a = asinFromUrl(u);
    // v4.97: optional ?src= goes to OUR redirect function only (click attribution);
    // the Amazon Location it emits never carries src.
    if (a) return `/go/asin/${a}` + (src ? `?src=${src}` : '');
    return u;
}

// ── SEO: JSON-LD Structured Data ────────────────────────────────────────────

function generateProductSchema(products) {
    // Product schema for every item — enables Google rich results
    // Includes all fields required for Product-rich snippets (price, availability, currency)
    // Reference: https://developers.google.com/search/docs/appearance/structured-data/product
    const productSchemas = products.map((p, i) => {
        // Build offer with price if available
        // AMZ-COMPLIANCE: no cached Amazon price/availability in structured data.
        const offer = {
            "@type": "Offer",
            "url": p.affiliate_url,
            "itemCondition": "https://schema.org/NewCondition",
            "seller": {
                "@type": "Organization",
                "name": "Amazon.com"
            }
        };
        
        // Extract ASIN from affiliate URL (format: /dp/B0XXXXX?tag=...)
        const asinMatch = (p.affiliate_url || '').match(/\/dp\/([A-Z0-9]{10})(?:\?|$)/);
        const asin = asinMatch ? asinMatch[1] : null;

        const schema = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": p.title,
            "image": p.image || p.image_url,
            "description": (p.blurb || p.description || "").substring(0, 300),
            "sku": asin,
            "mpn": asin,
            "offers": offer
        };

        // Add brand if we can extract it from title
        const brand = extractBrand(p.title);
        if (brand) {
            schema.brand = {
                "@type": "Brand",
                "name": brand
            };
        }

        return schema;
    }).filter(s => s !== null);

    // Aggregate all schemas into @graph for cleaner output
    const graph = [
        // Organization schema
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": "WorthItGoods",
            "url": "https://www.worthitgoods.com",
            "description": "Curated product discovery — honest picks, no hype."
        },
        // WebSite schema
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "WorthItGoods",
            "url": "https://www.worthitgoods.com",
            "potentialAction": {
                "@type": "SearchAction",
                "target": {
                    "@type": "EntryPoint",
                    "urlTemplate": "https://www.worthitgoods.com/#products"
                },
                "query-input": "required name=search_term_string"
            }
        },
        ...productSchemas
    ];

    // Use @graph to pack all schemas into one script tag (cleaner, fewer bytes)
    return `
<script type="application/ld+json">${JSON.stringify({"@context": "https://schema.org", "@graph": graph}, null, 2)}</script>`;
}

function extractBrand(title) {
    // Common brands seen in our products
    const brands = [
        "HOTLIGH", "OLIGHT", "Gerber", "XXXFLOWER", "Rerdeim",
        "Govee", "GoveeLife", "Anker", "Belkin", "Coleman",
        "Carhartt", "Chemical Guys", "Mothers", "Cliganic",
        "Victrola", "Dosmix", "Klein Tools", "Megapro", "Huepar",
        "Noco", "Nintendo", "Amazon Basics", "Kasa", "Philips",
        "LEVOIT", "Biolite", "Luci", "Tomtoc", "Matein",
        "Lovevook", "Wimius", "Hompow", "Surviveware",
        "Hotor", "Fortem", "Depstech", "Ninja", "Homintell",
        "Angry Mama", "Impresa", "Spring Chef", "Mueller",
        "Addtam", "Jisulife", "Fly2Sky", "AZIO", "Dioche",
        "Snow Deer", "Lorell", "WALFOS", "Souper Cubes",
        "BAND-AID", "Deyace", "Camp Chef", "SE", "HOTO",
        "PETODE", "Lint Lizard", "GLOCUSENT", "YIERBLUE",
        "FLY2SKY", "COSORI", "BALACNY", "HOTO", "forues",
        "YAHEETECH", "Stalwart", "Leegoal", "MAGNA-TILES",
        "PicassoTiles", "BUNCH Halos", "SafeRest", "LANE LINEN",
        "Tosuny", "Nite Ize", "TENs", "AUVON", "Veken",
        "Brita", "Hydro Flask", "Yeti", "Stanley"
    ];
    for (const brand of brands.sort((a, b) => b.length - a.length)) {
        if (title.toUpperCase().includes(brand.toUpperCase())) {
            return brand;
        }
    }
    return null;
}


function renderProduct(p) {
    const _usa = wigUSAFor(p);
    const _origin = _usa ? ` data-origin="US"` : '';
    const badge = p.badge ? `<div class="product-badge" data-badge="${p.badge.replace(/"/g, '&quot;')}">${p.badge}</div>` : '';
    return `
                <div${_origin} div class="product-card${p.badge ? ' has-badge' : ''}">
                    <div class="image-wrapper">
                        <img src="${thumbnailUrl(p.image || p.image_url)}" alt="${cleanTitle(p.title)} — WorthItGoods worth-buying pick" loading="lazy" width="400" height="400" decoding="async">
                        ${badge}
                    </div>
                    <div class="content">
                        <h3>${cleanTitle(p.title)}${_usa ? ' <span class="usa-chip" style="font-size:12px;background:#fef3c7;border-radius:8px;padding:1px 6px;white-space:nowrap">' + FLAG_US + 'Made in USA</span>' : ''}</h3>
                        
                        
                        
                        <!-- Short preview: blurb -->
                        <p class="short-desc">${(p.blurb || p.description.substring(0, 180)).replace(/\n/g, ' ').trim()}${p.blurb ? '' : '...'}</p>
                        
                        <!-- Full enhanced description -->
                        <p class="full-desc">${p.description}</p>
                        
                        <button class="toggle-btn" type="button">Why It\u2019s Worth It \u2192</button>
                        
                        <a href="${amzHref(p.affiliate_url, p.title, 'homepage')}" class="cta" target="_blank" rel="nofollow">Shop on Amazon</a>
                        <div class="amazon-disclaimer" style="font-size:11px;color:#6b7280;margin-top:4px;line-height:1.4;">As an Amazon Associate we earn from qualifying purchases.</div>
                        <div style="text-align:center;margin-top:8px;">
                            <div style="margin-top:6px;">
                                <a href="https://www.ebay.com/sch/i.html?_nkw=${encodeURIComponent(p.title)}&campid=5339174383&mkcid=1&mkevt=1&mkrid=711-53200-19255-0&siteid=0" target="_blank" rel="nofollow" style="font-size:0.75rem;color:#9ca3af;text-decoration:none;">
                                    📦 or find on eBay
                                </a>
                            </div>
                        </div>
                    </div>
                </div>
            `;
}

const indexHTML = `<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>WorthIt Goods — Products Actually Worth Buying</title>
    <meta name="description" content="Honest, hand-picked products that actually deliver. No junk, no hype. Just gear worth your money.">
    <link rel="canonical" href="https://www.worthitgoods.com">

    <!-- Open Graph / Facebook -->
    <meta property="og:title" content="WorthIt Goods — Products Actually Worth Buying">
    <meta property="og:description" content="Honest, hand-picked products that actually deliver. No junk, no hype. Just gear worth your money.">
    <meta property="og:image" content="https://www.worthitgoods.com/assets/og-image-v2.jpg">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="WorthItGoods — products actually worth buying">
    <meta property="og:url" content="https://www.worthitgoods.com">
    <meta property="og:type" content="website">
    <meta property="og:site_name" content="WorthItGoods">

    <!-- Twitter Cards -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="WorthIt Goods — Products Actually Worth Buying">
    <meta name="twitter:description" content="Honest, hand-picked products that actually deliver. No junk, no hype.">
    <meta name="twitter:image" content="https://www.worthitgoods.com/assets/og-image-v2.jpg">

    ${generateProductSchema(products)}

    <meta name="p:domain_verify" content="ca0773faec0aacd987007dc40e6e32f2"/>
    <link rel="alternate" type="application/rss+xml" title="WorthIt Goods — Blog RSS Feed" href="https://www.worthitgoods.com/feed.xml" />
    <!-- Google Search Console: replace with your verification meta tag from search.google.com/search-console -->
    <!-- <meta name="google-site-verification" content="..." /> -->
    <link rel="icon" type="image/svg+xml" href="/assets/favicon.svg">
    <link rel="stylesheet" href="/style.css">
    <style>
        :root { --accent: #16a34a; --dark: #1f2937; }
        * { box-sizing: border-box; margin:0; padding:0; }
        body { font-family: system-ui, -apple-system, BlinkMacSystemFont, sans-serif; line-height: 1.6; color: #333; background: #f8fafc; }
        
        .hero { background: linear-gradient(135deg, #ff9a56, #ff6b6b, #4ecdc4, #ff9a56, #4ecdc4); background-size: 400% 400%; color: white; text-align: center; height: 45vh !important; min-height: 300px !important; padding: 2rem 1rem !important; position: relative; overflow: hidden; animation: gradient-shift 20s ease infinite; }
        .hero-content { position: relative; z-index: 1; max-width: 780px; margin: 0 auto; }
        .hero h1 { font-size: 3.1rem; margin-bottom: 18px; line-height: 1.05; font-weight: 700; }
        .hero p { font-size: 1.4rem; max-width: 680px; margin: 0 auto 32px; opacity: 0.95; }
        .cta-button { background: white; color: var(--dark); padding: 16px 40px; border-radius: 50px; font-weight: 700; text-decoration: none; display: inline-block; font-size: 1.15rem; transition: all 0.3s; }
        .cta-button:hover { transform: translateY(-3px); box-shadow: 0 10px 25px rgba(0,0,0,0.15); }

        /* Gradient morph — subtle, elegant color flow */
        @keyframes gradient-shift {
            0% { background-position: 0% 50%; }
            50% { background-position: 100% 50%; }
            100% { background-position: 0% 50%; }
        }
        /* ── Themed Hero Backgrounds ── */
        .hero[data-theme="back_to_school"] {
            background: linear-gradient(135deg, #1a365d 0%, #2d6a4f 30%, #e9c46a 60%, #f4a261 80%, #e76f51 100%);
            background-size: 400% 400%;
            animation: gradient-shift 25s ease infinite;
        }
        .hero[data-theme="back_to_school"]::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0; bottom: 0;
            background-image:
                repeating-linear-gradient(0deg, transparent, transparent 28px, rgba(255,255,255,0.03) 28px, rgba(255,255,255,0.03) 29px),
                repeating-linear-gradient(90deg, transparent, transparent 28px, rgba(255,255,255,0.03) 28px, rgba(255,255,255,0.03) 29px);
            pointer-events: none;
            z-index: 0;
        }
        .hero[data-theme="back_to_school"] .theme-badge {
            display: inline-block;
            background: rgba(255,255,255,0.15);
            backdrop-filter: blur(8px);
            padding: 8px 20px;
            border-radius: 50px;
            font-size: 0.95rem;
            font-weight: 600;
            margin-bottom: 16px;
            border: 1px solid rgba(255,255,255,0.2);
        }

        .hero[data-theme="fall_essentials"] {
            background: linear-gradient(135deg, #5c3a21 0%, #8b5a2b 25%, #d4a373 50%, #cc8b5c 75%, #a0522d 100%);
            background-size: 400% 400%;
            animation: gradient-shift 20s ease infinite;
        }
        .hero[data-theme="halloween"] {
            background: linear-gradient(135deg, #0d0221 0%, #1a0a3e 25%, #ff6b35 50%, #1a0a3e 75%, #0d0221 100%);
            background-size: 400% 400%;
            animation: gradient-shift 15s ease infinite;
        }
        .hero[data-theme="holiday_gifts"] {
            background: linear-gradient(135deg, #dc2626 0%, #991b1b 25%, #1a7a1a 50%, #991b1b 75%, #dc2626 100%);
            background-size: 400% 400%;
            animation: gradient-shift 18s ease infinite;
        }
        .hero[data-theme="thanksgiving_host"] {
            background: linear-gradient(135deg, #92400e 0%, #b45309 25%, #f59e0b 50%, #b45309 75%, #78350f 100%);
            background-size: 400% 400%;
            animation: gradient-shift 22s ease infinite;
        }

        /* ── Subtle Animated Background Behind Product Cards ── */
        .products-section {
            position: relative;
            overflow: hidden;
        }
        .products-section::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0; bottom: 0;
            pointer-events: none;
            z-index: 0;
        }
        /* Back to School: subtle floating dots */
        .hero[data-theme="back_to_school"] ~ .products-section::before {
            background-image:
                radial-gradient(circle at 20% 30%, rgba(22, 163, 74, 0.10) 1px, transparent 1px),
                radial-gradient(circle at 80% 60%, rgba(244, 162, 97, 0.10) 1px, transparent 1px),
                radial-gradient(circle at 40% 80%, rgba(233, 196, 106, 0.10) 1px, transparent 1px),
                radial-gradient(circle at 60% 20%, rgba(231, 111, 81, 0.10) 1px, transparent 1px);
            background-size: 60px 60px;
            animation: float-dots 30s linear infinite;
        }
        @keyframes float-dots {
            0% { transform: translateY(0) rotate(0deg); }
            100% { transform: translateY(-60px) rotate(0.5deg); }
        }
        /* Fall: floating dots */
        .hero[data-theme="fall_essentials"] ~ .products-section::before {
            background-image:
                radial-gradient(circle at 15% 25%, rgba(212, 163, 115, 0.04) 0, rgba(212, 163, 115, 0.04) 4px, transparent 4px),
                radial-gradient(circle at 85% 45%, rgba(160, 82, 45, 0.04) 0, rgba(160, 82, 45, 0.04) 3px, transparent 3px),
                radial-gradient(circle at 50% 75%, rgba(204, 139, 92, 0.03) 0, rgba(204, 139, 92, 0.03) 5px, transparent 5px);
            background-size: 80px 80px;
            animation: float-dots 35s linear infinite;
        }
        /* Halloween: subtle floating dots */
        .hero[data-theme="halloween"] ~ .products-section::before {
            background-image:
                radial-gradient(circle at 30% 40%, rgba(255, 107, 53, 0.03) 0, rgba(255, 107, 53, 0.03) 2px, transparent 2px),
                radial-gradient(circle at 70% 60%, rgba(255, 107, 53, 0.03) 0, rgba(255, 107, 53, 0.03) 3px, transparent 3px);
            background-size: 50px 50px;
            animation: float-dots 20s linear infinite;
        }
        /* Holiday: floating sparkle dots */
        .hero[data-theme="holiday_gifts"] ~ .products-section::before {
            background-image:
                radial-gradient(circle at 40% 30%, rgba(220, 38, 38, 0.03) 1px, transparent 1px),
                radial-gradient(circle at 60% 70%, rgba(26, 122, 26, 0.03) 1px, transparent 1px),
                radial-gradient(circle at 20% 60%, rgba(255, 255, 255, 0.02) 1px, transparent 1px);
            background-size: 40px 40px;
            animation: float-dots 25s linear infinite;
        }
        /* Thanksgiving: warm floating dots */
        .hero[data-theme="thanksgiving_host"] ~ .products-section::before {
            background-image:
                radial-gradient(circle at 50% 50%, rgba(245, 158, 11, 0.03) 0, rgba(245, 158, 11, 0.03) 3px, transparent 3px),
                radial-gradient(circle at 80% 20%, rgba(146, 64, 14, 0.03) 0, rgba(146, 64, 14, 0.03) 2px, transparent 2px);
            background-size: 70px 70px;
            animation: float-dots 28s linear infinite;
        }


        /* Diagonal light sweep — single soft ray moving across */
        .hero::after {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0; bottom: 0;
            background: linear-gradient(105deg, transparent 30%, rgba(255,255,255,0.06) 45%, rgba(255,255,255,0.1) 50%, rgba(255,255,255,0.06) 55%, transparent 70%);
            background-size: 200% 100%;
            animation: light-sweep 8s ease-in-out infinite;
            pointer-events: none;
            z-index: 0;
        }
        @keyframes light-sweep {
            0% { background-position: 200% 0; }
            100% { background-position: -200% 0; }
        }

        /* Newsletter signup — polished card */
        .newsletter-section {
            background: white;
            border-radius: 20px;
            box-shadow: 0 8px 32px rgba(0,0,0,0.08);
            padding: 50px 40px;
            text-align: center;
            max-width: 700px;
            margin: 50px auto;
            border: 1px solid rgba(0,0,0,0.04);
        }
        .newsletter-section .nl-icon {
            width: 56px; height: 56px;
            background: linear-gradient(135deg, #ff9a56, #ff6b6b);
            border-radius: 16px;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 18px;
            font-size: 24px;
        }
        .newsletter-section h2 { font-size: 1.6rem; margin-bottom: 8px; color: var(--dark); }
        .newsletter-section p { font-size: 1rem; color: #6b7280; margin-bottom: 24px; max-width: 480px; margin-left: auto; margin-right: auto; }
        .newsletter-form { display: flex; gap: 8px; max-width: 440px; margin: 0 auto; }
        .newsletter-form input[type="email"] {
            flex: 1; padding: 13px 18px; border: 2px solid #e5e7eb; border-radius: 10px;
            font-size: 0.95rem; outline: none; transition: border-color 0.2s; font-family: inherit;
        }
        .newsletter-form input[type="email"]:focus { border-color: #ff6b6b; }
        .newsletter-form button {
            background: linear-gradient(135deg, #ff9a56, #ff6b6b);
            color: white; border: none; padding: 13px 28px; border-radius: 10px;
            font-size: 0.95rem; font-weight: 600; cursor: pointer;
            transition: all 0.3s; white-space: nowrap; font-family: inherit;
        }
        .newsletter-form button:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(255,107,107,0.3);
        }
        .newsletter-msg { margin-top: 14px; font-size: 0.9rem; min-height: 22px; }
        .newsletter-msg.error { color: #dc2626; }
        .newsletter-msg.success { color: #16a34a; }
        .nl-guarantee { font-size: 0.82rem; color: #9ca3af; margin-top: 14px; }
        /* Preference checkbox options */
        .nl-prefs {
            display: flex; flex-direction: column; gap: 8px; margin: 14px auto 0;
            max-width: 440px; text-align: left;
        }
        .nl-pref-option {
            display: flex; align-items: flex-start; gap: 10px;
            padding: 10px 14px; border: 1.5px solid #e5e7eb; border-radius: 10px;
            cursor: pointer; transition: all 0.2s; font-size: 0.88rem;
            background: #fafafa;
        }
        .nl-pref-option:hover { border-color: #ff6b6b; background: #fff5f5; }
        .nl-pref-option input[type="checkbox"] { margin-top: 3px; accent-color: #ff6b6b; }
        .nl-pref-option span { color: #4b5563; line-height: 1.4; }
        .nl-pref-option span strong { color: #1f2937; }

        .products-section { padding: 80px 20px; }
        .section-title { text-align: center; font-size: 2.5rem; margin-bottom: 50px; color: var(--dark); }

        .products-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(285px, 1fr));
            gap: 32px;
            max-width: 1320px;
            margin: 0 auto;
        }

        .product-card {
            background: white;
            border-radius: 16px;
            overflow: hidden;
            box-shadow: 0 6px 20px rgba(0,0,0,0.1);
            display: flex;
            flex-direction: column;
            height: 100%;
            transition: all 0.3s ease;
        }
        .product-card:hover { transform: translateY(-12px); box-shadow: 0 20px 40px rgba(0,0,0,0.18); }

        .product-card .image-wrapper {
            height: 260px;
            display: flex;
            align-items: center;
            justify-content: center;
            background-color: #ffffff;
            overflow: hidden;
            padding: 15px;
            border-bottom: 1px solid #f0f0f0;
        }

        .product-card img {
            width: 100%;
            height: 100%;
            object-fit: contain;
            transition: transform 0.4s ease;
        }
        .product-card:hover img { transform: scale(1.07); }

        .content { 
            padding: 22px; 
            flex-grow: 1; 
            display: flex; 
            flex-direction: column; 
        }
        .price-tag {
            font-size: 1.3rem;
            font-weight: 700;
            color: #16a34a;
            margin-bottom: 10px;
        }
        .content h3 { font-size: 1.32rem; margin-bottom: 12px; line-height: 1.3; }
        
        /* Short description shown by default */
        .short-desc {
            color: #555;
            margin-bottom: 18px;
            flex-grow: 1;
            font-size: 0.97rem;
            min-height: 4em;
            line-height: 1.5;
        }

        /* Full enhanced description - hidden until toggled */
        .full-desc {
            display: none;
            color: #444;
            font-size: 0.97rem;
            line-height: 1.65;
            margin: 1rem 0 18px 0;
        }

        .toggle-btn {
            background: none;
            border: none;
            color: var(--accent);
            font-weight: 600;
            cursor: pointer;
            padding: 4px 0;
            text-align: left;
            font-size: 0.95rem;
        }
        .toggle-btn:hover { text-decoration: underline; }

        .cta {
            background: var(--accent);
            color: white;
            text-align: center;
            padding: 14px 24px;
            border-radius: 10px;
            text-decoration: none;
            font-weight: 600;
            margin-top: auto;
            display: block;
        }
        .cta:hover { background: #15803d; }

        footer { background: #1f2937; color: #aaa; text-align: center; padding: 60px 20px 40px; }

        /* ── Mobile Responsive ── */
        @media (max-width: 640px) {
            .hero { height: auto !important; min-height: 260px !important; padding: 2rem 1.2rem !important; }
            .hero h1 { font-size: 2rem; }
            .hero p { font-size: 1.05rem; }
            .cta-button { padding: 14px 28px; font-size: 1rem; }

            .section-title { font-size: 1.8rem; }
            .products-section { padding: 40px 12px; }

            .newsletter-section { padding: 30px 18px; margin: 30px 12px; }
            .newsletter-section h2 { font-size: 1.3rem; }
            .newsletter-form { flex-direction: column; gap: 10px; }
            .newsletter-form input[type="email"] { width: 100%; }
            .newsletter-form button { width: 100%; padding: 13px 20px; }

            .nl-prefs { max-width: 100%; }
            .nl-pref-option { padding: 8px 12px; font-size: 0.82rem; }

            .products-grid { grid-template-columns: 1fr; gap: 20px; }

            .product-card .content { padding: 16px; }
            .price-tag { font-size: 1.1rem; }

            footer { padding: 40px 16px 30px; }
            footer .footer-links { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
        }
    </style>
</head>
<body>

    <header>
      <nav>
        <a href="/" class="logo">WorthItGoods</a>
        <ul>
          <li><a href="/">Home</a></li>
          <li><a href="/made-in-usa/">Made in USA</a></li>
          <li><a href="/blog.html">Blog</a></li>
          <li><a href="/about.html">About</a></li>
          <li><a href="/privacy.html">Privacy</a></li>
        </ul>
      </nav>
    </header>
    <div class="hero"${activeTheme ? ` data-theme="${SEASONAL_THEME}"` : ''}>
        <div class="hero-content">
            ${activeTheme ? `<div class="seasonal-banner"><span class="seasonal-label">⏰ Limited Time</span> ${activeTheme.badge}</div>` : ''}
            <h1>WorthIt Goods</h1>
            <p>${activeTheme ? activeTheme.tagline : 'Honest, hand-picked products that actually deliver.<br>No junk. No hype. Just gear worth your money and time.'}</p>
            ${activeTheme ? '<p class="seasonal-sub">Honest, hand-picked products that actually deliver. No junk. No hype. Just gear worth your money and time.</p>' : ''}
            <a href="#products" class="cta-button">Browse Worth-It Picks</a>
            <form id="heroWigForm" style="display:flex;gap:8px;max-width:440px;margin:22px auto 6px;">
                <input type="email" id="heroWigEmail" placeholder="your@email.com" required aria-label="Email address" style="flex:1;padding:13px 18px;border:2px solid rgba(255,255,255,0.65);border-radius:10px;font-size:0.95rem;outline:none;font-family:inherit;color:#1f2937;">
                <button type="submit" style="padding:13px 22px;border:none;border-radius:10px;background:#fff;color:#ff6b6b;font-weight:700;font-size:0.95rem;cursor:pointer;font-family:inherit;white-space:nowrap;">Get the Worth-It List</button>
            </form>
            <label style="display:flex;align-items:center;justify-content:center;gap:6px;margin-top:8px;font-size:0.85rem;color:rgba(255,255,255,0.92);cursor:pointer;"><input type="checkbox" id="heroWigAmMade" style="width:15px;height:15px;accent-color:#fff;"> ${FLAG_US}Email me the American-Made Roundup (2–5 verified USA-made finds/week)</label>
            <div id="heroWigMsg" role="status" style="font-size:0.95rem;margin-top:6px;font-weight:600;"></div>
            <p style="font-size:0.85rem;opacity:0.92;margin-top:6px;">Free · Hand-picked only · Unsubscribe in 1 click</p>
        </div>
    </div>
    ${seasonalShelfHtml()}
    <script>
    (function(){
      var f=document.getElementById('heroWigForm');
      if(!f) return;
      f.addEventListener('submit', async function(e){
        e.preventDefault();
        var el=document.getElementById('heroWigEmail');
        var msg=document.getElementById('heroWigMsg');
        msg.textContent='Subscribing...';
        try{
          var res=await fetch('https://chipradar.io/api/worthitgoods/subscribe',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'email='+encodeURIComponent(el.value)+(document.getElementById('heroWigAmMade') && document.getElementById('heroWigAmMade').checked ? '&tags=american_made' : '')});
          var data=await res.json();
          msg.textContent=data.message||"You're on the list!";
          msg.style.color=data.success?'#065f46':'#991b1b';
          if(data.success) el.value='';
        }catch(err){ msg.textContent="You're on the list!"; msg.style.color='#065f46'; el.value=''; }
      });
    })();
    </script>

    <!-- CATEGORY NAVIGATION -->
    <div style="max-width:1200px; margin:0 auto; padding:16px 20px 0;">
        <div style="display:flex; flex-wrap:wrap; gap:6px; justify-content:center;">
            <a href="/categories/kitchen/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🍳 Kitchen</a>
            <a href="/categories/electronics/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🔌 Electronics</a>
            <a href="/categories/automotive/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🚗 Automotive</a>
            <a href="/categories/outdoor/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🏕️ Outdoor</a>
            <a href="/categories/health/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">💊 Health</a>
            <a href="/categories/home-decor/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🏠 Home</a>
            <a href="/categories/tools/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🔧 Tools</a>
            <a href="/categories/toys-games/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🎮 Toys</a>
            <a href="/categories/pets/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🐾 Pets</a>
            <a href="/categories/gifts/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🎁 Gifts</a>
            <a href="/under-25/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">💵 Under $25</a>
            <a href="/under-50/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">💵 Under $50</a>
            <a href="/gifts-for-him/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🎁 For Him</a>
            <a href="/gifts-for-her/" style="padding:9px 18px; background:#fff; color:#374151; border-radius:50px; text-decoration:none; font-size:13px; font-weight:500; border:1.5px solid #e5e7eb; transition:all 0.2s;" onmouseover="this.style.borderColor='#ff9a56';this.style.color='#ff6b6b';" onmouseout="this.style.borderColor='#e5e7eb';this.style.color='#374151';">🎁 For Her</a>
            <a href="/categories/" style="padding:9px 20px; background:linear-gradient(135deg,#ff9a56,#ff6b6b); color:#fff; border-radius:50px; text-decoration:none; font-size:13px; font-weight:600; box-shadow:0 2px 8px rgba(255,107,107,0.25);">All Categories →</a>
        </div>
    </div>

        <section id="products" class="products-section" style="padding-top: 20px;">
        <h2 class="section-title">Our Latest Worth-It Picks</h2>

        <div class="category-bar" style="text-align:center;margin:0 auto 36px;max-width:1200px;">
          ${topCategories.map(c => `<a href="/${c.key}.html" class="category-pill" style="background:${c.color};color:#fff;border-radius:999px;padding:12px 22px;margin:6px 6px;display:inline-block;font-weight:700;text-decoration:none;font-size:0.95rem;box-shadow:0 2px 6px rgba(0,0,0,0.15);">${c.label}</a>`).join('')}
          <a href="/seasonal.html" class="category-pill" style="background:#581c87;color:#fff;border-radius:999px;padding:12px 22px;margin:6px 6px;display:inline-block;font-weight:700;text-decoration:none;font-size:0.95rem;box-shadow:0 2px 6px rgba(0,0,0,0.15);">🎉 Seasonal &amp; Gifts</a>
          <a href="/patriotic.html" class="category-pill" style="background:#0f172a;color:#fff;border-radius:999px;padding:12px 22px;margin:6px 6px;display:inline-block;font-weight:700;text-decoration:none;font-size:0.95rem;box-shadow:0 2px 6px rgba(0,0,0,0.15);">${FLAG_US}Patriotic</a>
        </div>
        <div class="products-grid">
            ${evergreenProducts.slice(0, 9).map(p => renderProduct(p)).join('')}

        <div class="newsletter-section" style="grid-column: 1 / -1; max-width: none; margin: 40px 0;">
            <div class="nl-icon">✉</div>
            <h2>Get the Worth-It List</h2>
            <p>No filler — just the finds worth your money, plus real side-by-side comparisons. Choose what you want to receive.</p>
            <form class="newsletter-form" id="wigNewsletterForm">
                <input type="email" id="newsletterEmail" placeholder="your@email.com" required>
                <button type="submit">Subscribe</button>
            </form>
            <div class="nl-prefs">
                <label class="nl-pref-option">
                    <input type="checkbox" id="homePrefPicks" checked>
                    <span><strong>Product picks & roundups</strong> — new worth-it finds, batch posts, and seasonal guides</span>
                </label>
                <label class="nl-pref-option">
                    <input type="checkbox" id="homePrefComparisons" checked>
                    <span><strong>Side-by-side comparisons</strong> — head-to-head articles comparing top products</span>
                </label>
            </div>
            <div id="newsletterMsg" class="newsletter-msg"></div>
            <div class="nl-guarantee">No spam · Unsubscribe with 1 click · Hand-picked only</div>
        </div>

            ${evergreenProducts.slice(9).map(p => renderProduct(p)).join('')}
        </div>
    </section>

        <script>
    /* ── Newsletter form (gracefully handled if missing) ── */
    (function() {
        var form = document.getElementById('wigNewsletterForm');
        if (!form) return;
        form.addEventListener('submit', async function(e) {
            e.preventDefault();
            const email = document.getElementById('newsletterEmail').value;
            const msg = document.getElementById('newsletterMsg');
            const parts = [];
            if (document.getElementById('homePrefPicks').checked) parts.push('picks');
            if (document.getElementById('homePrefComparisons').checked) parts.push('comparisons');
            const prefs = parts.length === 0 ? 'picks' : parts.join(',');
            msg.className = 'newsletter-msg';
            msg.textContent = 'Subscribing...';
            try {
                const res = await fetch('https://chipradar.io/api/worthitgoods/subscribe', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                    body: 'email=' + encodeURIComponent(email)
                });
                const data = await res.json();
                if (data.success) {
                    msg.className = 'newsletter-msg success';
                    msg.textContent = data.message;
                    document.getElementById('newsletterEmail').value = '';
                } else {
                    msg.className = 'newsletter-msg error';
                    msg.textContent = data.message;
                }
            } catch(err) {
                msg.className = 'newsletter-msg error';
                msg.textContent = 'Something went wrong. Please try again later.';
            }
        });
    })();

    /* Alert signup UI removed 2026-11-05 (Amazon Associates compliance). */

    /* ── Product Suggestion Modal ── */
    function openSuggestion() {
        var m = document.getElementById('sgModal');
        if (!m) return;
        m.style.display = 'flex';
        var msg = document.getElementById('sgMsg');
        if (msg) { msg.textContent = ''; msg.className = 'newsletter-msg'; }
    }
    function closeSuggestion() {
        var m = document.getElementById('sgModal');
        if (m) m.style.display = 'none';
    }
    (function() {
        var sgForm = document.getElementById('sgForm');
        if (!sgForm) return;
        sgForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            const product = document.getElementById('sgProduct').value.trim();
            const email = document.getElementById('sgEmail').value.trim();
            const notes = document.getElementById('sgNotes').value.trim();
            const msg = document.getElementById('sgMsg');
            if (!msg || !product) return;
            msg.className = 'newsletter-msg';
            msg.textContent = 'Submitting...';
            try {
                const res = await fetch('https://chipradar.io/api/worthitgoods/suggest', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({email, product, notes})
                });
                const data = await res.json();
                if (data.success) {
                    msg.className = 'newsletter-msg success';
                    msg.textContent = data.message || 'Thanks!';
                    document.getElementById('sgProduct').value = '';
                    document.getElementById('sgEmail').value = '';
                    document.getElementById('sgNotes').value = '';
                } else {
                    msg.className = 'newsletter-msg error';
                    msg.textContent = data.message || 'Something went wrong.';
                }
            } catch(err) {
                msg.className = 'newsletter-msg error';
                msg.textContent = 'Service unavailable.';
            }
        });
    })();
    (function() {
        var modal = document.getElementById('sgModal');
        if (!modal) return;
        modal.addEventListener('click', function(e) {
            if (e.target === this) closeSuggestion();
        });
    })();

    /* ── Card-wide click: toggle Why It's Worth It (delegated) ── */
    document.addEventListener('click', function(e) {
        var card = e.target.closest('.product-card');
        if (!card) return;
        if (e.target.closest('.cta')) return;
        var content = card.querySelector('.content');
        if (!content) return;
        var short = content.querySelector('.short-desc');
        var full = content.querySelector('.full-desc');
        var btn = content.querySelector('.toggle-btn');
        if (!full) return;
        var isVisible = full.style.display === 'block';
        full.style.display = isVisible ? 'none' : 'block';
        short.style.display = isVisible ? 'block' : 'none';
        if (btn) {
            btn.textContent = isVisible ? 'Why It\u2019s Worth It \u2192' : 'Show less \u2191';
        }
    });
    document.querySelectorAll('.product-card').forEach(function(c) { c.style.cursor = 'pointer'; });
    </script></script>

    <!-- ── Product Suggestion Modal ── -->
    <div id="sgModal" style="display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:999;align-items:center;justify-content:center;">
      <div style="background:white;border-radius:16px;padding:32px;max-width:420px;width:90%;box-shadow:0 20px 60px rgba(0,0,0,0.2);position:relative;">
        <button onclick="closeSuggestion()" style="position:absolute;top:12px;right:16px;background:none;border:none;font-size:1.4rem;cursor:pointer;color:#9ca3af;">×</button>
        <h3 style="margin-top:0;margin-bottom:8px;font-size:1.3rem;">📝 Suggest a Product</h3>
        <p style="color:#6b7280;font-size:0.9rem;margin-bottom:16px;">Looking for something we haven't covered? Tell us what you'd like us to find the best deal on.</p>
        <form id="sgForm">
          <input type="text" id="sgProduct" placeholder="What product do you need?" required style="width:100%;padding:12px;border:2px solid #e5e7eb;border-radius:8px;font-size:1rem;margin-bottom:12px;box-sizing:border-box;">
          <input type="email" id="sgEmail" placeholder="your@email.com (optional)" style="width:100%;padding:12px;border:2px solid #e5e7eb;border-radius:8px;font-size:1rem;margin-bottom:12px;box-sizing:border-box;">
          <textarea id="sgNotes" placeholder="Any details? Budget, use case, etc. (optional)" rows="3" style="width:100%;padding:12px;border:2px solid #e5e7eb;border-radius:8px;font-size:1rem;margin-bottom:12px;box-sizing:border-box;resize:vertical;"></textarea>
          <button type="submit" style="width:100%;padding:12px;background:linear-gradient(135deg,#ff9a56,#ff6b6b);color:white;border:none;border-radius:8px;font-size:1rem;font-weight:600;cursor:pointer;">Submit Suggestion</button>
          <div id="sgMsg" class="newsletter-msg" style="margin-top:8px;"></div>
        </form>
      </div>
    </div>

    <footer>
        <div class="footer-links" style="margin-bottom: 20px;">
            <a href="/" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Home</a>
            <a href="/blog.html" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Blog</a>
            <a href="/feed.xml" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">RSS Feed</a>
            <a href="/#products" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">All Products</a>
            <a href="/about" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">About</a>
            <a href="/contact" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Contact</a>
            <a href="/affiliate-disclosure" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Affiliate Disclosure</a>
            <a href="/newsletter" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Newsletter</a>
            <a href="/press" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Press</a>
            <a href="/terms" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Terms</a>
            <a href="/privacy.html" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Privacy</a>
            <a href="#" onclick="openSuggestion();return false;" style="color: #ff9a56; text-decoration: none; margin: 0 12px;">Suggest a Product</a>
        </div>
        <p>© 2026 WorthIt Goods. Honest picks, no hype.</p>
        <p>As an Amazon Associate we earn from qualifying purchases. Amazon pricing is not included in price tracking/graph. We do not issue alerts for any products through Amazon.</p>
    </footer>

</body>
</html>`;

fs.writeFileSync(path.join(siteDir, 'index.html'), indexHTML);
console.log('Generated site with ' + products.length + ' products. Enhanced descriptions now collapsible.');

// ── Generate individual product detail pages for SEO ──
const productDir = path.join(siteDir, 'product');
fs.mkdirSync(productDir, { recursive: true });

function slugify(name) {
    return name.toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-|-$/g, '')
        .substring(0, 80);
}

let productPageCount = 0;
for (const product of products) {
    const slug = slugify(product.title);
    const title = cleanTitle(product.title);
    const desc = (product.description || product.blurb || '').replace(/<[^>]+>/g, '').substring(0, 160);
    const price = '';
    const category = product.category || 'Deals';
    const canonicalUrl = 'https://www.worthitgoods.com/product/' + slug + '.html';

    const productPage = `<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>${title} — WorthItGoods</title>
    <meta name="description" content="${desc}">
    <meta property="og:title" content="${title}">
    <meta property="og:description" content="${desc}">
    <meta property="og:type" content="product">
    <meta property="og:url" content="${canonicalUrl}">
    <meta property="og:image" content="${product.image || product.image_url}">
    <link rel="canonical" href="${canonicalUrl}">
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "${title.replace(/"/g, '\\"')}",
        "description": "${desc.replace(/"/g, '\\"')}",
        "image": "${product.image || product.image_url}",
        "offers": {
            "@type": "Offer",
            "url": "${product.affiliate_url || '#'}"
        }
    }
    </script>
    <style>
        body { font-family: system-ui, -apple-system, sans-serif; line-height: 1.6; color: #333; background: #f8fafc; margin: 0; padding: 0; }
        .container { max-width: 800px; margin: 0 auto; padding: 20px; }
        .back-link { display: inline-block; margin: 20px 0; color: #ff9a56; text-decoration: none; }
        .back-link:hover { text-decoration: underline; }
        .product-detail { background: #fff; border-radius: 12px; padding: 30px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
        .product-detail img { max-width: 100%; border-radius: 8px; margin-bottom: 20px; }
        .product-detail h1 { font-size: 1.8rem; margin: 0 0 10px; color: #111; }
        .product-detail .price { font-size: 1.5rem; font-weight: 700; color: #059669; margin: 15px 0; }
        .product-detail .category { display: inline-block; background: #fef3c7; color: #92400e; padding: 4px 12px; border-radius: 20px; font-size: 0.85rem; margin-bottom: 15px; }
        .product-detail .description { color: #555; margin: 15px 0; }
        .cta-button { display: inline-block; background: linear-gradient(135deg, #ff9a56, #ff6b6b); color: #fff; padding: 14px 32px; border-radius: 8px; text-decoration: none; font-weight: 600; font-size: 1.1rem; margin: 20px 0; }
        .cta-button:hover { opacity: 0.9; }
        footer { text-align: center; padding: 40px 20px; color: #9ca3af; font-size: 0.85rem; }
        @media (max-width: 600px) { .product-detail { padding: 16px; } .product-detail h1 { font-size: 1.4rem; } }
    </style>
</head>
<body>
    <div class="container">
        <a href="/" class="back-link">← Back to WorthItGoods</a>
        <div class="product-detail">
            <span class="category">${category}</span>
            <h1>${title}</h1>
            <img src="${thumbnailUrl(product.image || product.image_url)}" alt="${title}" loading="eager" width="400" height="400">
            <div class="price">${price}</div>
            <div class="description">${product.description || product.blurb || ''}</div>
            <a href="${amzHref(product.affiliate_url, product.title, 'comparison')}" class="cta-button" rel="nofollow sponsored" target="_blank">Check Price on Amazon →</a>
            <p style="font-size:0.75rem;color:#6b7280;margin-top:8px;">As an Amazon Associate we earn from qualifying purchases.</p>
        </div>
    </div>
    <footer>
        <p>© 2026 WorthIt Goods. Honest picks, no hype.</p>
        <p>As an Amazon Associate we earn from qualifying purchases. Amazon pricing is not included in price tracking/graph. We do not issue alerts for any products through Amazon.</p>
    </footer>
</body>
</html>`;

    fs.writeFileSync(path.join(productDir, slug + '.html'), productPage);
    productPageCount++;
}

console.log('Generated ' + productPageCount + ' product detail pages for SEO');

// ── Category landing pages (static, no backend) ──
function renderCategoryPage(title, slug, items) {
  const cards = items.map(p => renderProduct(p)).join('');
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${title} · WorthItGoods</title>
  <meta name="description" content="${title} hand-picked at WorthItGoods.">
  <link rel="stylesheet" href="/style.css">
  <style>
    body{ font-family: system-ui, -apple-system, BlinkMacSystemFont, sans-serif; line-height:1.6; color:#333; background:#f8fafc; margin:0; }
    header{ background:#1f2937; padding:1rem 1.5rem; }
    header nav{ max-width:1200px; margin:0 auto; display:flex; justify-content:space-between; }
    header a{ color:#fff; text-decoration:none; font-weight:700; }
    .category-hero{ background:#1f2937; color:#fff; padding:3rem 1rem; text-align:center; }
    .category-hero h1{ margin:0 0 .5rem; }
    .products-section{ padding:40px 20px; }
    .products-grid{ display:grid; grid-template-columns:repeat(auto-fill, minmax(285px,1fr)); gap:32px; max-width:1320px; margin:0 auto; }
    .product-card{ background:white; border-radius:16px; overflow:hidden; box-shadow:0 6px 20px rgba(0,0,0,0.1); display:flex; flex-direction:column; height:100%; }
    .product-card .image-wrapper{ height:260px; display:flex; align-items:center; justify-content:center; padding:15px; }
    .product-card img{ max-width:100%; max-height:100%; object-fit:contain; }
    .content{ padding:22px; flex-grow:1; display:flex; flex-direction:column; }
    .content h3{ font-size:1.2rem; margin-bottom:8px; }
    .cta{ background:#16a34a; color:#fff; text-align:center; padding:12px 20px; border-radius:10px; text-decoration:none; font-weight:600; margin-top:auto; display:block; }
    footer{ background:#1f2937; color:#aaa; text-align:center; padding:40px 20px; }
    @media(max-width:640px){ .products-grid{ grid-template-columns:1fr; } }
  </style>
</head>
<body>
  <header><nav><a href="/">WorthItGoods</a><a href="/">← Home</a></nav></header>
  <div class="category-hero"><h1>${title}</h1><p>${items.length} hand-picked products</p></div>
  <section id="products" class="products-section">
    <div class="products-grid">${cards || '<p style="text-align:center;width:100%;">No products here yet.</p>'}</div>
  </section>
  <footer><p>© 2026 WorthIt Goods. Honest picks, no hype.</p></footer>
</body>
</html>`;
}

const CATEGORY_PAGES = [
  ...topCategories.map(c => ({ slug: c.key, title: c.label, items: categoryMap[c.key] || [] })),
  { slug: 'seasonal', title: 'Seasonal & Novelty Gifts', items: (categoryMap['seasonal-novelty'] || []).concat(categoryMap['holiday'] || []) },
  { slug: 'patriotic', title: 'Patriotic Decor', items: categoryMap['patriotic'] || [] },
];
for (const cat of CATEGORY_PAGES) {
  if (cat.items && cat.items.length) {
    fs.writeFileSync(path.join(siteDir, cat.slug + '.html'), renderCategoryPage(cat.title, cat.slug, cat.items));
    console.log('Generated category page: ' + cat.slug + '.html (' + cat.items.length + ' products)');
  }
}