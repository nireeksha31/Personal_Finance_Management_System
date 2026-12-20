"""Viewer access-sharing model: explicit owner-granted read-only permissions."""

from typing import Any, Optional

from database.db import execute, query_all, query_one


def list_viewer_accounts() -> list[dict[str, Any]]:
    """Return active Viewer accounts that Regular Users can explicitly share access with."""
    return [
        dict(r)
        for r in query_all(
            """SELECT u.id, u.username, u.full_name, u.email
               FROM users u
               JOIN roles r ON r.id = u.role_id
               WHERE r.name = 'viewer' AND u.is_active = 1
               ORDER BY u.full_name ASC, u.username ASC"""
        )
    ]


def get_grants_by_owner(owner_id: int) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in query_all(
            """SELECT vp.*, u.username AS viewer_username, u.full_name AS viewer_name, u.email AS viewer_email
               FROM viewer_permissions vp
               JOIN users u ON u.id = vp.viewer_id
               WHERE vp.owner_id = ?
               ORDER BY vp.updated_at DESC""",
            (owner_id,),
        )
    ]


def upsert_viewer_grant(
    owner_id: int,
    viewer_id: int,
    perms: dict[str, int],
    notes: str = "",
) -> None:
    existing = query_one(
        "SELECT id FROM viewer_permissions WHERE owner_id = ? AND viewer_id = ?",
        (owner_id, viewer_id),
    )
    if existing:
        execute(
            """UPDATE viewer_permissions
               SET can_view_dashboard = ?, can_view_transactions = ?, can_view_budgets = ?,
                   can_view_goals = ?, can_view_investments = ?, can_view_insurance = ?,
                   can_view_reports = ?, notes = ?, updated_at = datetime('now')
               WHERE owner_id = ? AND viewer_id = ?""",
            (
                perms.get("can_view_dashboard", 1),
                perms.get("can_view_transactions", 0),
                perms.get("can_view_budgets", 0),
                perms.get("can_view_goals", 0),
                perms.get("can_view_investments", 0),
                perms.get("can_view_insurance", 0),
                perms.get("can_view_reports", 0),
                notes,
                owner_id,
                viewer_id,
            ),
        )
    else:
        execute(
            """INSERT INTO viewer_permissions
               (owner_id, viewer_id, can_view_dashboard, can_view_transactions, can_view_budgets,
                can_view_goals, can_view_investments, can_view_insurance, can_view_reports, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                owner_id,
                viewer_id,
                perms.get("can_view_dashboard", 1),
                perms.get("can_view_transactions", 0),
                perms.get("can_view_budgets", 0),
                perms.get("can_view_goals", 0),
                perms.get("can_view_investments", 0),
                perms.get("can_view_insurance", 0),
                perms.get("can_view_reports", 0),
                notes,
            ),
        )


def revoke_viewer_grant(owner_id: int, grant_id: int) -> bool:
    row = query_one("SELECT id FROM viewer_permissions WHERE id = ? AND owner_id = ?", (grant_id, owner_id))
    if not row:
        return False
    execute("DELETE FROM viewer_permissions WHERE id = ? AND owner_id = ?", (grant_id, owner_id))
    return True


def get_grants_for_viewer(viewer_id: int) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in query_all(
            """SELECT vp.*, u.username AS owner_username, u.full_name AS owner_name,
                      us.currency AS owner_currency
               FROM viewer_permissions vp
               JOIN users u ON u.id = vp.owner_id
               LEFT JOIN user_settings us ON us.user_id = vp.owner_id
               WHERE vp.viewer_id = ? AND u.is_active = 1
               ORDER BY u.full_name ASC""",
            (viewer_id,),
        )
    ]


def get_permission_grant(viewer_id: int, owner_id: int) -> Optional[dict[str, Any]]:
    row = query_one(
        """SELECT vp.*, u.username AS owner_username, u.full_name AS owner_name,
                  us.currency AS owner_currency
           FROM viewer_permissions vp
           JOIN users u ON u.id = vp.owner_id
           LEFT JOIN user_settings us ON us.user_id = vp.owner_id
           WHERE vp.viewer_id = ? AND vp.owner_id = ? AND u.is_active = 1""",
        (viewer_id, owner_id),
    )
    return dict(row) if row else None
