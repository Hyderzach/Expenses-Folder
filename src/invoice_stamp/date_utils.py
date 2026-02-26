from __future__ import annotations

from datetime import date, timedelta


def compute_due_monday(today: date | None = None) -> date:
    """Return (today + 14 days), moved forward to next Monday (inclusive)."""
    base = today or date.today()
    target = base + timedelta(days=14)
    days_until_monday = (7 - target.weekday()) % 7
    return target + timedelta(days=days_until_monday)


def format_mmddyyyy(dt: date) -> str:
    return dt.strftime("%m/%d/%Y")
