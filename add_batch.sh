#!/usr/bin/env bash
# add_batch.sh – safely prepend a new batch of products (jq-free)
# Usage: ./add_batch.sh path/to/new_batch.json
set -euo pipefail

# --- Secrets (owner fix 2026-12-08) -------------------------------------------
# Source the workspace .env so OPENROUTER_API_KEY is present for the diversity
# pre-flight — regardless of how this script is invoked (weekly cron wrapper,
# gift-batch flow, manual). Refuse to publish un-gated otherwise.
ENV_FILE="${WIG_ENV_FILE:-/home/rock/.openclaw/workspace/.env}"
if [[ -f "$ENV_FILE" ]]; then
  set -a; . "$ENV_FILE"; set +a
fi
if [[ -z "${OPENROUTER_API_KEY:-}" && -z "${LLM_API_KEY:-}" ]]; then
  echo "❌ OPENROUTER_API_KEY/LLM_API_KEY not set — refusing to publish un-gated (diversity pre-flight would fail open). Set it in $ENV_FILE." >&2
  exit 1
fi

PRODUCTS_FILE="data/sample_products.json"
if [[ $# -ne 1 ]]; then
  echo "Usage: $0 path/to/new_batch.json" >&2
  exit 1
fi
NEW_BATCH="$1"
if [[ ! -f "$NEW_BATCH" ]]; then
  echo "New batch file not found: $NEW_BATCH" >&2
  exit 1
fi
# Validate JSONs (python, no jq dependency)
python3 - "$NEW_BATCH" <<'PY'
import json,sys
try:
    json.load(open(sys.argv[1]))
except Exception as e:
    print(f"❌ New batch JSON malformed: {e}", file=sys.stderr)
    sys.exit(1)
PY
if [[ ! -f "$PRODUCTS_FILE" ]]; then
  echo "Existing products file missing: $PRODUCTS_FILE" >&2
  exit 1
fi
python3 - "$PRODUCTS_FILE" <<'PY'
import json,sys
try:
    json.load(open(sys.argv[1]))
except Exception as e:
    print(f"❌ Existing products JSON malformed: {e}", file=sys.stderr)
    sys.exit(1)
PY

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Diversity pre-flight gate (owner fix 2026-12-08): model-assisted near-duplicate
# clustering + commodity exclusion + deterministic quality-gate recap. Blocks
# the merge if violations remain; weekly curation AND gift-batch publishing both
# run through this script, so both flows are gated.
PREFLIGHT_SCRIPT="$SCRIPT_DIR/scripts/diversity_preflight.py"
if [[ -f "$PREFLIGHT_SCRIPT" ]]; then
  echo "🛡️  Running diversity preflight..."
  if ! python3 "$PREFLIGHT_SCRIPT" "$NEW_BATCH"; then
    echo "❌ Diversity preflight BLOCKED this batch — see report above. No products were added."
    exit 1
  fi
  echo "✅ Diversity preflight passed"
fi

# Validation gate: each record must describe the same product it links to.
VALIDATE_SCRIPT="$SCRIPT_DIR/scripts/validate_product_record.py"
FILTER_SCRIPT="$SCRIPT_DIR/scripts/filter_valid_products.py"
VALID_BATCH="${NEW_BATCH}.valid"
if [[ -f "$VALIDATE_SCRIPT" && -f "$FILTER_SCRIPT" ]]; then
  echo "Running validation gate..."
  python3 "$FILTER_SCRIPT" "$NEW_BATCH" "$VALID_BATCH"
  if [[ ! -s "$VALID_BATCH" ]]; then
    echo "Validation gate rejected every product in this batch — nothing to add"
    exit 1
  fi
  NEW_BATCH="$VALID_BATCH"
fi

# AUTO-DEDUP: Check each new product against existing products
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEDUP_SCRIPT="$SCRIPT_DIR/scripts/check_dedup.py"
if [[ -f "$DEDUP_SCRIPT" ]]; then
  echo "🔍 Checking new batch for duplicates..."
  set +e
  DUP_OUT=$(python3 "$DEDUP_SCRIPT" "$NEW_BATCH" "$PRODUCTS_FILE" 2>&1)
  DUP_RC=$?
  set -e
  if [[ $DUP_RC -eq 1 ]]; then
    echo "$DUP_OUT"
    echo "❌ Duplicates found — remove them before adding batch"
    exit 1
  elif [[ -n "$DUP_OUT" && "$DUP_OUT" != OK* ]]; then
    echo "$DUP_OUT"
  fi
  echo "✅ No duplicates detected"
fi

# Merge – prepend (python, no jq dependency)
TMP="${PRODUCTS_FILE}.tmp"
python3 - "$NEW_BATCH" "$PRODUCTS_FILE" "$TMP" <<'PY'
import json,sys
new=json.load(open(sys.argv[1]))
prod=json.load(open(sys.argv[2]))
merged=new+prod
json.dump(merged,open(sys.argv[3],'w'),indent=2)
print(f"✅ Prepended {len(new)} new products to {sys.argv[2]}")
PY
mv "$TMP" "$PRODUCTS_FILE"

# Optional local build if script exists
if [[ -x ./build.sh ]]; then
  echo "🚧 Running local build..."
  # 2026-12-18 (deploy rail fix): a non-zero build.sh here used to only echo and
  # die with the caller's chain — exactly how the Dec-13 Pages outage went unseen.
  # Now: capture the log, ping Telegram, still exit non-zero.
  BUILD_LOG="logs/last_build.log"
  mkdir -p logs
  # rc MUST be captured via `|| rc=$?` — with `if ! cmd; then rc=$?`, $? is the
  # negated condition (always 0) and a failing build would exit the whole chain 0.
  rc=0
  build_out=$(./build.sh 2>&1) || rc=$?
  if [ $rc -ne 0 ]; then
    printf '%s\n' "$build_out" > "$BUILD_LOG"
    echo "❌ build.sh FAILED (rc=$rc) — full log: $BUILD_LOG" >&2
    if [[ -f "$SCRIPT_DIR/scripts/wig_alert.sh" ]]; then
      tail_lines=$(printf '%s\n' "$build_out" | tail -8)
      bash "$SCRIPT_DIR/scripts/wig_alert.sh" "🚨 *WIG build.sh FAILED* rc=$rc in add_batch.sh — NO commit/push/deploy will happen for batch $NEW_BATCH.
\`\`\`
$tail_lines
\`\`\`
Head: $(git rev-parse --short HEAD 2>/dev/null) · $(date '+%F %T')" || echo "WARN: alert send failed" >&2
    fi
    exit "$rc"
  fi
  printf '%s\n' "$build_out" > "$BUILD_LOG"
  echo "✅ Build finished"
fi
