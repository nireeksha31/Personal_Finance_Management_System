"""Formatting helpers for currency, dates, and Jinja templates."""

import calendar
from datetime import date, datetime
from typing import Any, Optional

from config import Config


def currency_symbol(code: str = "INR") -> str:
    return Config.CURRENCIES.get((code or "INR").upper(), {"symbol": "₹"})["symbol"]


def format_money(amount: Any, currency_code: str = "INR") -> str:
    """Format a numeric amount with the currency symbol and two decimals."""
    try:
        num = float(amount or 0)
    except (ValueError, TypeError):
        num = 0.0
    sym = currency_symbol(currency_code)
    sign = "-" if num < 0 else ""
    return f"{sign}{sym}{abs(num):,.2f}"


def month_name(month_num: int) -> str:
    if 1 <= int(month_num) <= 12:
        return calendar.month_name[int(month_num)]
    return str(month_num)


def month_short(month_num: int) -> str:
    if 1 <= int(month_num) <= 12:
        return calendar.month_abbr[int(month_num)]
    return str(month_num)


def format_date_human(iso_str: Optional[str]) -> str:
    """Format ISO date or timestamp into a readable display string."""
    if not iso_str:
        return "—"
    raw = str(iso_str).strip()
    try:
        if len(raw) >= 19:
            return datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %I:%M %p")
        if len(raw) == 10:
            return datetime.strptime(raw, "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        pass
    return raw


def days_until(iso_date: Optional[str]) -> Optional[int]:
    if not iso_date:
        return None
    try:
        target = datetime.strptime(str(iso_date)[:10], "%Y-%m-%d").date()
        return (target - date.today()).days
    except ValueError:
        return None


def month_date_bounds(year: int, month: int) -> tuple[str, str]:
    """Return inclusive ISO (start_date, end_date) for a given month."""
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1).isoformat(), date(year, month, last_day).isoformat()
