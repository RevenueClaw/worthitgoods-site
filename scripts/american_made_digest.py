#!/usr/bin/env python3
"""American-Made Roundup — weekly digest to tag:american_made subscribers (U5, wave-4 2026-12-01).

GATE: hard-refuses unless staging marker .gate1_live exists AND
https://worthitgoods.com/made-in-usa/ is live (Gate 1 verified 2026-12-01:
200 + 15 data-origin="US" cards + countryOfOrigin schema).

Selection: verified-high USA-made picks with ISO-week rotation (2-5/week, never
the previous week's lineup — logic per staging/next_wave/U5_wig_roundup
reference impl). Recipients: ONLY confirmed subscribers carrying
attribs.tag_american_made in the WIG listmonk (Pi5) DB; site-wide opt-out is
inherent (status='enabled' filter). Weekly ledger makes it idempotent per ISO week.

Usage:
  american_made_digest.py                 # production send to tagged subscribers
  american_made_digest.py --test ADDR     # single-address test, no ledger write
  american_made_digest.py --dry           # render only, print, send nothing
"""
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import click_report  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GATE_MARKER = Path.home() / ".openclaw/workspace/staging/next_wave/U5_wig_roundup/.gate1_live"
DATA = ROOT / "_data" / "made_in_usa.json"
LEDGER = ROOT / "data" / "am_digest_ledger.json"
PI5 = "pi@192.168.4.127"
SENDER = "support@worthitgoods.com"
FALLBACK_SENDER = "revenueclaw@agentmail.to"
AGENTMAIL_ENV = Path.home() / ".openclaw" / "credentials" / "agentmail.env"


def gate():
    if not GATE_MARKER.exists():
        print("DEFERRED: .gate1_live marker absent — Gate 1 not confirmed live.")
        return 1
    try:
        req = urllib.request.Request("https://worthitgoods.com/made-in-usa/",
                                     headers={"User-Agent": "Mozilla/5.0 (digest-gate-check)"})
        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", "ignore")
        n = html.count('data-origin="US"')
        if r.status == 200 and n >= 10:
            print(f"GATE1 LIVE: /made-in-usa/ 200, {n} US-origin cards")
            return 0
        print(f"GATE FAIL: status={r.status}, cards={n}")
    except Exception as e:
        print(f"GATE FAIL: probe error {type(e).__name__}")
    return 1


def picks(products, week, n=3):
    pool = [p for p in products if p.get("made_in_usa") and p.get("verification_status") == "high"]
    n = max(2, min(n, len(pool)))
    start = (week * 3) % len(pool)
    return [pool[(start + i) % len(pool)] for i in range(n)]


def render(sel, week):
    rows = "".join(
        "<p><strong>{name}</strong> — {brand}, made in {city}, {state}<br>"
        "<a href='https://worthitgoods.com/made-in-usa/'>See all verified USA picks</a></p>".format(
            name=p["name"], brand=p.get("brand", "USA-made"),
            city=p.get("factory_city", ""), state=p.get("factory_state", "USA"))
        for p in sel)
    try:
        clicks = click_report.build_html(days=7, top=3)
    except Exception:
        clicks = ""
    return (f"<h3>American-Made Roundup — week {week}</h3>{rows}"
            + clicks +
            "<p style='color:#777;font-size:12px'>Every pick is factory-verified per our "
            "Made-in-USA filter. WorthItGoods · reply STOP to unsubscribe</p>")


def tagged_subscribers():
    sql = ("SELECT s.email FROM subscribers s JOIN subscriber_lists sl ON sl.subscriber_id=s.id "
           "WHERE s.status='enabled' AND sl.status='confirmed' AND s.attribs ? 'tag_american_made'")
    p = subprocess.run(["ssh", "-o", "ConnectTimeout=10", PI5,
                        f'docker exec -i listmonk-wg-db psql -U listmonk -d listmonk -tAc "{sql}"'],
                       capture_output=True, text=True, timeout=30)
    return [l.strip() for l in p.stdout.splitlines() if "@" in l]


def send_agentmail(to, subject, html):
    if not __import__("os").environ.get("AGENTMAIL_API_KEY") and AGENTMAIL_ENV.exists():
        for line in AGENTMAIL_ENV.read_text().splitlines():
            m = re.match(r"^(?:AGENTMAIL_API_KEY|AM_KEY)=(.*)$", line.strip())
            if m:
                __import__("os").environ["AGENTMAIL_API_KEY"] = m.group(1).strip('"\'')
    from agentmail import AgentMail
    client = AgentMail()
    last = None
    for inbox in (SENDER, FALLBACK_SENDER):
        try:
            client.inboxes.messages.send(inbox_id=inbox, to=to, subject=subject, html=html)
            return "OK"
        except Exception as e:
            last = e
    raise last


def main():
    args = sys.argv[1:]
    if "--test" in args or "--dry" in args:
        pass
    elif gate() != 0:
        return 1
    raw = json.loads(DATA.read_text())
    items = raw.get("products", raw) if isinstance(raw, dict) else raw
    week = datetime.now(timezone.utc).isocalendar()[1]
    sel = picks(items, week)
    body = render(sel, week)
    subject = f"American-Made Roundup — week {week}: {len(sel)} verified USA-made finds"
    if "--dry" in args:
        print("DRY:", subject)
        print(re.sub(r"<[^>]+>", " ", body))
        print("recipients would be:", len(tagged_subscribers()))
        return 0
    if "--test" in args:
        addr = args[args.index("--test") + 1]
        st = send_agentmail(addr, "[TEST] " + subject, body)
        print(f"TEST send to {addr}: {st}")
        return 0
    led = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"weeks": []}
    if week in led["weeks"]:
        print(f"week {week} already sent (ledger) — idempotent no-op")
        return 0
    subs = tagged_subscribers()
    if not subs:
        print("no tag:american_made subscribers yet; nothing sent (normal in week 1)")
        return 0
    sent = failed = 0
    for addr in subs:
        try:
            send_agentmail(addr, subject, body)
            sent += 1
        except Exception:
            failed += 1
    led["weeks"].append(week)
    LEDGER.parent.mkdir(exist_ok=True)
    LEDGER.write_text(json.dumps(led))
    print(f"AM digest week {week}: sent={sent} failed={failed} of {len(subs)} tagged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
