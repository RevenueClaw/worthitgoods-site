#!/usr/bin/env python3
"""Prune orphaned comparison pages (and every link to them).

An "orphan" is a comparison page that references a product which was REMOVED
from the catalog — a *retired* ASIN (present in data/sample_products.json at
some point in git history, absent now). Competitor ASINs that were never
catalog products are intentionally left alone: this site's comparison pages
deliberately pair one of "our" picks against a non-catalog competitor, so
"absent from the catalog" alone is NOT a drop signal.

Why a dedicated gate instead of a generator: the /comparisons/ index is a
hand-maintained static file (there is no pair_matrix/comparison generator in
this repo), so this script performs the drop + index/deals cleanup that the
"comparison build" step must do whenever a product leaves the catalog.

Idempotent. Safe to run every build.

Usage:
  python3 scripts/prune_orphan_comparisons.py [--dry-run] [--json]

Exit: 0 whether or not anything was pruned (build must not break on a clean tree).
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CATALOG = REPO / "data" / "sample_products.json"
CATALOG_VALID = REPO / "data" / "sample_products.valid.json"
RETIRED_REGISTRY = REPO / "data" / "retired_products.json"

ASIN_RE = re.compile(r"/dp/([A-Z0-9]{10})")


def _asins_from_json(path: Path) -> set[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return set()
    out: set[str] = set()
    if isinstance(data, list):
        for rec in data:
            if isinstance(rec, dict):
                for v in rec.values():
                    if isinstance(v, str):
                        out |= set(ASIN_RE.findall(v))
    return out


def current_catalog_asins() -> set[str]:
    for p in (CATALOG_VALID, CATALOG):
        if p.exists():
            got = _asins_from_json(p)
            if got:
                return got
    return set()


def ever_catalog_asins() -> set[str]:
    """Union of every ASIN that ever appeared in the catalog file (git history)."""
    ever: set[str] = set()
    # Optional curated registry (resilience if the clone has shallow history).
    if RETIRED_REGISTRY.exists():
        ever |= _asins_from_json(RETIRED_REGISTRY)
    try:
        out = subprocess.run(
            ["git", "log", "-p", "--no-color", "--", "data/sample_products.json"],
            cwd=str(REPO), capture_output=True, text=True, timeout=120,
        )
        if out.returncode == 0:
            ever |= set(ASIN_RE.findall(out.stdout))
    except Exception as e:  # pragma: no cover - defensive
        print(f"  [warn] git history unavailable ({e}); using registry only")
    return ever


def find_orphans(comparisons_dir: Path, retired: set[str]) -> dict[str, list[str]]:
    orphans: dict[str, list[str]] = {}
    if not comparisons_dir.is_dir():
        return orphans
    for f in sorted(comparisons_dir.glob("*.html")):
        if f.name == "index.html":
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        hit = sorted(set(ASIN_RE.findall(text)) & retired)
        if hit:
            orphans[f.stem] = hit
    return orphans


def prune_index(index_path: Path, slugs: set[str]) -> int:
    if not index_path.exists() or not slugs:
        return 0
    lines = index_path.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
    kept, removed = [], 0
    link_re = re.compile(r'href="/comparisons/([a-z0-9-]+)"')
    for ln in lines:
        m = link_re.search(ln)
        if m and m.group(1) in slugs:
            removed += 1
            continue
        kept.append(ln)
    if removed:
        text = "".join(kept)
        # Keep the count honest (index advertises N comparisons in two places).
        real = len(link_re.findall(text))
        text = re.sub(r"Browse all \d+ product comparisons", f"Browse all {real} product comparisons", text)
        text = re.sub(r"\b\d+ head-to-head product comparisons", f"{real} head-to-head product comparisons", text)
        index_path.write_text(text, encoding="utf-8")
    return removed


def prune_deals(deals_path: Path, slugs: set[str]) -> int:
    if not deals_path.exists() or not slugs:
        return 0
    try:
        feed = json.loads(deals_path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    deals = feed.get("deals")
    if not isinstance(deals, list):
        return 0
    before = len(deals)
    feed["deals"] = [
        d for d in deals
        if not any(s in (d.get("url", "") or "") for s in slugs)
    ]
    removed = before - len(feed["deals"])
    if removed:
        for i, d in enumerate(feed["deals"], 1):
            d["rank"] = i
        deals_path.write_text(json.dumps(feed, indent=1), encoding="utf-8")
    return removed


def prune_blog(blog_path: Path, slugs: set[str]) -> int:
    """Remove whole blog cards that link to an orphaned comparison. No-ops when absent."""
    if not blog_path.exists() or not slugs:
        return 0
    text = blog_path.read_text(encoding="utf-8", errors="ignore")
    removed = 0
    for slug in slugs:
        if f"comparisons/{slug}.html" not in text and f"comparisons/{slug}\"" not in text:
            continue
        # Match a full product-card block containing the slug (nested divs balanced by the
        # known card structure: opens product-card, closes with the trailing blank line).
        pat = re.compile(
            r'<div class="product-card blog-card">(?:(?!<div class="product-card).)*?comparisons/'
            + re.escape(slug) + r'.*?</div>\s*</div>\s*</div>\s*',
            re.S,
        )
        text, n = pat.subn("", text)
        removed += n
    if removed:
        blog_path.write_text(text, encoding="utf-8")
    return removed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true", help="emit a machine-readable report")
    args = ap.parse_args()

    current = current_catalog_asins()
    ever = ever_catalog_asins()
    retired = ever - current

    # Orphan scan covers both the source tree and the built tree (so the
    # build.sh _site recovery safety-net can never resurrect a pruned page).
    src_cmp = REPO / "comparisons"
    site_cmp = REPO / "_site" / "comparisons"
    orphans = find_orphans(src_cmp, retired)
    slugs = set(orphans)

    report = {"current": len(current), "ever": len(ever), "retired": len(retired),
              "orphans": {k: v for k, v in orphans.items()}, "actions": {}}

    if not slugs:
        print(f"prune_orphan_comparisons: clean (retired={len(retired)}, no orphan pages)")
        if args.json:
            print(json.dumps(report, indent=2))
        return 0

    print(f"prune_orphan_comparisons: {len(slugs)} orphan page(s) reference a retired product:")
    for s, hits in sorted(orphans.items()):
        print(f"  - comparisons/{s}.html  (retired: {', '.join(hits)})")

    if args.dry_run:
        print("  [dry-run] no changes written")
        if args.json:
            print(json.dumps(report, indent=2))
        return 0

    # 1) delete the orphan pages (source + built copy)
    for base in (src_cmp, site_cmp):
        for s in slugs:
            f = base / f"{s}.html"
            if f.exists():
                f.unlink()
    report["actions"]["deleted_pages"] = sorted(slugs)

    # 2) prune links from the comparison index (source + built)
    report["actions"]["index_removed"] = (
        prune_index(src_cmp / "index.html", slugs)
        + prune_index(site_cmp / "index.html", slugs)
    )

    # 3) prune standalone deals feeds
    report["actions"]["deals_removed"] = (
        prune_deals(REPO / "api" / "deals.json", slugs)
        + prune_deals(REPO / "_site" / "api" / "deals.json", slugs)
    )

    # 4) prune blog cards (no-ops today; defensive)
    report["actions"]["blog_cards_removed"] = (
        prune_blog(REPO / "blog.html", slugs)
        + prune_blog(REPO / "_site" / "blog.html", slugs)
    )

    print(f"  done: deleted {len(slugs)} page(s); index_removed={report['actions']['index_removed']}; "
          f"deals_removed={report['actions']['deals_removed']}; blog_cards_removed={report['actions']['blog_cards_removed']}")
    if args.json:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
