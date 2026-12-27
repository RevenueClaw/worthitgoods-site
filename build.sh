#!/bin/bash

# ── Seasonal theme auto-detect ──
# Priority: CLI --theme flag > .seasonal-active file > none
THEME=""
while [[ $# -gt 0 ]]; do
    case $1 in
        --theme)
            THEME="$2"
            shift 2
            ;;
        *)
            echo "Usage: $0 [--theme back_to_school|fall_essentials|halloween|thanksgiving_host|holiday_gifts]"
            exit 1
            ;;
    esac
done

# If no --theme flag, check .seasonal-active
if [[ -z "$THEME" && -f .seasonal-active ]]; then
    THEME_FILE=".seasonal-active"
    THEME_TIMESTAMP=$(cat "$THEME_FILE")
    NOW=$(date +%s)
    # Check explicit expiry first, then fall back to 5-day window
    if [[ -f .seasonal-expires ]]; then
        EXPIRES=$(cat .seasonal-expires)
        if [[ $NOW -lt $EXPIRES ]]; then
            if [[ -f .seasonal-theme-name ]]; then
                THEME=$(cat .seasonal-theme-name)
            fi
            echo "🎨 Seasonal theme active: $THEME (expires $(date -d @$EXPIRES '+%b %d'))"
        fi
    else
        AGE=$((NOW - THEME_TIMESTAMP))
        MAX_AGE=$((5 * 86400))
        if [[ $AGE -lt $MAX_AGE ]]; then
            if [[ -f .seasonal-theme-name ]]; then
                THEME=$(cat .seasonal-theme-name)
            else
                THEME="back_to_school"
            fi
            echo "🎨 Seasonal theme active: $THEME"
        fi
    fi
fi

# === SAFETY NET: Recover comparison/blog files that exist only in _site ===
# Published articles must always be committed to source directories (comparisons/ or blog/)
# but if anything was generated directly in _site, this prevents data loss on rebuild.
if [ -d "_site/comparisons" ]; then
    mkdir -p comparisons
    for f in _site/comparisons/*.html; do
        [ -f "$f" ] || continue
        base=$(basename "$f")
        if [ ! -f "comparisons/$base" ]; then
            cp "$f" "comparisons/$base"
            echo "⚠️  Recovered: comparisons/$base (was only in _site)"
        fi
    done
fi

# ── Orphan comparison gate (2026-12-08): drop any comparison page that
# references a product retired from the catalog, and prune every link to it
# (comparison index, deals feed, blog cards). Runs AFTER the _site recovery
# safety-net above so a stale built copy can never resurrect a pruned page.
python3 scripts/prune_orphan_comparisons.py || echo 'WARN: orphan prune failed'

# ── Preflight validation gate: invalid products are dropped and logged.
python3 scripts/filter_valid_products.py data/sample_products.json data/sample_products.valid.json
python3 scripts/sync_products_snapshot.py || echo 'products snapshot sync skipped'

# Generate site from validated products
rm -rf _site
SEASONAL_THEME="$THEME" PRODUCTS_FILE="data/sample_products.valid.json" node generate-pages.js

# Copy style
cp style.css _site/
cp llms.txt _site/llms.txt
mkdir -p _site/api && cp api/deals.json _site/api/deals.json

# Generate blogs
node generate-blogs.js
# Generated posts re-render raw $ from data JSON each build — scrub at build time
python3 scripts/scrub_built_copy.py blog

# Generate RSS feed
node generate-rss.js

# AMZ-COMPLIANCE 2026-11-05: Google Shopping Amazon price feed disabled.
# (Amazon Associates policy prohibits caching/republishing Amazon pricing.)

# Copy assets (css, images, etc.)
cp -r assets _site/
# 2026-12-02: /images/* was referenced by comparison og cards but never copied into the
# deployed tree — every /images/ URL 404s live (Pinterest feed needs resolvable images).
mkdir -p _site/images
[ -d images ] && cp -r images/. _site/images/

# ── Blog pipeline guards (2026-12-01 directive) ──
# Future-date gate + ISO reverse-chron sort (cards dated > today EST move to
# blog_scheduled/ and are released by the 00:55 EST cron, never shipped early)
python3 scripts/gate_blog_dates.py || { echo "FATAL: blog date gate failed"; exit 1; }
# Enforce exactly 9 cards before newsletter section
python3 scripts/enforce_blog_layout.py blog.html
# Unify header/footer nav on sources (Home · Made in USA · Blog · About · Privacy)
python3 scripts/unify_nav.py blog.html blog comparisons

# Copy blog
mkdir -p _site/blog
cp blog.html _site/
TODAY_EST=$(TZ=America/New_York date +%Y-%m-%d)
for f in blog/*.html; do
  _d=$(basename "$f")
  case "$_d" in custom-*) continue;; esac
  _p="${_d:0:10}"
  case "$_p" in 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]) [[ "$_p" > "$TODAY_EST" ]] && { echo "skip future copy: $_d"; continue; };; esac
  cp "$f" "_site/blog/$_d"
done

# === Overlay with custom blog post (hand-crafted prose, real product images) ===
cp blog/custom-5-kitchen-tools.html _site/blog/2026-07-08-5-kitchen-tools.html

# Copy comparison pages
cp -r comparisons _site/comparisons/
# AMZ compliance 2026-11-20: never ship stored Amazon price content (>24h cache violates
# Associates Operating Agreement; master storeID vhicklegar011-20 covers this site).
# Idempotent scrub of both trees; a nonzero exit means leftovers -> loud warning.
python3 scripts/amz_price_scrub.py comparisons _site/comparisons >/dev/null 2>&1 \
  || echo "WARN: amz_price_scrub reported leftovers - investigate before promoting"

# Copy category pages
if [ -d categories ]; then
  mkdir -p _site/categories
  cp -r categories/. _site/categories/
fi

# Copy best-of roundup index (programmatic category pages)
if [ -d best-of ]; then
  mkdir -p _site/best-of
  cp -r best-of/. _site/best-of/
fi

# Blog overlay: 2026-07-19-home-office
cp blog/custom-2026-07-19-home-office.html _site/blog/2026-07-19-home-office.html

# (2026-12-01 dedup: 2026-07-26-gift-ideas + 2026-08-02-outdoor-trail retired — 301 to the
#  2026-10-25 / 2026-10-11 editions in _redirects; custom sources deleted from repo.)


# Blog overlay: 2026-08-30-edc-pocket-gear
cp blog/custom-2026-08-30-edc-pocket-gear.html _site/blog/2026-08-30-edc-pocket-gear.html

# Blog overlay: 2026-09-13-gadgets-geekery
cp blog/custom-2026-09-13-gadgets-geekery.html _site/blog/2026-09-13-gadgets-geekery.html

# Blog overlay: 2026-09-27-kitchen-essentials
cp blog/custom-2026-09-27-kitchen-essentials.html _site/blog/2026-09-27-kitchen-essentials.html

# Blog overlay: 2026-10-11-outdoor-trail
cp blog/custom-2026-10-11-outdoor-trail.html _site/blog/2026-10-11-outdoor-trail.html

# Blog overlay: 2026-10-25-gift-ideas
cp blog/custom-2026-10-25-gift-ideas.html _site/blog/2026-10-25-gift-ideas.html

# ── Layer-6 (2026-12-01): budget/recipient hub pages + roundup enrichment ──
# hubs are linked from nav + sitemap → must exist before deploy
python3 scripts/build_hubs.py || { echo "FATAL: hub pages build failed"; exit 1; }
# stored roundup posts (pick-card articles): at-a-glance matrix, anchors, ownership
# verdicts, USA callout, smart pairings (idempotent, marker-guarded)
python3 scripts/roundup_enrich.py _site || echo "WARN: roundup enrich failed (non-fatal)"

# Blog overlay: 2026-12-13-gift-ideas
cp blog/custom-2026-12-13-gift-ideas.html _site/blog/2026-12-13-gift-ideas.html

# Blog overlay: 2026-12-27-outdoor-trail-camp-kit
cp blog/custom-2026-12-27-outdoor-trail-camp-kit.html _site/blog/2026-12-27-outdoor-trail-camp-kit.html

# Copy privacy page
cp unsubscribe.html _site/
cp privacy.html _site/
# Reviewer-readiness compliance pages (network applications check About/Contact/Disclosure)
cp about.html _site/
cp contact.html _site/
cp affiliate-disclosure.html _site/
cp terms.html _site/
cp press.html _site/
python3 scripts/press_live_stats.py || echo 'press live stats skipped'
cp newsletter.html _site/

# Pinterest OAuth callback pages
cp pinterest-callback.html _site/
mkdir -p _site/pinterest/callback
cp pinterest/callback/index.html _site/pinterest/callback/

# Google Search Console verification
cp googlef652381e8198d3b7.html _site/

# IndexNow key file (32-hex name in repo root) — served at site root for instant re-index pings
ls ./*.txt 2>/dev/null | grep -E '^\./[0-9a-f]{32}\.txt$' | while read -r kf; do cp "$kf" _site/; done

# Bing Webmaster Tools verification
cp BingSiteAuth.xml _site/

# 404 page, robots.txt
cp 404.html _site/
cp _redirects _site/
cp robots.txt _site/

# Generate sitemap
TODAY=$(date -u +%Y-%m-%d)

cat > _site/sitemap.xml << 'XML_EOF'
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://www.worthitgoods.com/</loc><priority>1.0</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/blog</loc><priority>0.9</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/feed.xml</loc><priority>0.8</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/privacy</loc><priority>0.3</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/about</loc><priority>0.4</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/contact</loc><priority>0.4</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/affiliate-disclosure</loc><priority>0.4</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/terms</loc><priority>0.4</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/newsletter</loc><priority>0.5</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/press</loc><priority>0.4</priority><lastmod>XML_TODAY</lastmod></url>
  <url><loc>https://www.worthitgoods.com/unsubscribe</loc><priority>0.1</priority><lastmod>XML_TODAY</lastmod></url>
XML_EOF

sed -i "s/XML_TODAY/$TODAY/g" _site/sitemap.xml

# ── Layer-6 hub pages in sitemap (2026-12-01) ──
for _hub in under-25 under-50 gifts-for-him gifts-for-her; do
  printf '  <url><loc>https://www.worthitgoods.com/%s/</loc><priority>0.8</priority><lastmod>%s</lastmod></url>\n' "$_hub" "$TODAY" >> _site/sitemap.xml
done

for f in blog/*.html; do
  slug=$(basename "$f" .html)
  [[ $slug == custom-* ]] && continue
  # date gate: future-dated posts never enter the sitemap early
  _p="${slug:0:10}"
  case "$_p" in 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]) [[ "$_p" > "${TODAY_EST:-$TODAY}" ]] && { echo "sitemap: defer future $slug"; continue; };; esac
  # Use git log for lastmod date, fall back to file mtime
  LASTMOD=$(git log -1 --format=%aI "$f" 2>/dev/null | head -c 10 || stat -c %y "$f" | head -c 10)
  printf '  <url><loc>https://www.worthitgoods.com/blog/%s</loc><priority>0.7</priority><lastmod>%s</lastmod></url>\n' "$slug" "${LASTMOD:-$TODAY}" >> _site/sitemap.xml
done

for f in comparisons/*.html; do
  slug=$(basename "$f" .html)
  LASTMOD=$(git log -1 --format=%aI "$f" 2>/dev/null | head -c 10 || stat -c %y "$f" | head -c 10)
  printf '  <url><loc>https://www.worthitgoods.com/comparisons/%s</loc><priority>0.7</priority><lastmod>%s</lastmod></url>
' "$slug" "${LASTMOD:-$TODAY}" >> _site/sitemap.xml
done

# Add product detail pages to sitemap (SEO: multiply indexed pages)
if [ -d "_site/product" ]; then
  for f in _site/product/*.html; do
    slug=$(basename "$f" .html)
    printf '  <url><loc>https://www.worthitgoods.com/product/%s</loc><priority>0.6</priority><lastmod>%s</lastmod></url>
' "$slug" "$TODAY" >> _site/sitemap.xml
  done
fi

echo '</urlset>' >> _site/sitemap.xml

echo "Sitemap: $(grep -c '<url>' _site/sitemap.xml) URLs"

# Submit sitemap to search engines
python3 scripts/submit_sitemap.py 2>&1 | tail -5

# Inject exit-intent capture script tag into every built page (idempotent).
python3 scripts/inject_exit_capture.py || echo "exit-capture injection skipped"
# Inject newsletter signup block into blog/comparison/category pages (idempotent).
python3 scripts/inject_blog_signup.py || echo "blog-signup injection skipped"
# Inject cross-network contextual nav block into every page (Batch C, 2026-12-07; idempotent).
python3 scripts/inject_network_nav.py || echo "network-nav injection skipped"

find _site -name '*.html' | wc -l | xargs -I{} echo "{} HTML pages built."

# ── Gate 1 (2026-12-01): Made-in-USA collection + holiday conversion UI (date-gated) ──
# 2026-12-18: usa scout bridges curation catalog -> made_in_usa.json (the collection
# was hand-seeded Dec 1 and never written again; the storefront could not grow).
python3 scripts/us_scout.py || echo "WARN: us_scout failed"
python3 scripts/build_made_in_usa.py || echo "WARN: build_made_in_usa failed"
python3 scripts/holiday_ui_inject.py || echo "WARN: holiday_ui_inject failed"
# ── Final pipeline gates (2026-12-01): unified nav on built output, title audit, copy lint ──
python3 scripts/unify_nav.py _site _site/blog _site/comparisons _site/blog.html
python3 scripts/scrub_built_copy.py _site/blog _site/blog.html _site/index.html _site/categories _site/comparisons
python3 scripts/title_guard.py . || { echo "FATAL: duplicate blog titles (>=0.80 overlap)"; exit 1; }
python3 scripts/blog_lint.py _site || { echo "FATAL: blog lint violations — build NOT deployable"; exit 1; }
echo "PIPELINE GUARDS: date gate + title guard + copy lint all PASS"

# ── Deploy-freshness marker (2026-12-18) ──
# After the Dec-13 title_guard FATAL silently killed ALL CF Pages deploys for 5
# days, scripts/wig_deploy_fresh.sh (*/30 cron) proves live == pushed source.
# This stamp is the marker it compares: Pages sets CF_PAGES_COMMIT_SHA to the
# commit it builds; local builds stamp current HEAD.
BUILD_SHA="${CF_PAGES_COMMIT_SHA:-$(git rev-parse HEAD 2>/dev/null)}"
if [ -n "$BUILD_SHA" ] && [ -f _site/index.html ]; then
  sed -i -e 's/<!-- wig-build:[0-9a-f]\{12\} -->//g' \
         -e "0,/<\/title>/s|</title>|</title><!-- wig-build:${BUILD_SHA:0:12} -->|" \
         _site/index.html
  echo "MARKER: wig-build:${BUILD_SHA:0:12}"
fi

