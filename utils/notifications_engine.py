"""Automated notification generator for budgets, reminders, insurance, and goals."""

from datetime import date, timedelta

from database.db import execute, query_all, query_one
from utils.formatting import format_money, month_date_bounds


def _create_notification(
    user_id: int,
    title: str,
    message: str,
    notification_type: str,
    severity: str,
    link_url: str,
    dedup_key: str,
) -> None:
    """Insert a deduplicated notification for a user."""
    execute(
        """INSERT OR IGNORE INTO notifications
           (user_id, title, message, notification_type, severity, link_url, dedup_key)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (user_id, title, message, notification_type, severity, link_url, dedup_key),
    )


def sync_user_notifications(user_id: int) -> None:
    """Evaluate budgets, reminders, and insurance renewals and create alerts if enabled."""
    settings = query_one("SELECT * FROM user_settings WHERE user_id = ?", (user_id,))
    if not settings:
        return
    currency = settings["currency"]
    default_warn = settings["budget_warning_percent"]
    today = date.today()
    today_str = today.isoformat()

    # 1. Budget warning & exceeded alerts for current month
    if settings["notify_budget"]:
        start_d, end_d = month_date_bounds(today.year, today.month)
        budgets = query_all(
            """SELECT b.*, c.name AS category_name
               FROM budgets b
               LEFT JOIN categories c ON c.id = b.category_id
               WHERE b.user_id = ? AND b.month = ? AND b.year = ?""",
            (user_id, today.month, today.year),
        )
        for b in budgets:
            if b["category_id"] is None:
                spent_row = query_one(
                    """SELECT COALESCE(SUM(amount), 0) AS total
                       FROM expenses WHERE user_id = ? AND expense_date BETWEEN ? AND ?""",
                    (user_id, start_d, end_d),
                )
            else:
                spent_row = query_one(
                    """SELECT COALESCE(SUM(amount), 0) AS total
                       FROM expenses WHERE user_id = ? AND category_id = ? AND expense_date BETWEEN ? AND ?""",
                    (user_id, b["category_id"], start_d, end_d),
                )
            spent = float(spent_row["total"] if spent_row else 0)
            limit_amt = float(b["amount"])
            pct = (spent / limit_amt * 100) if limit_amt > 0 else 0
            warn_pct = b["warning_percent"] if b["warning_percent"] is not None else default_warn
            if pct >= 100:
                _create_notification(
                    user_id,
                    f"Budget Exceeded: {b['name']}",
                    f"You spent {format_money(spent, currency)} of your {format_money(limit_amt, currency)} budget ({pct:.0f}%).",
                    "budget",
                    "danger",
                    "/budgets",
                    f"budget-exceeded-{b['id']}-{today.year}-{today.month}",
                )
            elif pct >= warn_pct:
                _create_notification(
                    user_id,
                    f"Budget Warning: {b['name']}",
                    f"You have used {pct:.0f}% ({format_money(spent, currency)} of {format_money(limit_amt, currency)}) of your monthly budget.",
                    "budget",
                    "warning",
                    "/budgets",
                    f"budget-warn-{b['id']}-{today.year}-{today.month}",
                )

    # 2. Overdue & upcoming reminders (next 7 days)
    if settings["notify_reminders"]:
        soon_str = (today + timedelta(days=7)).isoformat()
        reminders = query_all(
            """SELECT * FROM reminders
               WHERE user_id = ? AND status = 'pending' AND due_date <= ?""",
            (user_id, soon_str),
        )
        for r in reminders:
            if r["due_date"] < today_str:
                _create_notification(
                    user_id,
                    f"Overdue Reminder: {r['title']}",
                    f"Due on {r['due_date']}" + (f" ({format_money(r['amount'], currency)})" if r["amount"] > 0 else "") + ".",
                    "reminder",
                    "danger",
                    "/reminders",
                    f"rem-overdue-{r['id']}-{r['due_date']}",
                )
            else:
                _create_notification(
                    user_id,
                    f"Upcoming Reminder: {r['title']}",
                    f"Due on {r['due_date']}" + (f" ({format_money(r['amount'], currency)})" if r["amount"] > 0 else "") + ".",
                    "reminder",
                    "warning",
                    "/reminders",
                    f"rem-soon-{r['id']}-{r['due_date']}",
                )

    # 3. Upcoming insurance renewals (next 30 days)
    if settings["notify_insurance"]:
        soon_ins = (today + timedelta(days=30)).isoformat()
        policies = query_all(
            """SELECT * FROM insurance_policies
               WHERE user_id = ? AND status = 'active'
                 AND renewal_date IS NOT NULL AND renewal_date != ''
                 AND renewal_date <= ?""",
            (user_id, soon_ins),
        )
        for p in policies:
            sev = "danger" if p["renewal_date"] < today_str else "warning"
            label = "Overdue Insurance Renewal" if p["renewal_date"] < today_str else "Upcoming Insurance Renewal"
            _create_notification(
                user_id,
                f"{label}: {p['policy_name']}",
                f"{p['provider']} policy #{p['policy_number']} — {format_money(p['premium_amount'], currency)} due {p['renewal_date']}.",
                "insurance",
                sev,
                "/insurance",
                f"ins-renew-{p['id']}-{p['renewal_date']}",
            )
