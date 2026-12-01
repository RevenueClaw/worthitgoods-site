#!/usr/bin/env python3
"""12 Days of Worth-It Gifts — daily spotlight digest (Dec 12-23 EST, 2026).

IN-SCRIPT DATE GUARD: outside Dec 12-23 00:00 EST the script no-ops (exit 0).
From Dec 24 00:00 EST onward it permanently no-ops => the cron entry self-disables;
RUN-B cleans the job. Never emails real subscribers when --test is used.

Usage:
  twelve_days_digest.py            # campaign mode: WIG subscriber list via droplet DB
  twelve_days_digest.py --test ADDRESS   # dry-run to a single TEST address only
  twelve_days_digest.py --fake-today 2026-12-15   # guard self-test override
"""
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

DROPLET = "root@161.35.124.231"
AGENTMAIL_ENV = Path.home() / ".openclaw" / "credentials" / "agentmail.env"
SENDER = "support@worthitgoods.com"
FALLBACK_SENDER = "revenueclaw@agentmail.to"


def est_now(fake=None):
    if fake:
        return datetime.fromisoformat(fake).replace(hour=9, tzinfo=timezone.utc) - timedelta(hours=5)
    return datetime.now(timezone.utc) - timedelta(hours=5)


def window_ok(d):
    return d.year == 2026 and d.month == 12 and 12 <= d.day <= 23


def load_items():
    p = Path(__file__).resolve().parent.parent / "_data" / "made_in_usa.json"
    raw = json.loads(p.read_text())
    items = raw.get("products", raw) if isinstance(raw, dict) else raw
    return [i for i in items if i.get("made_in_usa")]


def pick(items, d):
    return items[(d.day - 12) % len(items)]


def get_subscribers():
    """WIG list lives in listmonk on the droplet (Pi5 relay). Discover the list id
    by name at runtime; never hardcode."""
    try:
        lists = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=10", DROPLET,
             "docker exec listmonk-db psql -U listmonk -tAc \"select id, name from lists\""],
            capture_output=True, text=True, timeout=30).stdout
        wid = None
        for line in lists.splitlines():
            if "|" not in line:
                continue
            lid, name = line.split("|", 1)
            if re.search(r"worth", name, re.I):
                wid = lid.strip()
                break
        if not wid:
            print("no WIG list found in listmonk; nothing sent")
            return []
        out = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=10", DROPLET,
             f"docker exec listmonk-db psql -U listmonk -tAc \"select s.email from subscribers s "
             f"join subscriber_lists sl on sl.subscriber_id=s.id "
             f"where sl.list_id={wid} and s.status='enabled'\""],
            capture_output=True, text=True, timeout=30).stdout
        return [l.strip() for l in out.splitlines() if "@" in l]
    except Exception as e:
        print("subscriber fetch failed:", type(e).__name__)
        return []


def send_agentmail(to, subject, html):
    key = None
    for line in AGENTMAIL_ENV.read_text().splitlines():
        m = re.match(r"^(?:AGENTMAIL_API_KEY|AM_KEY)=(.*)$", line.strip())
        if m:
            key = m.group(1).strip('"\'')
    body = json.dumps({"from": SENDER, "to": [to], "subject": subject,
                       "html": html}).encode()
    req = urllib.request.Request("https://api.agentmail.to/v0/emails/send", data=body,
                                 headers={"Authorization": "Bearer " + (key or ""),
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        # retry once from the proven fallback inbox
        body = body.replace(SENDER.encode(), FALLBACK_SENDER.encode())
        req = urllib.request.Request("https://api.agentmail.to/v0/emails/send", data=body,
                                     headers={"Authorization": "Bearer " + (key or ""),
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status


def main():
    args = sys.argv[1:]
    fake = None
    test_addr = None
    if "--fake-today" in args:
        fake = args[args.index("--fake-today") + 1]
    if "--test" in args:
        test_addr = args[args.index("--test") + 1]
    d = est_now(fake)
    if not window_ok(d):
        print(f"OUT-OF-WINDOW ({d:%Y-%m-%d %H:%M} EST): no-op. Active only Dec 12-23 2026 EST; self-disabled from Dec 24.")
        return 0
    items = load_items()
    todays = pick(items, d)
    day = d.day - 11
    subject = f"🎁 12 Days of Worth-It Gifts — Day {day}: {todays['name']}"
    html = (f"<p><strong>Day {day} of our 12 Days of Worth-It Gifts:</strong> {todays['name']}</p>"
            f"<p>{todays.get('verify_note', '')}</p>"
            f"<p>Made in {todays.get('factory_state', 'the USA')} · <a href='https://worthitgoods.com/made-in-usa/'>See all 🇺🇸 Made-in-USA picks</a></p>"
            f"<p style='color:#777;font-size:12px'>WorthItGoods · reply STOP to unsubscribe</p>")
    if test_addr:
        st = send_agentmail(test_addr, "[TEST] " + subject, html)
        print(f"TEST send to {test_addr}: HTTP {st}")
        return 0
    subs = get_subscribers()
    if not subs:
        print("no subscribers resolved; nothing sent")
        return 0
    sent = failed = 0
    for addr in subs:
        try:
            send_agentmail(addr, subject, html)
            sent += 1
        except Exception as e:
            failed += 1
            print("send failed for one recipient:", type(e).__name__)
    print(f"day {day} digest: sent={sent} failed={failed} of {len(subs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
