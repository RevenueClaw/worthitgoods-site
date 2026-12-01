const fs = require('fs');
const path = require('path');

const blogDir = 'blog';
const siteBlogDir = '_site/blog';

if (!fs.existsSync(blogDir)) fs.mkdirSync(blogDir, { recursive: true });
if (!fs.existsSync(siteBlogDir)) fs.mkdirSync(siteBlogDir, { recursive: true });

// Load products from sample_products.json for category-based blogs
const products = JSON.parse(fs.readFileSync('data/sample_products.json', 'utf8'));

// Load individual batch files for batch-specific blogs
const batch10Prods = JSON.parse(fs.readFileSync('data/new_batch12.json', 'utf8'));
const batch12Prods = JSON.parse(fs.readFileSync('data/new_batch12.json', 'utf8'));
const batch13Prods = JSON.parse(fs.readFileSync('data/new_batch15.json', 'utf8'));
const batch14Prods = JSON.parse(fs.readFileSync('data/new_batch14_readd.json', 'utf8'));

// 2026-12-01: word-boundary-safe clip (no mid-word truncation) + banned-copy scrub.
function clipW(s, n) {
  s = String(s || '');
  if (s.length <= n) return s;
  const cut = s.slice(0, n);
  const sp = cut.lastIndexOf(' ');
  return (sp > 20 ? cut.slice(0, sp) : cut) + '...';
}

// Layer-6 (2026-12-01): ownership verdict notes + tracked /go/asin rail + summary matrix
let DUR_NOTES = {};
try { DUR_NOTES = JSON.parse(fs.readFileSync('data/durability_notes.json', 'utf8')); } catch (e) {}
function asinOf(u) { const m = String(u || '').match(/\/dp\/([A-Z0-9]{10})/); return m ? m[1] : ''; }
function goUrl(u) { const a = asinOf(u); return a ? '/go/asin/' + a : u; }
function escA(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function verdictHtml(p) {
  const d = DUR_NOTES[asinOf(p.affurl)] || {};
  if (!d.lifespan && !d.wears) return '';
  return `<div class="verdict-box"><h4>Durability &amp; Ownership Verdict</h4><p><strong>Expected lifespan:</strong> ${escA(d.lifespan || 'Depends on use \u2014 see the listing.')}</p><p><strong>What wears out first:</strong> ${escA(d.wears || 'Check recent reviews.')}</p><p><strong>Repairability / warranty:</strong> ${escA(d.repair || 'Confirm warranty terms on the live listing.')}</p></div>`;
}
function matrixHtml(list) {
  if (!list || list.length < 4) return '';
  const rows = list.map((p, i) => `<tr><td><a href="#pick-${i + 1}">${clipW(p.name, 58)}</a></td><td>${clipW(p.bestFor || 'Everyday use', 60)}</td><td><a class="matrix-cta" href="${goUrl(p.affurl)}" rel="nofollow sponsored" target="_blank">See it \u2192</a></td></tr>`).join('');
  return `<div class="pick-matrix"><h2>\u26A1 At a Glance</h2><table><tr><th>Pick</th><th>Best For</th><th>Action</th></tr>${rows}</table></div>`;
}
function usaCallout(slug) {
  return /(kitchen|outdoor|survival|tools|hardware|pocket|edc|trail)/.test(String(slug || ''))
    ? `<div class="usa-callout"><h4>\uD83C\uDDFA\uD83C\uDDF8 Built in the USA Alternative</h4><p>Want this category sourced from American factories? Browse our <a href="/made-in-usa/">Made-in-USA collection</a> \u2014 verified origins, no hype \u2014 and get 2\u20135 new verified finds in the <a href="/newsletter.html">weekly American-Made Roundup</a>.</p></div>`
    : '';
}

const categorizeProduct = (title, blurb, desc) => {
  const text = (title + ' ' + (blurb || '') + ' ' + (desc || '')).toLowerCase();
  const t = title.toLowerCase();
  
  // KITCHEN items - strong kitchen indicators OR kitchen tool patterns in title
  if (t.match(/\b(measur|spatula|salt\s+cellar|zest|grater|jar|utensil|tallow|cookie\s+jar|dish\s+towel)\b/) ||
      (text.match(/\b(kitchen|pantry|cook|chef|bake|measuring|spatula|grater|zester)\b/i) && 
       !text.match(/soap|watch|darth|govee|tool\s+bag|keychain|car|emergency|outdoor|survival/))) return 'kitchen';
  
  // TECH FITNESS - watches, fitness trackers
  if (text.match(/\b(watch|smartwatch|fitness|running|garmin|apple\s+watch|forerunner)\b/i) && 
      !text.match(/\b(cable|charger|backpack|lamp|emergency|tool|survival|socket)\b/i)) return 'techfitness';
  
  // OUTDOOR/SURVIVAL - camping, survival gear
  if (['multitool', 'emergency kit', 'survival kit', 'survival', 'army knife', 'swiss army', 'cooler', 'flashlight', 'spotlight'].some(kw => t.includes(kw)) || 
      (text.match(/\b(survival|cooler|flashlight|spotlight|emergency kit)\b/i) && 
       !text.match(/car|socket|borescope|kitchen|home|fitness|watch|running/))) return 'outdoorsurvival';
  
  // HOME GIFTS - decorative, keepsakes, mugs, games (but exclude kitchen car outdoor)
  if (text.match(/\b(coaster|chess|vase|journal|lamp|holder|decor|plush|crochet|blanket|mug|wine\s+glass|stemless|sunglasses|darth|vader|game|controller|geek|ethernet|cable|pi)\b/i) && 
      !text.match(/kitchen|car|emergency|tool|watch|survival|outdoor|socket/)) return 'homegifts';
  if (text.match(/\b(watch|smartwatch|fitness|running|garmin|apple\s+watch|forerunner)\b/i) && 
     !text.match(/\b(cable|charger|backpack|lamp|light\s+neck|emergency|tool|survival|borescope|socket)\b/)) return 'techfitness';
  if (['multitool', 'emergency kit', 'survival kit', 'survival', 'army knife', 'swiss army', 'cooler', 'tinker', '14-in-1', 'flashlight', 'spotlight'].some(kw => text.includes(kw)) && 
     !text.match(/car|socket|borescope|kitchen|home|fitness|watch|smartwatch|running|garmin|apple\s+watch|forerunner/)) return 'outdoorsurvival';
  return 'general';
};

const parseProductDetails = (p) => {
  const desc = p.description || '';
  let why = `Practical upgrade solving real problems with durability and value.`;
  let pros = `High quality, reliable performance.`;
  let cons = `Minor limitations in niche uses.`;
  let bestFor = `Everyday users and enthusiasts.`;
  let short = clipW(p.blurb || p.description || p.title, 80);
  let vs = `Better than typical alternatives in function and longevity.`;

  const whyMatch = desc.match(/Why It's Worth It[:\s]*([\s\S]*?)(?=Pros:|Cons:|Best for|\[Blurb|$)/i);
  if (whyMatch) why = whyMatch[1].trim().replace(/^:\s*/, '');

  const prosMatch = desc.match(/Pros[:\s]*([\s\S]*?)(?=Cons:|Best for|\[Blurb|$)/i);
  if (prosMatch) pros = prosMatch[1].trim();

  const consMatch = desc.match(/Cons[:\s]*([\s\S]*?)(?=Best for|\[Blurb|$)/i);
  if (consMatch) cons = consMatch[1].trim();

  const bestMatch = desc.match(/Best for[:\s]*([\s\S]*?)(?=\.|\[Blurb|$)/i);
  if (bestMatch) bestFor = bestMatch[1].trim();

  if (p.blurb) short = clipW(p.blurb, 100);

  return {
    name: p.title,
    short: short,
    why: why,
    pros: pros,
    cons: cons,
    bestFor: bestFor,
    vs: vs,
    image: p.image || '',
    affurl: p.affiliate_url || '/#products'
  };
};

const parseBatchProduct = (p) => {
  return {
    name: p.title,
    short: clipW(p.blurb || p.description || p.title, 100),
    why: p.description || 'Practical upgrade solving real problems with durability and value.',
    pros: 'Key strengths: durable build, versatile use.',
    cons: 'Potential drawbacks: size/weight, niche fit.',
    bestFor: p.category ? `Ideal for ${p.category} enthusiasts.` : 'Everyday users and enthusiasts.',
    vs: 'Beats budget options in quality, features, longevity.',
    image: p.image || '',
    affurl: p.affiliate_url || '/#products'
  };
};

const categoryBlogs = [

  { slug: '2026-05-08-summer-gear-and-upgrades', title: 'Summer Gear Refresh: Fast Chargers, Mess-Free Fun & Kitchen Wins', heroSubtitle: 'Fresh drops from kinetic sand toys to GaN chargers — gear that earns its spot.', category: 'batch14', desc: 'Kinetic Sand toys, emergency kits, GaN chargers, blenders, wood docks, duffels, freezer cubes, Pi cases.', introPara1: "Toys to tech, kitchen to makers.", introPara2: "Fresh vetted variety.", introPara3: "Grab these gems." },
  { slug: '2026-04-30-tools-toys-and-treats', title: 'Tools, Toys & Treats: Quirky Finds Worth a Look', heroSubtitle: 'Curated finds: tools, toys, and treats sorted by actual usefulness.', category: 'batch13', desc: 'Flashlights, screwdrivers, squishy toys, slushie machines, Pi cases.', introPara1: "Quirky car/party/kitchen upgrades.", introPara2: "Instant fixes, laughs, clean.", introPara3: "Latest gems." },
  { slug: '2026-04-29-party-trail-everyday-picks', title: 'Party & Trail Essentials: Summer Picks Worth Grabbing', heroSubtitle: 'Smart picks for parties, trails, and everyday life — vetted and ready.', category: 'batch12', desc: 'Wine glasses, coolers, coasters, sunglasses, zesters, and fresh kitchen/home arrivals.', introPara1: "Fun/utility mix from recent drops.", introPara2: "Party prep, geek tables, trails.", introPara3: "Solid starters." },
  { slug: '2026-04-29-best-kitchen-tools', title: 'Best Kitchen Tools Worth Buying in 2026', heroSubtitle: 'Durable, well-designed tools that make cooking less frustrating and more enjoyable.', category: 'kitchen', desc: 'Curated kitchen essentials for prep, storage, cleaning.', introPara1: "Frustrated by flimsy tools? Durable standouts here.", introPara2: "Ergonomic, easy-clean, chef-approved.", introPara3: "Transform your kitchen." },
  { slug: '2026-04-29-top-gifts-home', title: 'Top Home Gifts Worth Buying in 2026', heroSubtitle: "Thoughtful gifts that blend style with utility—something they'll actually use.", category: 'homegifts', desc: 'Decorative keepsakes, coasters, and home joys.', introPara1: "Gifts blending beauty and utility.", introPara2: "Handcrafted, practical picks.", introPara3: "Perfect for gifting." },
  { slug: '2026-04-29-tech-fitness-gear', title: 'Top Tech Fitness Gear in 2026', heroSubtitle: 'Smart wearables and gadgets that track progress without draining your wallet.', category: 'techfitness', desc: 'Wearables, lights, organizers—no subs.', introPara1: "Tech for data and motivation.", introPara2: "Long battery, intuitive.", introPara3: "Upgrade routine." },
  { slug: '2026-04-29-outdoor-survival-essentials', title: 'Outdoor Survival Essentials 2026', heroSubtitle: 'Reliable gear for trails, campsites, and the unexpected—built to last.', category: 'outdoorsurvival', desc: 'Multitools, kits, coolers for trails.', introPara1: "Light, reliable outdoor gear.", introPara2: "EDC and emergency ready.", introPara3: "Gear up." }
];

categoryBlogs.forEach(blog => {
  let catProds = [];
  let featuredImage = '';
  let advice = '';

  if (blog.category === 'batch14') {
    catProds = batch14Prods.map(parseBatchProduct);
    advice = `What's inside: Kinetic Sand for kid creativity, Emergency kit for mishap prep, 100W GaN Charger for multi-device power, Ninja BlendPro for kitchen power, Wood Dock for desk org, UA Duffle for gym hauls, Souper Cubes for meal prep, GeeekPi Case for Pi projects. Playful to pro; mess-free, portable, durable.`;
  } else if (blog.category === 'batch13') {
    catProds = batch13Prods.slice(0, 5).map(parseBatchProduct);
    advice = `What's inside: Rechargeable Spotlight for outdoor adventures, Klein Tools Screwdriver for DIY, Squishy Toys for stress relief, Ninja SLUSHi for frozen treats, RETROFLAG Pi Case for retro gaming. Versatile fun/practical; compact, rechargeable.`;
  } else if (blog.category === 'batch12' || blog.category === 'batch10') {
    catProds = batch12Prods.map(parseBatchProduct);
    advice = `What's inside: Funny Stemless Wine Glass for parties, Coleman Cooler for trails, PCB Circuit Coasters for tech tables, Heat Wave Sunglasses for style, Deiss PRO Zester for chefs. Fun/utility mix; store dry, dishwasher safe.`;
  } else {
    // Category-based blogs - skip Father's Day products (0-14) and batch products (15-37) without proper categories
    catProds = products
      .slice(38)
      .map(p => ({...p, cat: categorizeProduct(p.title, p.blurb, p.description) }))
      .filter(p => p.cat === blog.category)
      .slice(0, 6)
      .map(parseProductDetails);
    
    if (blog.category === 'techfitness') {
      advice = `Kick off with the Apple Watch Series 9 for heart rate, steps, sleep, and notifications without subscriptions. Runners, grab the Garmin Forerunner 265 for precise GPS tracking. Match your phone OS, verify 24+ hour battery, ensure comfy fit.`;
    } else if (blog.category === 'outdoorsurvival') {
      advice = `Start with the Coleman Snap N Go Cooler for collapsible storage on trips. Add the Victorinox Tinker Swiss Army Knife for precise cutting and the 14-in-1 Survival Kit for fire/shelter basics. Prioritize lightweight, rust-resistant gear.`;
    } else if (blog.category === 'kitchen') {
      advice = `Start with the Angled Measuring Cup Set for precise baking. Add the Splatypus Jar Spatula to get every last bit from jars. The Radicaln Marble Salt Cellar adds elegance. Glass Cookie Jars keep pantry items fresh. Look for ergonomic handles and dishwasher-safe materials.`;
    } else if (blog.category === 'homegifts') {
      advice = `Start with PCB Circuit Board Coasters for a geeky touch. The Govee RGBIC Smart Table Lamp adds ambiance. Star Wars fans will love the Darth Vader Phone Holder. Look for gifts that blend beauty and utility—handcrafted, practical picks.`;
    } else {
      advice = `Start with ${catProds[0]?.name.split(' ')[0] || 'featured picks'} for core needs; add others for depth.`;
    }
  }

  if (catProds.length === 0) {
    console.log(`Skipping ${blog.slug}: no ${blog.category} products`);
    return;
  }
  
  featuredImage = catProds[0]?.image || '';
  const conclusion = `There you have it – ${catProds.length} no-nonsense standouts that punch above their weight. We've filtered the hype for real-world winners. Dive into the full product grid for more!`;
  const intro = `<p>${blog.introPara1}</p><p>${blog.introPara2}</p>${blog.introPara3 ? `<p>${blog.introPara3}</p>` : ''}`;

  let content = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>${blog.title} - WorthIt Goods</title>
<link rel="canonical" href="https://www.worthitgoods.com/blog/${blog.slug}.html">
<meta property="og:title" content="${blog.title}">
<meta property="og:description" content="${blog.desc}">
<meta property="og:image" content="${featuredImage || 'https://www.worthitgoods.com/assets/og-image.jpg'}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:url" content="https://www.worthitgoods.com/blog/${blog.slug}.html">
<meta property="og:type" content="article">
<meta property="og:site_name" content="WorthItGoods">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${blog.title}">
<meta name="twitter:description" content="${blog.desc}">
<meta name="twitter:image" content="${featuredImage || 'https://www.worthitgoods.com/assets/og-image.jpg'}">
<meta name="description" content="${blog.desc}">
<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg">
<link rel="stylesheet" href="/style.css">
    <style>
        /* ── Mobile Responsive for Blog Posts ── */
        @media (max-width: 640px) {
.pick-matrix { max-width:650px;margin:0 auto 2rem;overflow-x:auto }
.pick-matrix h2 { font-size:1.3rem;margin:0 0 .6rem }
.pick-matrix table { width:100%;border-collapse:collapse;font-size:.9rem;background:#fff;border:1px solid #e5e7eb;border-radius:10px }
.pick-matrix th { background:#f8f9fa;text-align:left;padding:.5rem .7rem;color:#374151 }
.pick-matrix td { padding:.5rem .7rem;border-top:1px solid #f0f0f0 }
.pick-matrix a { color:#16a34a;text-decoration:none;font-weight:600 }
.matrix-cta { color:#ff6b35!important }
.verdict-box { margin:.7rem 0;background:#f8fafc;border-left:4px solid #ff6b35;border-radius:0 10px 10px 0;padding:.65rem .9rem }
.verdict-box h4 { margin:0 0 .3rem;font-size:.95rem }
.verdict-box p { margin:.15rem 0;font-size:.85rem;line-height:1.5;color:#374151 }
.usa-callout { max-width:720px;margin:2rem auto;border:1px solid #d1fae5;background:#f0fdf4;border-radius:12px;padding:.9rem 1.2rem }
.usa-callout h4 { margin:0 0 .3rem;font-size:1rem;color:#166534 }
.usa-callout p { margin:0;font-size:.9rem;line-height:1.55;color:#374151 }
.usa-callout a { color:#166534;font-weight:700 }
            .product-highlight { padding: 1rem !important; margin-left: 0.5rem !important; margin-right: 0.5rem !important; }
            .product-highlight div[style*="grid-template-columns: 1fr 1fr"] { grid-template-columns: 1fr !important; gap: 1rem !important; }
            .section-header { padding: 1rem !important; margin-left: 0.5rem !important; margin-right: 0.5rem !important; }
            .hero h1 { font-size: 1.6rem; }
            .hero p { font-size: 1rem; }
        }
    </style>
</head>
<body>
<header><nav><a href="/" class="logo">WorthItGoods</a><ul><li><a href="/">Home</a></li><li><a href="/blog.html">Blog</a></li></ul></nav></header>
<div class="hero">
<div class="hero-content">
<h1>${blog.title}</h1>
${blog.heroSubtitle ? `<p style="font-size:1.2em;opacity:0.9;margin-top:0.5rem;">${blog.heroSubtitle}</p>` : ''}
</div>
</div>
<article class="products-section">
<div style="max-width:650px;margin:0 auto 2.5rem;padding:1.5rem 2rem;background:linear-gradient(135deg,#fafafa,#f0f4ff);border-left:4px solid #ff6b35;border-radius:0 12px 12px 0;box-shadow:0 2px 8px rgba(0,0,0,.04);">
<h2 style="margin-top:0;font-size:1.35rem;color:#1a1a1a;margin-bottom:0.8rem;">Introduction</h2>
<p style="line-height:1.75;font-size:1.05rem;color:#333;margin-bottom:0.8rem;">${intro}</p>
</div>
<h2 id="top-picks">Top Picks</h2>
${matrixHtml(catProds)}
${catProds.map((p, _pi) => `
<section id="pick-${_pi + 1}" class="product-highlight" style="max-width:650px;margin:0 auto 2.5rem auto;padding:1.5rem;border:1px solid #ddd;border-radius:12px;background:#fafafa;box-shadow:0 4px 12px rgba(0,0,0,.05);">
${p.image ? `<img src="${p.image}" alt="${p.name}" loading="lazy" style="max-width:100%;max-height:280px;height:auto;object-fit:contain;display:block;margin:0 auto 1.5rem;border-radius:8px;box-shadow:0 4px 8px rgba(0,0,0,.1);">` : ''}
<h2>${p.name}</h2>
<p class="short" style="font-size:1.1em;font-style:italic;color:#555;margin-bottom:1.5rem;">${p.short}</p>
<h3 style="color:#ff6b35;">Why It's Worth It</h3>
<p style="line-height:1.6;margin-bottom:1.5rem;">${p.why}</p>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:2rem;margin-bottom:1.5rem;">
<div>
<h4 style="color:#28a745;">Pros</h4>
<p style="line-height:1.6;">${p.pros}</p>
</div>
<div>
<h4 style="color:#dc3545;">Cons</h4>
<p style="line-height:1.6;">${p.cons}</p>
</div>
</div>
<h4>Best For</h4>
<p style="line-height:1.6;font-weight:500;margin-bottom:1rem;">${p.bestFor}</p>
${verdictHtml(p)}
<h4>Vs Alternatives</h4>
<p style="line-height:1.6;">${p.vs}</p>
<a href="${goUrl(p.affurl)}" target="_blank" class="cta" style="display:inline-block;padding:1rem 2rem;background:#ff6b35;color:white;text-decoration:none;border-radius:8px;font-weight:bold;margin-top:1rem;">Shop on Amazon \u2192</a>
</section>
`).join('')}
<div style="max-width:650px;margin:3rem auto 0;padding:1.5rem 2rem;background:linear-gradient(135deg,#f8f9fa,#f0f0f0);border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.04);">
<h2 style="margin-top:0;font-size:1.35rem;color:#1a1a1a;border-bottom:2px solid #ff6b35;padding-bottom:0.5rem;display:inline-block;margin-bottom:0.8rem;">Buying Advice</h2>
<p style="line-height:1.75;font-size:1.05rem;color:#333;margin-bottom:0.8rem;">${advice}</p>
</div>
<div style="max-width:650px;margin:2rem auto 0;padding:1.5rem 2rem;background:linear-gradient(135deg,#f8f9fa,#f0f0f0);border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.04);">
<h2 style="margin-top:0;font-size:1.35rem;color:#1a1a1a;border-bottom:2px solid #ff6b35;padding-bottom:0.5rem;display:inline-block;margin-bottom:0.8rem;">Conclusion</h2>
<p style="line-height:1.75;font-size:1.05rem;color:#333;margin-bottom:0.8rem;">${conclusion}</p>
<a href="/#products" class="cta" style="display:inline-block;padding:0.9rem 2rem;background:linear-gradient(135deg,#ff9a56,#ff6b6b);color:white;border-radius:8px;font-weight:bold;text-decoration:none;margin-top:0.5rem;">Browse the Full Collection →</a>
</div>
<p style="text-align:center;margin:3rem 0;"><a href="/blog.html" class="cta-button" style="display:inline-block;padding:1rem 2rem;background:linear-gradient(135deg,#ff9a56,#ff6b6b);color:white;text-decoration:none;border-radius:8px;font-weight:bold;">More Blog Posts</a></p>
</article>
<footer style="margin-top:4rem;padding:2rem;background:#333;color:white;text-align:center;">
<p>© 2026 WorthIt Goods. Amazon affiliate disclosure: We earn from qualifying purchases. Product prices and availability are accurate as of the date/time indicated and are subject to change. Any price and availability information displayed on Amazon at the time of purchase will apply to the purchase of the product.</p>
</footer>
</body>
</html>`;

  const blogPath = path.join(blogDir, `${blog.slug}.html`);
  const siteBlogPath = path.join(siteBlogDir, `${blog.slug}.html`);
  
  fs.writeFileSync(blogPath, content);
  fs.writeFileSync(siteBlogPath, content);
  console.log(`Generated ${blog.slug}.html with ${catProds.length} products`);
});

console.log('All blogs regenerated successfully!');