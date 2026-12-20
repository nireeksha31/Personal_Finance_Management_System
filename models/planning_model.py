"""Planning & wealth models: budgets, savings goals, investments, mutual funds, insurance, allocations, reminders, notifications, reports."""

from datetime import date, timedelta
from typing import Any, Optional

from database.db import execute, get_db, query_all, query_one
from utils.formatting import days_until, month_date_bounds, month_short


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------
def get_budgets_with_usage(user_id: int, year: int, month: int, default_warning: int = 80) -> list[dict[str, Any]]:
    start_d, end_d = month_date_bounds(year, month)
    rows = query_all(
        """SELECT b.*, c.name AS category_name, c.color AS category_color, c.icon AS category_icon
           FROM budgets b
           LEFT JOIN categories c ON c.id = b.category_id
           WHERE b.user_id = ? AND b.year = ? AND b.month = ?
           ORDER BY b.category_id IS NULL DESC, b.name ASC""",
        (user_id, year, month),
    )
    items = []
    for r in rows:
        if r["category_id"] is None:
            sp_row = query_one(
                "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE user_id = ? AND expense_date BETWEEN ? AND ?",
                (user_id, start_d, end_d),
            )
        else:
            sp_row = query_one(
                "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE user_id = ? AND category_id = ? AND expense_date BETWEEN ? AND ?",
                (user_id, r["category_id"], start_d, end_d),
            )
        spent = float(sp_row["total"])
        limit_amt = float(r["amount"])
        remaining = limit_amt - spent
        pct = round((spent / limit_amt * 100), 1) if limit_amt > 0 else 0.0
        warn_pct = int(r["warning_percent"]) if r["warning_percent"] is not None else int(default_warning)
        if pct >= 100:
            state = "exceeded"
        elif pct >= warn_pct:
            state = "warning"
        else:
            state = "healthy"
        item = dict(r)
        item.update(
            {
                "spent": round(spent, 2),
                "remaining": round(remaining, 2),
                "percent": pct,
                "effective_warning": warn_pct,
                "state": state,
            }
        )
        items.append(item)
    return items


def add_budget(
    user_id: int,
    category_id: Optional[int],
    name: str,
    amount: float,
    month: int,
    year: int,
    warning_percent: Optional[int],
    notes: str = "",
) -> int:
    return execute(
        """INSERT INTO budgets (user_id, category_id, name, amount, month, year, warning_percent, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, category_id, name, amount, month, year, warning_percent, notes),
    )


def update_budget(
    user_id: int,
    budget_id: int,
    category_id: Optional[int],
    name: str,
    amount: float,
    month: int,
    year: int,
    warning_percent: Optional[int],
    notes: str = "",
) -> bool:
    row = query_one("SELECT id FROM budgets WHERE id = ? AND user_id = ?", (budget_id, user_id))
    if not row:
        return False
    execute(
        """UPDATE budgets
           SET category_id = ?, name = ?, amount = ?, month = ?, year = ?, warning_percent = ?,
               notes = ?, updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (category_id, name, amount, month, year, warning_percent, notes, budget_id, user_id),
    )
    return True


def delete_budget(user_id: int, budget_id: int) -> bool:
    row = query_one("SELECT id FROM budgets WHERE id = ? AND user_id = ?", (budget_id, user_id))
    if not row:
        return False
    execute("DELETE FROM budgets WHERE id = ? AND user_id = ?", (budget_id, user_id))
    return True


# ---------------------------------------------------------------------------
# Savings Goals & Contributions
# ---------------------------------------------------------------------------
def get_goals(user_id: int) -> list[dict[str, Any]]:
    rows = query_all(
        """SELECT * FROM savings_goals
           WHERE user_id = ?
           ORDER BY CASE status WHEN 'active' THEN 1 WHEN 'paused' THEN 2 ELSE 3 END, target_date ASC, id DESC""",
        (user_id,),
    )
    items = []
    for r in rows:
        item = dict(r)
        target = float(r["target_amount"])
        saved = float(r["current_saved_amount"])
        item["remaining"] = round(max(0.0, target - saved), 2)
        item["percent"] = min(100.0, round((saved / target * 100), 1)) if target > 0 else 0.0
        item["days_left"] = days_until(r["target_date"])
        contribs = query_all(
            """SELECT * FROM savings_contributions
               WHERE goal_id = ? AND user_id = ?
               ORDER BY contribution_date DESC, id DESC LIMIT 10""",
            (r["id"], user_id),
        )
        item["contributions"] = [dict(c) for c in contribs]
        items.append(item)
    return items


def add_goal(
    user_id: int,
    name: str,
    target_amount: float,
    current_saved_amount: float,
    target_date: Optional[str],
    category: str,
    notes: str = "",
) -> int:
    status = "completed" if current_saved_amount >= target_amount else "active"
    completed_sql = "datetime('now')" if status == "completed" else "NULL"
    return execute(
        f"""INSERT INTO savings_goals
            (user_id, name, target_amount, current_saved_amount, target_date, category, status, completed_at, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, {completed_sql}, ?)""",
        (user_id, name, target_amount, current_saved_amount, target_date, category, status, notes),
    )


def update_goal(
    user_id: int,
    goal_id: int,
    name: str,
    target_amount: float,
    current_saved_amount: float,
    target_date: Optional[str],
    category: str,
    status: str,
    notes: str = "",
) -> bool:
    row = query_one("SELECT id FROM savings_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    if not row:
        return False
    if current_saved_amount >= target_amount:
        status = "completed"
    execute(
        """UPDATE savings_goals
           SET name = ?, target_amount = ?, current_saved_amount = ?, target_date = ?,
               category = ?, status = ?, notes = ?,
               completed_at = CASE WHEN ? = 'completed' AND completed_at IS NULL THEN datetime('now') ELSE completed_at END,
               updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (name, target_amount, current_saved_amount, target_date, category, status, notes, status, goal_id, user_id),
    )
    return True


def delete_goal(user_id: int, goal_id: int) -> bool:
    row = query_one("SELECT id FROM savings_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    if not row:
        return False
    execute("DELETE FROM savings_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    return True


def add_goal_contribution(
    user_id: int,
    goal_id: int,
    amount: float,
    contribution_date: str,
    notes: str = "",
) -> Optional[dict[str, Any]]:
    goal = query_one("SELECT * FROM savings_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    if not goal:
        return None
    db = get_db()
    db.execute(
        """INSERT INTO savings_contributions (goal_id, user_id, amount, contribution_date, notes)
           VALUES (?, ?, ?, ?, ?)""",
        (goal_id, user_id, amount, contribution_date, notes),
    )
    new_saved = round(float(goal["current_saved_amount"]) + amount, 2)
    just_completed = new_saved >= float(goal["target_amount"]) and goal["status"] != "completed"
    new_status = "completed" if new_saved >= float(goal["target_amount"]) else "active"
    db.execute(
        """UPDATE savings_goals
           SET current_saved_amount = ?, status = ?,
               completed_at = CASE WHEN ? = 'completed' AND completed_at IS NULL THEN datetime('now') ELSE completed_at END,
               updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (new_saved, new_status, new_status, goal_id, user_id),
    )
    notification_settings = query_one(
        "SELECT notify_goals FROM user_settings WHERE user_id = ?", (user_id,)
    )
    if just_completed and notification_settings and notification_settings["notify_goals"]:
        db.execute(
            """INSERT OR IGNORE INTO notifications
               (user_id, title, message, notification_type, severity, link_url, dedup_key)
               VALUES (?, ?, ?, 'savings', 'success', '/goals', ?)""",
            (
                user_id,
                f"Goal Completed: {goal['name']}",
                f"Congratulations! You reached your target for '{goal['name']}'.",
                f"goal-done-{goal_id}",
            ),
        )
    db.commit()
    return {"new_saved": new_saved, "status": new_status, "just_completed": just_completed, "name": goal["name"]}


# ---------------------------------------------------------------------------
# Investments & Mutual Funds
# ---------------------------------------------------------------------------
def get_investments(user_id: int) -> dict[str, Any]:
    rows = query_all(
        """SELECT i.*, mf.fund_name, mf.amc_name, mf.scheme_type, mf.folio_number,
                  mf.units, mf.avg_nav, mf.current_nav, mf.sip_amount
           FROM investments i
           LEFT JOIN mutual_funds mf ON mf.investment_id = i.id
           WHERE i.user_id = ?
           ORDER BY i.investment_date DESC, i.id DESC""",
        (user_id,),
    )
    items = []
    total_invested = 0.0
    total_current = 0.0
    by_cat: dict[str, float] = {}
    for r in rows:
        item = dict(r)
        inv = float(r["invested_amount"])
        cur = float(r["current_value"])
        pnl = round(cur - inv, 2)
        ret_pct = round((pnl / inv * 100), 2) if inv > 0 else 0.0
        item["profit_loss"] = pnl
        item["return_percent"] = ret_pct
        total_invested += inv
        total_current += cur
        by_cat[r["category"]] = by_cat.get(r["category"], 0.0) + cur
        items.append(item)

    total_pnl = round(total_current - total_invested, 2)
    total_ret = round((total_pnl / total_invested * 100), 2) if total_invested > 0 else 0.0
    return {
        "items": items,
        "summary": {
            "total_invested": round(total_invested, 2),
            "total_current": round(total_current, 2),
            "total_pnl": total_pnl,
            "total_return_percent": total_ret,
            "count": len(items),
        },
        "by_category": by_cat,
    }


def add_investment(user_id: int, data: dict[str, Any]) -> int:
    db = get_db()
    cur = db.execute(
        """INSERT INTO investments (user_id, name, category, invested_amount, investment_date, current_value, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            user_id,
            data["name"],
            data["category"],
            data["invested_amount"],
            data["investment_date"],
            data["current_value"],
            data.get("notes", ""),
        ),
    )
    inv_id = int(cur.lastrowid)
    if data.get("fund_name") or data["category"] == "Mutual Fund":
        db.execute(
            """INSERT INTO mutual_funds
               (investment_id, user_id, fund_name, amc_name, scheme_type, folio_number, units, avg_nav, current_nav, sip_amount)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                inv_id,
                user_id,
                data.get("fund_name") or data["name"],
                data.get("amc_name", ""),
                data.get("scheme_type", "Equity"),
                data.get("folio_number", ""),
                data.get("units", 0.0),
                data.get("avg_nav", 0.0),
                data.get("current_nav", 0.0),
                data.get("sip_amount", 0.0),
            ),
        )
    db.commit()
    return inv_id


def update_investment(user_id: int, inv_id: int, data: dict[str, Any]) -> bool:
    row = query_one("SELECT id FROM investments WHERE id = ? AND user_id = ?", (inv_id, user_id))
    if not row:
        return False
    db = get_db()
    db.execute(
        """UPDATE investments
           SET name = ?, category = ?, invested_amount = ?, investment_date = ?,
               current_value = ?, notes = ?, updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (
            data["name"],
            data["category"],
            data["invested_amount"],
            data["investment_date"],
            data["current_value"],
            data.get("notes", ""),
            inv_id,
            user_id,
        ),
    )
    existing_mf = query_one("SELECT id FROM mutual_funds WHERE investment_id = ? AND user_id = ?", (inv_id, user_id))
    if data.get("fund_name") or data["category"] == "Mutual Fund":
        if existing_mf:
            db.execute(
                """UPDATE mutual_funds
                   SET fund_name = ?, amc_name = ?, scheme_type = ?, folio_number = ?,
                       units = ?, avg_nav = ?, current_nav = ?, sip_amount = ?, updated_at = datetime('now')
                   WHERE investment_id = ? AND user_id = ?""",
                (
                    data.get("fund_name") or data["name"],
                    data.get("amc_name", ""),
                    data.get("scheme_type", "Equity"),
                    data.get("folio_number", ""),
                    data.get("units", 0.0),
                    data.get("avg_nav", 0.0),
                    data.get("current_nav", 0.0),
                    data.get("sip_amount", 0.0),
                    inv_id,
                    user_id,
                ),
            )
        else:
            db.execute(
                """INSERT INTO mutual_funds
                   (investment_id, user_id, fund_name, amc_name, scheme_type, folio_number, units, avg_nav, current_nav, sip_amount)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    inv_id,
                    user_id,
                    data.get("fund_name") or data["name"],
                    data.get("amc_name", ""),
                    data.get("scheme_type", "Equity"),
                    data.get("folio_number", ""),
                    data.get("units", 0.0),
                    data.get("avg_nav", 0.0),
                    data.get("current_nav", 0.0),
                    data.get("sip_amount", 0.0),
                ),
            )
    elif existing_mf:
        db.execute("DELETE FROM mutual_funds WHERE investment_id = ? AND user_id = ?", (inv_id, user_id))
    db.commit()
    return True


def delete_investment(user_id: int, inv_id: int) -> bool:
    row = query_one("SELECT id FROM investments WHERE id = ? AND user_id = ?", (inv_id, user_id))
    if not row:
        return False
    execute("DELETE FROM investments WHERE id = ? AND user_id = ?", (inv_id, user_id))
    return True


# ---------------------------------------------------------------------------
# Insurance Policies
# ---------------------------------------------------------------------------
def _annualized_premium(amount: float, frequency: str) -> float:
    mult = {"Monthly": 12, "Quarterly": 4, "Half-Yearly": 2, "Yearly": 1}.get(frequency, 1)
    return round(float(amount) * mult, 2)


def get_insurance_policies(user_id: int) -> dict[str, Any]:
    rows = query_all(
        """SELECT * FROM insurance_policies
           WHERE user_id = ?
           ORDER BY CASE status WHEN 'active' THEN 1 ELSE 2 END, renewal_date ASC, expiry_date ASC""",
        (user_id,),
    )
    items = []
    annual_premium = 0.0
    total_cover = 0.0
    upcoming_count = 0
    for r in rows:
        item = dict(r)
        days_left = days_until(r["renewal_date"] or r["expiry_date"])
        item["days_to_renewal"] = days_left
        item["annualized_premium"] = _annualized_premium(r["premium_amount"], r["payment_frequency"])
        if r["status"] == "active":
            annual_premium += item["annualized_premium"]
            total_cover += float(r["sum_assured"])
            if days_left is not None and days_left <= 30:
                upcoming_count += 1
        items.append(item)
    return {
        "items": items,
        "summary": {
            "active_count": sum(1 for i in items if i["status"] == "active"),
            "total_count": len(items),
            "annual_premium": round(annual_premium, 2),
            "total_cover": round(total_cover, 2),
            "upcoming_renewals": upcoming_count,
        },
    }


def add_insurance_policy(user_id: int, data: dict[str, Any]) -> int:
    return execute(
        """INSERT INTO insurance_policies
           (user_id, provider, policy_name, policy_number, insurance_type, sum_assured,
            premium_amount, payment_frequency, start_date, renewal_date, expiry_date, status, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            user_id,
            data["provider"],
            data["policy_name"],
            data["policy_number"],
            data["insurance_type"],
            data["sum_assured"],
            data["premium_amount"],
            data["payment_frequency"],
            data["start_date"],
            data.get("renewal_date") or data["expiry_date"],
            data["expiry_date"],
            data.get("status", "active"),
            data.get("notes", ""),
        ),
    )


def update_insurance_policy(user_id: int, policy_id: int, data: dict[str, Any]) -> bool:
    row = query_one("SELECT id FROM insurance_policies WHERE id = ? AND user_id = ?", (policy_id, user_id))
    if not row:
        return False
    execute(
        """UPDATE insurance_policies
           SET provider = ?, policy_name = ?, policy_number = ?, insurance_type = ?,
               sum_assured = ?, premium_amount = ?, payment_frequency = ?,
               start_date = ?, renewal_date = ?, expiry_date = ?, status = ?, notes = ?,
               updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (
            data["provider"],
            data["policy_name"],
            data["policy_number"],
            data["insurance_type"],
            data["sum_assured"],
            data["premium_amount"],
            data["payment_frequency"],
            data["start_date"],
            data.get("renewal_date") or data["expiry_date"],
            data["expiry_date"],
            data.get("status", "active"),
            data.get("notes", ""),
            policy_id,
            user_id,
        ),
    )
    return True


def delete_insurance_policy(user_id: int, policy_id: int) -> bool:
    row = query_one("SELECT id FROM insurance_policies WHERE id = ? AND user_id = ?", (policy_id, user_id))
    if not row:
        return False
    execute("DELETE FROM insurance_policies WHERE id = ? AND user_id = ?", (policy_id, user_id))
    return True


# ---------------------------------------------------------------------------
# Income Allocation
# ---------------------------------------------------------------------------
def get_allocations_with_actuals(user_id: int, year: int, month: int) -> dict[str, Any]:
    rows = query_all(
        "SELECT * FROM income_allocations WHERE user_id = ? ORDER BY sort_order ASC, id ASC",
        (user_id,),
    )
    start_d, end_d = month_date_bounds(year, month)
    inc_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM income WHERE user_id = ? AND income_date BETWEEN ? AND ?",
        (user_id, start_d, end_d),
    )
    monthly_income = float(inc_row["total"])

    actual_rows = query_all(
        """SELECT c.allocation_bucket, COALESCE(SUM(e.amount), 0) AS total
           FROM expenses e
           JOIN categories c ON c.id = e.category_id
           WHERE e.user_id = ? AND e.expense_date BETWEEN ? AND ?
           GROUP BY c.allocation_bucket""",
        (user_id, start_d, end_d),
    )
    actual_map = {r["allocation_bucket"]: float(r["total"]) for r in actual_rows}

    # Include savings contributions inside the 'savings' actual bucket too
    contrib_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM savings_contributions WHERE user_id = ? AND contribution_date BETWEEN ? AND ?",
        (user_id, start_d, end_d),
    )
    actual_map["savings"] = actual_map.get("savings", 0.0) + float(contrib_row["total"])

    buckets = []
    total_pct = 0.0
    for r in rows:
        pct = float(r["percentage"])
        total_pct += pct
        planned = round(monthly_income * pct / 100.0, 2)
        actual = round(actual_map.get(r["bucket_key"], 0.0), 2)
        buckets.append(
            {
                "id": r["id"],
                "bucket_name": r["bucket_name"],
                "bucket_key": r["bucket_key"],
                "percentage": pct,
                "planned_amount": planned,
                "actual_amount": actual,
                "difference": round(planned - actual, 2),
                "color": r["color"],
                "description": r["description"],
                "utilization_pct": round((actual / planned * 100), 1) if planned > 0 else 0.0,
            }
        )
    return {
        "buckets": buckets,
        "monthly_income": round(monthly_income, 2),
        "total_percentage": round(total_pct, 2),
        "year": year,
        "month": month,
    }


def save_allocations(user_id: int, updates: list[dict[str, Any]]) -> None:
    db = get_db()
    for item in updates:
        db.execute(
            """UPDATE income_allocations
               SET percentage = ?, updated_at = datetime('now')
               WHERE user_id = ? AND bucket_key = ?""",
            (float(item["percentage"]), user_id, item["bucket_key"]),
        )
    db.commit()


# ---------------------------------------------------------------------------
# Reminders & Notifications
# ---------------------------------------------------------------------------
def get_reminders(user_id: int) -> dict[str, Any]:
    today = date.today().isoformat()
    rows = query_all(
        """SELECT * FROM reminders
           WHERE user_id = ?
           ORDER BY CASE status WHEN 'pending' THEN 1 WHEN 'completed' THEN 2 ELSE 3 END, due_date ASC""",
        (user_id,),
    )
    overdue, upcoming, completed = [], [], []
    for r in rows:
        item = dict(r)
        item["days_left"] = days_until(r["due_date"])
        if r["status"] == "pending":
            if r["due_date"] < today:
                overdue.append(item)
            else:
                upcoming.append(item)
        else:
            completed.append(item)
    return {"overdue": overdue, "upcoming": upcoming, "completed": completed, "all": [dict(r) for r in rows]}


def add_reminder(
    user_id: int,
    title: str,
    reminder_type: str,
    amount: float,
    due_date: str,
    recurrence: str,
    priority: str,
    notes: str = "",
) -> int:
    return execute(
        """INSERT INTO reminders (user_id, title, reminder_type, amount, due_date, recurrence, priority, status, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
        (user_id, title, reminder_type, amount, due_date, recurrence, priority, notes),
    )


def update_reminder(
    user_id: int,
    reminder_id: int,
    title: str,
    reminder_type: str,
    amount: float,
    due_date: str,
    recurrence: str,
    priority: str,
    notes: str = "",
) -> bool:
    row = query_one("SELECT id FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id))
    if not row:
        return False
    execute(
        """UPDATE reminders
           SET title = ?, reminder_type = ?, amount = ?, due_date = ?, recurrence = ?,
               priority = ?, notes = ?, updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (title, reminder_type, amount, due_date, recurrence, priority, notes, reminder_id, user_id),
    )
    return True


def complete_reminder(user_id: int, reminder_id: int) -> bool:
    row = query_one("SELECT * FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id))
    if not row:
        return False
    execute(
        "UPDATE reminders SET status = 'completed', completed_at = datetime('now'), updated_at = datetime('now') WHERE id = ? AND user_id = ?",
        (reminder_id, user_id),
    )
    # Schedule next occurrence for recurring reminders
    rec = row["recurrence"]
    if rec in ("monthly", "quarterly", "yearly"):
        try:
            d = date.fromisoformat(row["due_date"])
            if rec == "monthly":
                m = d.month + 1
                y = d.year + (1 if m > 12 else 0)
                m = 1 if m > 12 else m
                next_d = date(y, m, min(d.day, 28))
            elif rec == "quarterly":
                m = d.month + 3
                y = d.year + (m - 1) // 12
                m = ((m - 1) % 12) + 1
                next_d = date(y, m, min(d.day, 28))
            else:
                next_d = date(d.year + 1, d.month, min(d.day, 28))
            add_reminder(
                user_id,
                row["title"],
                row["reminder_type"],
                float(row["amount"]),
                next_d.isoformat(),
                rec,
                row["priority"],
                row["notes"],
            )
        except ValueError:
            pass
    return True


def delete_reminder(user_id: int, reminder_id: int) -> bool:
    row = query_one("SELECT id FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id))
    if not row:
        return False
    execute("DELETE FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id))
    return True


def get_notifications(user_id: int, limit: int = 30) -> list[dict[str, Any]]:
    rows = query_all(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY is_read ASC, created_at DESC, id DESC LIMIT ?",
        (user_id, limit),
    )
    return [dict(r) for r in rows]


def get_unread_notification_count(user_id: int) -> int:
    row = query_one("SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND is_read = 0", (user_id,))
    return int(row["cnt"]) if row else 0


def mark_notification_read(user_id: int, notif_id: int) -> None:
    execute("UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?", (notif_id, user_id))


def mark_all_notifications_read(user_id: int) -> None:
    execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))


def delete_notification(user_id: int, notif_id: int) -> None:
    execute("DELETE FROM notifications WHERE id = ? AND user_id = ?", (notif_id, user_id))


# ---------------------------------------------------------------------------
# Reports & Analytics
# ---------------------------------------------------------------------------
def build_report(user_id: int, report_type: str, year: int, month: int, ref_date: Optional[str] = None) -> dict[str, Any]:
    today = date.today()
    anchor = date.fromisoformat(ref_date) if ref_date else today
    label = ""
    date_from, date_to = month_date_bounds(year, month)

    if report_type == "daily":
        date_from = date_to = anchor.isoformat()
        label = f"Daily Report — {anchor.strftime('%d %b %Y')}"
    elif report_type == "weekly":
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=6)
        date_from, date_to = start.isoformat(), end.isoformat()
        label = f"Weekly Report — {start.strftime('%d %b')} to {end.strftime('%d %b %Y')}"
    elif report_type == "yearly":
        date_from, date_to = f"{year:04d}-01-01", f"{year:04d}-12-31"
        label = f"Yearly Report — {year}"
    elif report_type == "income":
        date_from, date_to = f"{year:04d}-01-01", f"{year:04d}-12-31"
        label = f"Income Report — {year}"
    elif report_type == "expense":
        date_from, date_to = f"{year:04d}-01-01", f"{year:04d}-12-31"
        label = f"Expense Report — {year}"
    elif report_type == "category":
        date_from, date_to = month_date_bounds(year, month)
        label = f"Category Report — {month_short(month)} {year}"
    elif report_type == "savings":
        date_from, date_to = f"{year:04d}-01-01", f"{year:04d}-12-31"
        label = f"Savings Report — {year}"
    elif report_type == "investment":
        date_from, date_to = f"{year:04d}-01-01", f"{year:04d}-12-31"
        label = "Investment Portfolio Summary"
    else:
        report_type = "monthly"
        date_from, date_to = month_date_bounds(year, month)
        label = f"Monthly Report — {month_short(month)} {year}"

    tx_filter = ""
    params: list[Any] = [user_id, date_from, date_to]
    if report_type == "income":
        tx_filter = " AND t.type = 'income'"
    elif report_type == "expense":
        tx_filter = " AND t.type = 'expense'"

    transactions = [
        dict(r)
        for r in query_all(
            f"""SELECT t.*, c.name AS category_name, c.color AS category_color
                FROM transactions t
                JOIN categories c ON c.id = t.category_id
                WHERE t.user_id = ? AND t.transaction_date BETWEEN ? AND ? {tx_filter}
                ORDER BY t.transaction_date DESC, t.id DESC""",
            params,
        )
    ]

    total_income = sum(float(t["amount"]) for t in transactions if t["type"] == "income")
    total_expense = sum(float(t["amount"]) for t in transactions if t["type"] == "expense")
    net = total_income - total_expense

    cat_rows = [
        dict(r)
        for r in query_all(
            f"""SELECT c.name AS category_name, t.type, c.color, COUNT(*) AS count, COALESCE(SUM(t.amount), 0) AS total
                FROM transactions t
                JOIN categories c ON c.id = t.category_id
                WHERE t.user_id = ? AND t.transaction_date BETWEEN ? AND ? {tx_filter}
                GROUP BY c.id, t.type
                ORDER BY total DESC""",
            params,
        )
    ]

    goals = get_goals(user_id)
    investments = get_investments(user_id)

    # Monthly trend for chart
    trend_inc = {
        r["m"]: float(r["total"])
        for r in query_all(
            """SELECT CAST(strftime('%m', income_date) AS INTEGER) AS m, COALESCE(SUM(amount), 0) AS total
               FROM income WHERE user_id = ? AND strftime('%Y', income_date) = ? GROUP BY m""",
            (user_id, f"{year:04d}"),
        )
    }
    trend_exp = {
        r["m"]: float(r["total"])
        for r in query_all(
            """SELECT CAST(strftime('%m', expense_date) AS INTEGER) AS m, COALESCE(SUM(amount), 0) AS total
               FROM expenses WHERE user_id = ? AND strftime('%Y', expense_date) = ? GROUP BY m""",
            (user_id, f"{year:04d}"),
        )
    }

    return {
        "report_type": report_type,
        "label": label,
        "date_from": date_from,
        "date_to": date_to,
        "year": year,
        "month": month,
        "summary": {
            "total_income": round(total_income, 2),
            "total_expense": round(total_expense, 2),
            "net_savings": round(net, 2),
            "transaction_count": len(transactions),
        },
        "transactions": transactions,
        "categories": cat_rows,
        "goals": goals,
        "investments": investments,
        "trend": {
            "labels": [month_short(m) for m in range(1, 13)],
            "income": [round(trend_inc.get(m, 0.0), 2) for m in range(1, 13)],
            "expense": [round(trend_exp.get(m, 0.0), 2) for m in range(1, 13)],
        },
    }
