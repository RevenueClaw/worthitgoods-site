#!/bin/bash
# Shared Telegram alert helper for WorthItGoods watchdogs (added 2026-12-18).
# Token source: gateway config ~/.openclaw/openclaw.json channels.telegram.botToken
# (@RockLobsterClaw_bot). NEVER hardcode the token into git-tracked files — the
# Nov-2026 canary pinned one into a script, it got revoked, and every alert after
# that died silently with HTTP 401. This helper checks the API response.
set -uo pipefail
MSG="${1:?usage: wig_alert.sh <text> [disable-markdown]}"
CHAT="${WIG_ALERT_CHAT:-8645083973}"

TOK="${WIG_TG_BOT:-}"
if [ -z "$TOK" ]; then
  TOK=$(python3 - <<'PY'
import json, os
try:
    d = json.load(open(os.path.expanduser("~/.openclaw/openclaw.json")))
    t = (d.get("channels") or {}).get("telegram") or {}
    tok = t.get("botToken", "") or next(
        (v.get("botToken", "") for v in t.values()
         if isinstance(v, dict) and v.get("botToken")), "")
    print(tok)
except Exception:
    pass
PY
)
fi
[ -n "$TOK" ] || { echo "wig_alert: no bot token found (env WIG_TG_BOT or gateway config)" >&2; exit 1; }

resp=$(curl -s --noproxy '*' -m 20 -X POST \
  "https://api.telegram.org/bot${TOK}/sendMessage" \
  -d chat_id="$CHAT" \
  ${2:+-d disable_web_page_preview=true} \
  -d parse_mode=Markdown \
  --data-urlencode "text=$MSG" 2>/dev/null)
if printf '%s' "$resp" | grep -q '"ok":true'; then
  exit 0
fi
if printf '%s' "$resp" | grep -qi 'parse entities\|can.t parse'; then
  # Markdown entity collision (stray <, [, backticks in logs) — resend as plain text.
  resp=$(curl -s --noproxy '*' -m 20 -X POST \
    "https://api.telegram.org/bot${TOK}/sendMessage" \
    -d chat_id="$CHAT" --data-urlencode "text=$MSG" 2>/dev/null)
  printf '%s' "$resp" | grep -q '"ok":true' && exit 0
fi
echo "wig_alert: telegram send failed: ${resp:-<empty response>}" >&2
exit 1
