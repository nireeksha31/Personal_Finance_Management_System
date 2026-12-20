"""Admin data access: strictly non-private system metrics, user management, default categories, audit logs, app settings."""

from datetime import date, timedelta
from typing import Any, Optional

from database.db import execute, query_all, query_one


def get_system_statistics() -> dict[str, Any]:
    """Return aggregate system statistics WITHOUT exposing any user's private financial amounts or descriptions."""
    users_row = query_one(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END), 0) AS active,
                  COALESCE(SUM(CASE WHEN is_active = 0 THEN 1 ELSE 0 END), 0) AS inactive
           FROM users"""
    )
    role_rows = [
        dict(r)
        for r in query_all(
            """SELECT r.name, r.display_name, COUNT(u.id) AS cnt
               FROM roles r
               LEFT JOIN users u ON u.role_id = r.id
               GROUP BY r.id ORDER BY r.id"""
        )
    ]
    cats_row = query_one("SELECT COUNT(*) AS cnt FROM categories WHERE is_default = 1")
    imports_row = query_one("SELECT COUNT(*) AS cnt FROM bank_statement_imports")
    audits_row = query_one("SELECT COUNT(*) AS cnt FROM audit_logs")
    tx_count_row = query_one("SELECT COUNT(*) AS cnt FROM transactions")
    shares_row = query_one("SELECT COUNT(*) AS cnt FROM viewer_permissions")

    # Last 7 days audit activity
    today = date.today()
    labels, counts = [], []
    for i in range(6, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        row = query_one("SELECT COUNT(*) AS cnt FROM audit_logs WHERE date(created_at) = ?", (d,))
        labels.append((today - timedelta(days=i)).strftime("%d %b"))
        counts.append(int(row["cnt"]))

    recent_logs = [
        dict(r)
        for r in query_all("SELECT * FROM audit_logs ORDER BY created_at DESC, id DESC LIMIT 10")
    ]
    recent_users = [
        dict(r)
        for r in query_all(
            """SELECT u.id, u.username, u.full_name, u.email, u.is_active, u.created_at, u.last_login_at,
                      r.name AS role_name, r.display_name AS role_display_name
               FROM users u JOIN roles r ON r.id = u.role_id
               ORDER BY u.created_at DESC, u.id DESC LIMIT 6"""
        )
    ]

    return {
        "total_users": int(users_row["total"]),
        "active_users": int(users_row["active"]),
        "inactive_users": int(users_row["inactive"]),
        "default_categories": int(cats_row["cnt"]),
        "total_imports": int(imports_row["cnt"]),
        "total_audit_logs": int(audits_row["cnt"]),
        "total_transactions_count": int(tx_count_row["cnt"]),
        "active_viewer_shares": int(shares_row["cnt"]),
        "role_distribution": role_rows,
        "activity_chart": {"labels": labels, "counts": counts},
        "recent_logs": recent_logs,
        "recent_users": recent_users,
    }


def list_users(search: str = "", role_filter: str = "", status_filter: str = "") -> list[dict[str, Any]]:
    where = ["1=1"]
    params: list[Any] = []
    if search:
        like = f"%{search}%"
        where.append("(u.username LIKE ? OR u.full_name LIKE ? OR u.email LIKE ?)")
        params.extend([like, like, like])
    if role_filter:
        where.append("r.name = ?")
        params.append(role_filter)
    if status_filter == "active":
        where.append("u.is_active = 1")
    elif status_filter == "inactive":
        where.append("u.is_active = 0")

    rows = query_all(
        f"""SELECT u.id, u.username, u.email, u.full_name, u.phone, u.is_active, u.last_login_at,
                   u.created_at, u.updated_at, r.id AS role_id, r.name AS role_name, r.display_name AS role_display_name
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE {' AND '.join(where)}
            ORDER BY u.created_at DESC, u.id DESC""",
        params,
    )
    return [dict(r) for r in rows]


def get_user_admin_detail(user_id: int) -> Optional[dict[str, Any]]:
    """Return user account metadata & non-private counts only (no amounts or private records)."""
    row = query_one(
        """SELECT u.id, u.username, u.email, u.full_name, u.phone, u.is_active, u.last_login_at,
                  u.created_at, u.updated_at, r.id AS role_id, r.name AS role_name, r.display_name AS role_display_name
           FROM users u
           JOIN roles r ON r.id = u.role_id
           WHERE u.id = ?""",
        (user_id,),
    )
    if not row:
        return None
    detail = dict(row)
    # Non-private account activity metadata
    detail["audit_history"] = [
        dict(a)
        for a in query_all(
            "SELECT * FROM audit_logs WHERE actor_user_id = ? OR (target_type = 'user' AND target_id = ?) ORDER BY created_at DESC LIMIT 20",
            (user_id, str(user_id)),
        )
    ]
    detail["import_count"] = int(query_one("SELECT COUNT(*) AS cnt FROM bank_statement_imports WHERE user_id = ?", (user_id,))["cnt"])
    detail["shared_grants_count"] = int(
        query_one("SELECT COUNT(*) AS cnt FROM viewer_permissions WHERE owner_id = ? OR viewer_id = ?", (user_id, user_id))["cnt"]
    )
    return detail


def set_user_active_status(user_id: int, is_active: bool) -> None:
    execute(
        "UPDATE users SET is_active = ?, updated_at = datetime('now') WHERE id = ?",
        (1 if is_active else 0, user_id),
    )


def set_user_role(user_id: int, role_id: int) -> None:
    execute(
        "UPDATE users SET role_id = ?, updated_at = datetime('now') WHERE id = ?",
        (role_id, user_id),
    )


def list_default_categories() -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in query_all(
            "SELECT * FROM categories WHERE is_default = 1 ORDER BY type ASC, name ASC"
        )
    ]


def add_default_category(name: str, cat_type: str, allocation_bucket: str, icon: str, color: str) -> int:
    return execute(
        """INSERT INTO categories (name, type, allocation_bucket, icon, color, is_default, user_id)
           VALUES (?, ?, ?, ?, ?, 1, NULL)""",
        (name.strip(), cat_type, allocation_bucket, icon, color),
    )


def update_default_category(cat_id: int, name: str, cat_type: str, allocation_bucket: str, icon: str, color: str) -> bool:
    row = query_one("SELECT id FROM categories WHERE id = ? AND is_default = 1", (cat_id,))
    if not row:
        return False
    execute(
        """UPDATE categories
           SET name = ?, type = ?, allocation_bucket = ?, icon = ?, color = ?
           WHERE id = ? AND is_default = 1""",
        (name.strip(), cat_type, allocation_bucket, icon, color, cat_id),
    )
    return True


def delete_default_category(cat_id: int) -> bool:
    row = query_one("SELECT id FROM categories WHERE id = ? AND is_default = 1", (cat_id,))
    if not row:
        return False
    used = query_one(
        """SELECT 1 FROM transactions WHERE category_id = ?
           UNION SELECT 1 FROM income WHERE category_id = ?
           UNION SELECT 1 FROM expenses WHERE category_id = ?
           LIMIT 1""",
        (cat_id, cat_id, cat_id),
    )
    if used:
        raise ValueError("Cannot delete a default category that is referenced by transactions.")
    execute("DELETE FROM categories WHERE id = ? AND is_default = 1", (cat_id,))
    return True


def get_audit_logs_paginated(search: str = "", action: str = "", page: int = 1, per_page: int = 25) -> dict[str, Any]:
    where = ["1=1"]
    params: list[Any] = []
    if search:
        like = f"%{search}%"
        where.append("(actor_username LIKE ? OR action LIKE ? OR details LIKE ? OR target_id LIKE ?)")
        params.extend([like, like, like, like])
    if action:
        where.append("action = ?")
        params.append(action)

    where_sql = " AND ".join(where)
    total = int(query_one(f"SELECT COUNT(*) AS cnt FROM audit_logs WHERE {where_sql}", params)["cnt"])
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, pages))
    offset = (page - 1) * per_page

    rows = [
        dict(r)
        for r in query_all(
            f"SELECT * FROM audit_logs WHERE {where_sql} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            params + [per_page, offset],
        )
    ]
    actions = [r["action"] for r in query_all("SELECT DISTINCT action FROM audit_logs ORDER BY action ASC")]
    return {"items": rows, "total": total, "page": page, "pages": pages, "actions": actions}


def get_all_app_settings() -> list[dict[str, Any]]:
    return [dict(r) for r in query_all("SELECT * FROM app_settings ORDER BY key ASC")]


def update_app_setting(key: str, value: str, admin_user_id: int) -> None:
    execute(
        """UPDATE app_settings
           SET value = ?, updated_by = ?, updated_at = datetime('now')
           WHERE key = ?""",
        (value, admin_user_id, key),
    )
