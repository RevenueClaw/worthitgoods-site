#!/usr/bin/env python3
"""00:55 EST cron: release due scheduled blog cards for WorthItGoods.

Cards dated in the future live in blog_scheduled/<iso>__<slug>.json (created by
gate_blog_dates.py and scripts/publish_comparison.py). Each morning after
midnight EST this script moves any card whose ISO date <= today into blog.html,
rebuilds the site, and pushes master (Cloudflare Pages deploys). Idempotent:
no-ops silently when nothing is due. (2026-12-01 directive, item 1.)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd: str, timeout: int = 1200) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, shell=True, cwd=str(ROOT), capture_output=True, text=True,
                       timeout=timeout)
    out = (r.stdout or "").strip()
    if out:
        print(out[-500:])
    if r.returncode != 0:
        print(f"FATAL [{cmd[:40]}]: rc={r.returncode}\n{(r.stderr or '')[-500:]}")
        sys.exit(r.returncode)
    return r


def main():
    sys.path.insert(0, str(ROOT / "scripts"))
    from gate_blog_dates import release_due

    n = release_due()
    if n == 0:
        return

    run("bash build.sh")
    st = subprocess.run("git status --porcelain", shell=True, cwd=str(ROOT),
                        capture_output=True, text=True).stdout.strip()
    if not st:
        print("no diff after release; nothing to push")
        return
    run('git add -A && git commit -m "blog: release scheduled card(s) on publish date [00:55 cron]"')
    run("git pull --ff-only origin master")
    run("git push origin master")
    print(f"DEPLOYED {n} scheduled card(s)")


if __name__ == "__main__":
    main()
