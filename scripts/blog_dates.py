#!/usr/bin/env python3
"""Shared date normalization for the WIG blog pipeline (2026-12-01).

All post dates are normalized internally to ISO YYYY-MM-DD for strict
reverse-chronological sorting; display formatting happens at render time.
Gate rule: publish_date <= TODAY (America/New_York) — future-dated cards are
deferred to blog_scheduled/ and released by the 00:55 EST cron.
"""
import re
from datetime import datetime, date

try:
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover
    _TZ = None

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def today_est() -> str:
    return datetime.now(_TZ).date().isoformat() if _TZ else date.today().isoformat()


def parse_date(text):
    """Parse the date strings the blog uses into ISO YYYY-MM-DD, else None."""
    if not text:
        return None
    s = str(text).strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    # "Thursday, November 17, 2026" / "November 17, 2026" / "Nov 17, 2026"
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s)
    if m:
        mo = _MONTHS.get(m.group(1).lower())
        if mo:
            try:
                return date(int(m.group(3)), mo, int(m.group(2))).isoformat()
            except ValueError:
                pass
    # "July 2026" -> first of month (approximate; still sortable)
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{4})", s)
    if m:
        mo = _MONTHS.get(m.group(1).lower())
        if mo:
            return f"{int(m.group(2)):04d}-{mo:02d}-01"
    return None


def fmt_display(iso: str) -> str:
    """ISO -> 'November 17, 2026' for rendering."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
    if not m:
        return iso or ""
    names = ["", "January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]
    return f"{names[int(m.group(2))]} {int(m.group(3))}, {m.group(1)}"


def is_future(iso: str) -> bool:
    return bool(iso) and iso > today_est()
