"""Authentication, user, role, and settings data access."""

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from werkzeug.security import check_password_hash, generate_password_hash

from database.db import execute, get_db, query_all, query_one
from database.seed import seed_user_defaults


def get_user_by_id(user_id: int) -> Optional[dict[str, Any]]:
    row = query_one(
        """SELECT u.*, r.name AS role_name, r.display_name AS role_display_name
           FROM users u
           JOIN roles r ON r.id = u.role_id
           WHERE u.id = ?""",
        (user_id,),
    )
    return dict(row) if row else None


def get_user_by_login(identifier: str) -> Optional[dict[str, Any]]:
    """Lookup user by username or email (case-insensitive)."""
    row = query_one(
        """SELECT u.*, r.name AS role_name, r.display_name AS role_display_name
           FROM users u
           JOIN roles r ON r.id = u.role_id
           WHERE lower(u.username) = lower(?) OR lower(u.email) = lower(?)""",
        (identifier, identifier),
    )
    return dict(row) if row else None


def get_user_by_email(email: str) -> Optional[dict[str, Any]]:
    row = query_one(
        """SELECT u.*, r.name AS role_name, r.display_name AS role_display_name
           FROM users u
           JOIN roles r ON r.id = u.role_id
           WHERE lower(u.email) = lower(?)""",
        (email,),
    )
    return dict(row) if row else None


def get_role_by_name(name: str) -> Optional[dict[str, Any]]:
    row = query_one("SELECT * FROM roles WHERE name = ?", (name,))
    return dict(row) if row else None


def get_all_roles() -> list[dict[str, Any]]:
    return [dict(r) for r in query_all("SELECT * FROM roles ORDER BY id")]


def create_user(
    username: str,
    email: str,
    password: str,
    full_name: str,
    phone: str = "",
    role_name: str = "regular_user",
) -> int:
    """Create a new user with hashed password and default settings."""
    role = get_role_by_name(role_name)
    if not role:
        raise ValueError(f"Unknown role: {role_name}")
    db = get_db()
    cur = db.execute(
        """INSERT INTO users (username, email, password_hash, full_name, phone, role_id, is_active)
           VALUES (?, ?, ?, ?, ?, ?, 1)""",
        (username.strip(), email.strip().lower(), generate_password_hash(password), full_name.strip(), phone.strip(), role["id"]),
    )
    user_id = int(cur.lastrowid)
    if role_name == "regular_user":
        seed_user_defaults(db, user_id)
    else:
        db.execute(
            "INSERT OR IGNORE INTO user_settings (user_id, currency, theme, budget_warning_percent) VALUES (?, 'INR', 'light', 80)",
            (user_id,),
        )
    db.commit()
    return user_id


def verify_password(user: dict[str, Any], password: str) -> bool:
    return check_password_hash(user["password_hash"], password)


def update_last_login(user_id: int) -> None:
    execute("UPDATE users SET last_login_at = datetime('now') WHERE id = ?", (user_id,))


def update_profile(user_id: int, full_name: str, email: str, phone: str) -> None:
    execute(
        """UPDATE users
           SET full_name = ?, email = ?, phone = ?, updated_at = datetime('now')
           WHERE id = ?""",
        (full_name.strip(), email.strip().lower(), phone.strip(), user_id),
    )


def update_password(user_id: int, new_password: str) -> None:
    execute(
        """UPDATE users
           SET password_hash = ?, updated_at = datetime('now')
           WHERE id = ?""",
        (generate_password_hash(new_password), user_id),
    )


def get_user_settings(user_id: int) -> dict[str, Any]:
    row = query_one("SELECT * FROM user_settings WHERE user_id = ?", (user_id,))
    if not row:
        execute(
            "INSERT OR IGNORE INTO user_settings (user_id) VALUES (?)",
            (user_id,),
        )
        row = query_one("SELECT * FROM user_settings WHERE user_id = ?", (user_id,))
    return dict(row) if row else {
        "currency": "INR",
        "theme": "light",
        "budget_warning_percent": 80,
        "notify_budget": 1,
        "notify_reminders": 1,
        "notify_insurance": 1,
        "notify_goals": 1,
        "financial_year_start_month": 4,
        "monthly_income_target": 0,
        "allocation_method": "50/30/20",
    }


def update_user_settings(user_id: int, data: dict[str, Any]) -> None:
    execute(
        """UPDATE user_settings
           SET currency = ?, theme = ?, budget_warning_percent = ?,
               notify_budget = ?, notify_reminders = ?, notify_insurance = ?, notify_goals = ?,
               financial_year_start_month = ?, monthly_income_target = ?, allocation_method = ?,
               updated_at = datetime('now')
           WHERE user_id = ?""",
        (
            data["currency"],
            data["theme"],
            int(data["budget_warning_percent"]),
            int(data["notify_budget"]),
            int(data["notify_reminders"]),
            int(data["notify_insurance"]),
            int(data["notify_goals"]),
            int(data["financial_year_start_month"]),
            float(data["monthly_income_target"]),
            data["allocation_method"],
            user_id,
        ),
    )


def update_user_theme(user_id: int, theme: str) -> None:
    if theme not in ("light", "dark", "system"):
        return
    execute(
        "UPDATE user_settings SET theme = ?, updated_at = datetime('now') WHERE user_id = ?",
        (theme, user_id),
    )


def create_password_reset_token(user_id: int, token_hash: str, expiry_minutes: int = 30) -> None:
    # Invalidate older unused tokens for this user
    execute("DELETE FROM password_reset_tokens WHERE user_id = ? AND used_at IS NULL", (user_id,))
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=expiry_minutes)).strftime("%Y-%m-%d %H:%M:%S")
    execute(
        "INSERT INTO password_reset_tokens (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
        (user_id, token_hash, expires_at),
    )


def get_valid_reset_token(token_hash: str) -> Optional[dict[str, Any]]:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    row = query_one(
        """SELECT t.*, u.username, u.email, u.full_name, u.is_active
           FROM password_reset_tokens t
           JOIN users u ON u.id = t.user_id
           WHERE t.token_hash = ? AND t.used_at IS NULL AND t.expires_at >= ?""",
        (token_hash, now_str),
    )
    return dict(row) if row else None


def mark_reset_token_used(token_id: int) -> None:
    execute("UPDATE password_reset_tokens SET used_at = datetime('now') WHERE id = ?", (token_id,))


def get_app_setting(key: str, default: str = "") -> str:
    row = query_one("SELECT value FROM app_settings WHERE key = ?", (key,))
    return str(row["value"]) if row else default


def get_all_app_settings_map() -> dict[str, str]:
    rows = query_all("SELECT key, value FROM app_settings")
    return {r["key"]: str(r["value"]) for r in rows}
