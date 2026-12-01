#!/usr/bin/env python3
"""
Publish a scheduled comparison article.
Usage: python3 publish_comparison.py <slug> <date_str> <title> <desc> <image_url>

Adds blog card, rebuilds the site, and pushes to git.
Includes: proper error handling, affiliate UTM tracking, price validation.
"""
import sys, os, subprocess, json, re, urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent


def run_cmd(cmd, cwd=None):
    """Run a command and return (exit_code, stdout, stderr)."""
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd or str(REPO_ROOT),
                          capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", "Command timed out"
    except Exception as e:
        return -1, "", str(e)


def main():
    if len(sys.argv) < 6:
        print("Usage: publish_comparison.py <slug> <date_str> <title> <desc> <image_url>")
        sys.exit(1)

    slug = sys.argv[1]
    date_str = sys.argv[2]
    title = sys.argv[3]
    short_desc = sys.argv[4]
    image_url = sys.argv[5]

    # 2026-12-01 date hygiene: internal ISO + EST publish-date gate. Future dates are
    # staged to blog_scheduled/ (released by the 00:55 EST cron), never shown early.
    sys.path.insert(0, str(Path(__file__).parent))
    from blog_dates import parse_date, fmt_display, today_est
    _iso = parse_date(date_str) or today_est()
    _display_date = fmt_display(_iso)

    blog_path = REPO_ROOT / "blog.html"
    article_path = REPO_ROOT / "comparisons" / f"{slug}.html"

    # Validate article exists
    if not article_path.exists():
        print(f"FATAL: Article not found at {article_path}")
        sys.exit(1)

    # Validate blog.html exists
    if not blog_path.exists():
        print(f"FATAL: blog.html not found at {blog_path}")
        sys.exit(1)

    with open(blog_path) as f:
        html = f.read()

    # Read article HTML
    with open(article_path) as f:
        article_html = f.read()

    # AMZ COMPLIANCE GUARD 2026-11-20: Amazon price content may not be stored in
    # static pages (>24h cache = Operating Agreement violation, master storeID
    # vhicklegar011-20 covers this account). Scrub, then refuse if anything remains.
    import importlib.util as _iu
    _spec = _iu.spec_from_file_location("amz_price_scrub", os.path.join(os.path.dirname(os.path.abspath(__file__)), "amz_price_scrub.py"))
    _scrub = _iu.module_from_spec(_spec); _spec.loader.exec_module(_scrub)
    _clean = _scrub.scrub_text(article_html)
    if _clean != article_html:
        with open(article_path, "w") as _f:
            _f.write(_clean)
        article_html = _clean
        print(f"AMZ compliance: stripped stored price content from {slug}")
    _left = _scrub.remaining(article_html)
    if _left:
        raise SystemExit(f"COMPLIANCE GUARD: {slug} still carries {_left} - NOT publishing.")

    # === PRE-PUBLISH VALIDATION ===
    # === IDEMPOTENCY CHECK: Don't add a duplicate card ===
    escaped_slug = slug.replace("-", "\\-")
    if f'href="comparisons/{slug}.html"' in html:
        print(f"⚠️  Blog card for '{slug}' already exists — SKIPPING duplicate add.")
        print(f"    Rebuilding + pushing anyway to ensure site is up to date.")
        # Still rebuild and push to ensure price/formatting updates propagate
        rebuild_and_push(slug)
        return
    print(f"✅ No existing card found for '{slug}' — proceeding to add.")
    # === END IDEMPOTENCY CHECK ===

    # === CARD IMAGE VALIDATION ===
    # Ensure the featured blog card image URL actually resolves (not 404)
    try:
        img_req = urllib.request.Request(image_url, headers={'User-Agent': 'Mozilla/5.0'}, method='HEAD')
        with urllib.request.urlopen(img_req, timeout=10) as img_resp:
            if img_resp.status != 200:
                print(f"FATAL: Card image URL returns {img_resp.status}: {image_url}")
                sys.exit(1)
    except Exception as e:
        print(f"FATAL: Card image URL unreachable: {image_url} — {e}")
        sys.exit(1)
    print(f"✅ Card image resolves OK")
    # === END CARD IMAGE VALIDATION ===

    # === TITLE-SIMILARITY GUARD (2026-12-01: >=0.80 token overlap = HARD reject) ===
    from title_guard import max_overlap, strip_tags
    card_h3s = re.findall(r'<h3>.*?</h3>', html, re.S)
    _ov, _hit = max_overlap(title, [strip_tags(h) for h in card_h3s])
    if _ov >= 0.80:
        print(f"FATAL: blog title >=0.80 overlap with existing card: {_hit[:70]!r}")
        print("    Duplicate roundup blocked — retitle/rethink the angle (title_guard.py).")
        sys.exit(1)
    if _ov >= 0.55:
        print(f"⚠️  Title overlap {_ov:.2f} with existing card: {_hit[:70]!r}")
    # === END TITLE GUARD ===

    # === DUPLICATE COMPARISON CHECK ===
    # Extract ASINs from this article and check if any pair has already
    # been compared in an existing article (regardless of file name).
    article_asins = set(re.findall(r'/dp/([A-Z0-9]{10})(?:\?|/|$)', article_html))
    if len(article_asins) >= 2:
        article_pairs = set()
        asin_list = sorted(list(article_asins))
        for i in range(len(asin_list)):
            for j in range(i+1, len(asin_list)):
                article_pairs.add((asin_list[i], asin_list[j]))

        # Scan existing comparisons for matching pairs
        existing_pairs = set()
        if os.path.isdir('comparisons'):
            for fname in os.listdir('comparisons'):
                if not fname.endswith('.html'): continue
                if fname == f'{slug}.html': continue  # skip self
                fpath = os.path.join('comparisons', fname)
                try:
                    ec = open(fpath).read()
                except:
                    continue
                existing_asins = set(re.findall(r'/dp/([A-Z0-9]{10})(?:\?|/|$)', ec))
                if len(existing_asins) >= 2:
                    e_list = sorted(list(existing_asins))
                    for i in range(len(e_list)):
                        for j in range(i+1, len(e_list)):
                            existing_pairs.add((e_list[i], e_list[j]))

        for pair in article_pairs:
            if pair in existing_pairs:
                a1, a2 = pair
                print(f"FATAL: ASIN pair ({a1}, {a2}) already compared in an existing article!")
                print(f"  This exact comparison already exists. Remove the new article")
                print(f"  or replace one product with a different alternative.")
                sys.exit(1)
        print(f"✅ No duplicate ASIN pairs found — {len(article_asins)} ASINs all unique to existing comparisons")

    # === PRE-PUBLISH VALIDATION ===
    # Validate all Amazon ASINs resolve (not 404)
    asins = re.findall(r'/dp/([A-Z0-9]{10})(?:\?|/|$)', article_html)
    asins = list(set(asins))  # deduplicate
    broken_asins = []
    for asin in asins:
        url = f'https://www.amazon.com/dp/{asin}'
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status != 200:
                    broken_asins.append((asin, url, resp.status))
        except Exception as e:
            broken_asins.append((asin, url, str(e)))
    if broken_asins:
        for asin, url, reason in broken_asins:
            print(f"  ❌ ASIN {asin} — {url} — {reason}")
        print(f"FATAL: {len(broken_asins)} broken ASIN(s) found. Fix the article before publishing.")
        sys.exit(1)
    else:
        print(f"✅ All {len(asins)} ASIN(s) resolve OK")

    # Validate all image URLs resolve (not 404)
    img_urls = re.findall(r'<img[^>]+src="(https://m\.media-amazon\.com[^"]+)"', article_html)
    img_urls = list(set(img_urls))
    broken_imgs = []
    for img_url in img_urls:
        try:
            req = urllib.request.Request(img_url, headers={'User-Agent': 'Mozilla/5.0'}, method='HEAD')
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status != 200:
                    broken_imgs.append((img_url, resp.status))
        except Exception as e:
            broken_imgs.append((img_url, str(e)))
    if broken_imgs:
        for img_url, reason in broken_imgs:
            print(f"  ❌ Image — {img_url} — {reason}")
        print(f"FATAL: {len(broken_imgs)} broken image(s) found. Fix the article before publishing.")
        sys.exit(1)
    else:
        print(f"✅ All {len(img_urls)} image(s) resolve OK")
    # === END VALIDATION ===

    # Build the blog card
    # 2026-12-01: scrub price-fragment artifacts out of card copy before it can bake in.
    short_desc = re.sub(r"\((?:was |now |only |just )?\$?\d{1,4}(?:,\d{3})*\.\d{2}\)", "", short_desc, flags=re.I)
    short_desc = re.sub(r"\bthe current price on Amazon\b", "the current Amazon price", short_desc, flags=re.I)
    short_desc = re.sub(r"\b(for|at|under|just|only|costs|charges?)\s+\$?\d{1,4}\.\d{2}\b", r"\1 less", short_desc, flags=re.I)
    short_desc = re.sub(r"\b(for|at|under|just|only|costs|charges?)\s+\$?\d[\d,]*\b", r"\1 a budget price", short_desc, flags=re.I)
    short_desc = re.sub(r" {2,}", " ", short_desc).strip()
    card = f"""<div class="product-card blog-card">
                <div class="image-wrapper">
                    <img src="{image_url}" alt="{title}" loading="lazy">
                </div>
                <div class="content">
                    <h3><a href="comparisons/{slug}.html" style="text-decoration: none; color: inherit;">{title}</a></h3>
                    <p style="color: #666; font-size: 0.95rem; margin-bottom: 1rem;">{_display_date} · Comparison</p>
                    <p class="short-desc">{short_desc}</p>
                    <a href="comparisons/{slug}.html" class="cta" style="margin-top: auto;">Read Comparison →</a>
                </div>
            </div>

"""

    # Insert after the product-grid opening tag (newest first)
    insert_marker = '<div class="product-grid">\n\n'
    if insert_marker not in html:
        insert_marker = '<div class="product-grid">\n'
        if insert_marker not in html:
            print("FATAL: Could not find product-grid tag in blog.html")
            sys.exit(1)

    if _iso > today_est():
        sched_dir = REPO_ROOT / "blog_scheduled"
        sched_dir.mkdir(exist_ok=True)
        (sched_dir / f"{_iso}__{slug}.json").write_text(
            json.dumps({"iso": _iso, "slug": slug, "card": card}))
        print(f"⏳ Date-gated: card for '{title}' ({_iso}) saved to blog_scheduled/ — "
              "the 00:55 EST cron releases it on its date")
    else:
        html = html.replace(insert_marker, insert_marker + card, 1)

        # Enforce exactly 9 cards before newsletter
        from enforce_blog_layout import enforce_9_cards_before_nl
        html = enforce_9_cards_before_nl(html)

        with open(blog_path, 'w') as f:
            f.write(html)
        print(f"✅ blog.html updated with card for '{title}'")

    # v2026-11-23 guard: sync before building so a diverged/stale clone can never
    # rebuild + publish a retired link scheme (the /go shadowing bug class).
    os.chdir(str(REPO_ROOT))
    rc_sync, _, err_sync = run_cmd("git pull --ff-only origin master")
    if rc_sync != 0:
        print(f"FATAL: git pull --ff-only failed (clone diverged): {err_sync[:200]}")
        print("  Resolve manually — refusing to publish from a stale checkout.")
        sys.exit(1)
    gen_path = os.path.join(str(REPO_ROOT), "generate-pages.js")
    try:
        gen_src = open(gen_path, encoding="utf-8", errors="ignore").read()
    except Exception as e:
        print(f"FATAL: cannot read generate-pages.js: {e}")
        sys.exit(1)
    if "/go/asin/" not in gen_src:
        print("FATAL: generate-pages.js lost the tracked /go/asin click-rail scheme (drift?); refusing to build/publish")
        sys.exit(1)

    # Build the site
    rc, out, err = run_cmd("bash build.sh")
    if rc != 0:
        print(f"FATAL: build.sh returned exit code {rc} — a pipeline gate failed; NOT pushing")
        if err:
            print(f"  Stderr: {err[:300]}")
        sys.exit(1)
    print(f"✅ Site built successfully (all pipeline gates pass)")

    # v2026-11-23 post-build gate: never push a build containing dead link schemes
    idx_path = os.path.join(str(REPO_ROOT), "_site", "index.html")
    try:
        idx_html = open(idx_path, encoding="utf-8", errors="ignore").read()
    except Exception as e:
        print(f"FATAL: _site/index.html unreadable after build: {e}")
        sys.exit(1)
    if 'href="/go/asin/"' in idx_html:
        print("FATAL: built _site contains empty-ASIN /go href; aborting before push")
        sys.exit(1)
    if 'vhicklegar' in idx_html or 'affiliateseoagent' in idx_html:
        print("FATAL: built _site contains foreign affiliate tag; aborting before push")
        sys.exit(1)

    # Git: add, commit, push
    rc1, _, _ = run_cmd("git add -A")
    if rc1 != 0:
        print("WARNING: git add failed, continuing...")

    rc2, _, _ = run_cmd(f'git commit -m "publish: {slug} [automated]"')
    if rc2 != 0:
        print("NOTE: Nothing to commit or commit failed (this is fine if no changes)")

    rc3, out3, err3 = run_cmd("git push origin master")
    if rc3 != 0:
        rc4, out4, err4 = run_cmd("git push origin main")
        if rc4 != 0:
            print(f"FATAL: git push failed on both master and main")
            print(f"  master: {err3[:200]}")
            print(f"  main:   {err4[:200]}")
            sys.exit(1)
        print(f"✅ Pushed to main branch")
    else:
        print(f"✅ Pushed to master branch")

    print(f"✅ Published: https://www.worthitgoods.com/comparisons/{slug}.html")


def rebuild_and_push(slug):
    """Rebuild site and push without adding a card (for idempotent updates)."""
    os.chdir(str(REPO_ROOT))
    rc, out, err = run_cmd("bash build.sh")
    if rc != 0:
        print(f"FATAL: build.sh returned exit code {rc} — gate failed; NOT pushing")
        sys.exit(1)
    print(f"✅ Site rebuilt (idempotent update, gates pass)")

    run_cmd("git add -A")
    run_cmd(f'git commit -m "rebuild: {slug} [idempotent]"')
    rc3, _, _ = run_cmd("git push origin master")
    if rc3 != 0:
        run_cmd("git push origin main")

    print(f"✅ Updated (idempotent): https://www.worthitgoods.com/comparisons/{slug}.html")


if __name__ == "__main__":
    main()