"""Input validation helpers for forms and API requests."""

import re
from datetime import date, datetime
from typing import Optional

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,32}$")
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def clean_str(value: Optional[str], max_len: int = 255) -> str:
    """Trim whitespace and cap string length."""
    if value is None:
        return ""
    return str(value).strip()[:max_len]


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email or ""))


def is_valid_username(username: str) -> bool:
    return bool(USERNAME_RE.match(username or ""))


def validate_password(password: str) -> Optional[str]:
    """Return error message if password does not meet policy, else None."""
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password):
        return "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one number."
    return None


def parse_positive_float(raw: Optional[str], field_name: str = "Amount") -> tuple[Optional[float], Optional[str]]:
    """Parse a positive finite float."""
    try:
        val = float(str(raw).replace(",", "").strip())
    except (ValueError, TypeError, AttributeError):
        return None, f"{field_name} must be a valid number."
    if val != val or val in (float("inf"), float("-inf")):
        return None, f"{field_name} must be a finite number."
    if val <= 0:
        return None, f"{field_name} must be greater than zero."
    return round(val, 2), None


def parse_non_negative_float(raw: Optional[str], field_name: str = "Value") -> tuple[Optional[float], Optional[str]]:
    """Parse a non-negative finite float."""
    if raw is None or str(raw).strip() == "":
        return 0.0, None
    try:
        val = float(str(raw).replace(",", "").strip())
    except (ValueError, TypeError, AttributeError):
        return None, f"{field_name} must be a valid number."
    if val != val or val in (float("inf"), float("-inf")):
        return None, f"{field_name} must be a finite number."
    if val < 0:
        return None, f"{field_name} cannot be negative."
    return round(val, 2), None


def parse_int_range(
    raw: Optional[str],
    min_val: int,
    max_val: int,
    field_name: str = "Value",
) -> tuple[Optional[int], Optional[str]]:
    """Parse an integer within [min_val, max_val]."""
    try:
        val = int(str(raw).strip())
    except (ValueError, TypeError, AttributeError):
        return None, f"{field_name} must be a whole number."
    if val < min_val or val > max_val:
        return None, f"{field_name} must be between {min_val} and {max_val}."
    return val, None


def parse_iso_date(raw: Optional[str], field_name: str = "Date", required: bool = True) -> tuple[Optional[str], Optional[str]]:
    """Parse YYYY-MM-DD (or common date formats) and normalize to ISO YYYY-MM-DD."""
    text = clean_str(raw, 40)
    if not text:
        if required:
            return None, f"{field_name} is required."
        return None, None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"):
        try:
            dt = datetime.strptime(text, fmt).date()
            return dt.isoformat(), None
        except ValueError:
            continue
    return None, f"{field_name} must be a valid date (YYYY-MM-DD)."


def normalize_hex_color(raw: Optional[str], default: str = "#6366f1") -> str:
    val = clean_str(raw, 10)
    return val if HEX_COLOR_RE.match(val) else default


def allowed_file(filename: str, allowed_extensions: set[str]) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


def safe_date_today() -> str:
    return date.today().isoformat()
