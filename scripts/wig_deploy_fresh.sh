#!/bin/bash
# WorthItGoods deploy-freshness watchdog (added 2026-12-18).
#
# Why: on 2026-12-13 scripts/title_guard.py started FATAL-ing build.sh (Dec-13
# post duplicated the Oct-25 title). Cloudflare Pages BUILDS FROM SOURCE, so that
# FATAL failed every Pages build and ALL deploys silently stopped for ~5 days
# while nightly crons kept committing and every job status stayed "ok" — new
# weekly products + comparison pages 404'd live. Nothing detected it.
#
# Mechanism: build.sh stamps `<!-- wig-build:SHA12 -->` into _site/index.html
# (SHA12 = ${CF_PAGES_COMMIT_SHA:-git HEAD at build time}). A healthy live site
# must carry the marker of origin/master's HEAD commit: Pages re-runs build.sh
# on every push and stamps CF_PAGES_COMMIT_SHA = that exact commit. Live
# carrying anything else (older SHA, or no marker) = Pages has not shipped the
# pushed source => one Telegram ping via scripts/wig_alert.sh
# (@RockLobsterClaw_bot, owner 8645083973).
# NOTE: the marker inside the committed _site blob is deliberately NOT an
# accepted value — during the Dec-13..18 outage crons kept committing, so the
# blob marker always "matched" the stale live site and would have masked the
# exact failure this watchdog exists to catch.
#
# Guards against false positives:
#   - 30 min build grace: HEAD younger than GRACE => Pages may still be building.
#   - git fetch / live-fetch failures are logged + skipped, never alerted as
#     staleness (site-down is the link canary's job; this one proves freshness).
#   - Debounce: while stale, at most ONE ping per 24 h even though crons keep
#     pushing (the 2026-12-13-style outage would otherwise ping ~3x/day).
# Byte-md5 live-vs-blob is NOT used: CF injects ~1.1 KB of cdn-cgi/email-decode
# into served HTML (measured 2026-12-18: live 719868 B vs blob 718754 B), so raw
# bytes never match even on a perfectly healthy deploy.
#
# Drill hook: WIG_FRESH_FORCE_MARKER=wig-build:deadbeefcafe forces the stale
# branch. Cadence: host crontab */30. Exit: 0 ok/skipped, 1 stale.
set -uo pipefail
REPO="${WIG_REPO:-/home/rock/.openclaw/workspace/worthitgoods-repo}"
LOGDIR="$REPO/logs"
STATE="$LOGDIR/deploy_fresh.state"
LOG="$LOGDIR/deploy_fresh.log"
GRACE="${WIG_FRESH_GRACE:-1800}"
URL="${WIG_FRESH_URL:-https://worthitgoods.com/}"
ALERT_EVERY="${WIG_FRESH_ALERT_EVERY:-86400}"
cd "$REPO" || exit 1
mkdir -p "$LOGDIR"
ts(){ date '+%F %T'; }
log(){ echo "$(ts) $*" >> "$LOG"; }

accept_markers=()
head_desc="(forced test marker)"
head_age=999999
if [ -n "${WIG_FRESH_FORCE_MARKER:-}" ]; then
  accept_markers+=("$WIG_FRESH_FORCE_MARKER")
else
  timeout 60 git fetch -q origin master || { log "SKIP: git fetch failed (network?)"; exit 0; }
  head_sha=$(git rev-parse origin/master 2>/dev/null) || { log "SKIP: no origin/master"; exit 0; }
  head_age=$(( $(date +%s) - $(git log -1 --format=%ct origin/master) ))
  head_desc=$(git log -1 --format='%h %s' origin/master | cut -c1-80)
  if [ "$head_age" -lt "$GRACE" ]; then
    log "OK: HEAD $head_desc is ${head_age}s old, within ${GRACE}s Pages build grace — skip"
    exit 0
  fi
  # CF Pages runs build.sh server-side on each push and stamps this SHA.
  accept_markers+=("wig-build:${head_sha:0:12}")
fi

# What IS live (cache-buster so CF/browser cache can't fake freshness).
live=$(curl -s --noproxy '*' -m 25 "${URL}?cb=${RANDOM}$$" 2>/dev/null)
if [ -z "$live" ]; then
  log "SKIP: live fetch failed/empty (site down / transient net) — not claiming staleness"
  exit 0
fi
live_marker=$(printf '%s' "$live" | grep -m1 -oE 'wig-build:[0-9a-f]+')

for m in "${accept_markers[@]}"; do
  # NOTE: pure-bash substring test on purpose. `printf|grep -q` exits 141 via
  # SIGPIPE+pipefail even when the match SUCCEEDS (grep quits early on a ~720KB
  # page) — this exact bug made the first drill false-alert on a healthy site.
  if [[ "$live" == *"$m"* ]]; then
    if grep -q stale "$STATE" 2>/dev/null; then log "RECOVERED: live marker now matches $m"; fi
    echo ok > "$STATE"
    exit 0
  fi
done

# Stale. Time-debounce: at most one ping per ALERT_EVERY while broken.
last=$(grep -oE 'alert_ts=[0-9]+' "$STATE" 2>/dev/null | cut -d= -f2)
last=${last:-0}
if [ $(( $(date +%s) - last )) -lt "$ALERT_EVERY" ]; then
  log "STALE (debounced): accepted=[${accept_markers[*]}] live=${live_marker:-NO-MARKER}"
  exit 1
fi

if [ -n "$live_marker" ]; then
  live_line="live is serving an OLDER build: $live_marker"
else
  live_line="live has NO build marker (the stamped build never reached Pages)"
fi
msg="🚨 *WIG deploy STALE* — origin/master pushed but Cloudflare Pages did not ship it.
expected one of: \`${accept_markers[*]}\`
${live_line}
HEAD: ${head_desc} (age $((head_age/60)) min, grace ${GRACE}s passed)
Likely a failing Pages build (build.sh FATAL — e.g. title_guard/blog_lint). Check CF Pages -> deployments, fix the gate, push again. Until it ships, ALL site updates (products/comparisons/blog) 404 live.
Watchdog: scripts/wig_deploy_fresh.sh (*/30 host cron)"
[[ "$head_desc" == *"forced test marker"* ]] && msg="🧪 *[DRILL: forced-marker test — production may be healthy]*"$'\n'"$msg"

if bash scripts/wig_alert.sh "$msg"; then
  log "ALERT SENT: accepted=[${accept_markers[*]}] live=${live_marker:-NO-MARKER}"
else
  log "ALERT SEND FAILED (telegram): accepted=[${accept_markers[*]}]"
fi
echo "stale|alert_ts=$(date +%s)" > "$STATE"   # even on send failure: don't hammer a dead rail
exit 1
