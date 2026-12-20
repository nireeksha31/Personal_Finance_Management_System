"""Core finance models: categories, income, expenses, unified transactions, CSV imports, dashboard."""

import calendar
from datetime import date
from typing import Any, Optional

from database.db import execute, get_db, query_all, query_one
from utils.csv_helper import make_tx_fingerprint
from utils.formatting import month_date_bounds, month_short


def get_categories_for_user(user_id: int, cat_type: Optional[str] = None) -> list[dict[str, Any]]:
    if cat_type in ("income", "expense"):
        rows = query_all(
            """SELECT * FROM categories
               WHERE (is_default = 1 OR user_id = ?) AND type = ?
               ORDER BY is_default DESC, name ASC""",
            (user_id, cat_type),
        )
    else:
        rows = query_all(
            """SELECT * FROM categories
               WHERE is_default = 1 OR user_id = ?
               ORDER BY type ASC, is_default DESC, name ASC""",
            (user_id,),
        )
    return [dict(r) for r in rows]


def get_category_for_user(category_id: int, user_id: int) -> Optional[dict[str, Any]]:
    row = query_one(
        "SELECT * FROM categories WHERE id = ? AND (is_default = 1 OR user_id = ?)",
        (category_id, user_id),
    )
    return dict(row) if row else None


def get_fallback_category_id(user_id: int, cat_type: str) -> Optional[int]:
    target = "Other Income" if cat_type == "income" else "Other Expense"
    row = query_one(
        "SELECT id FROM categories WHERE lower(name) = lower(?) AND type = ? AND is_default = 1",
        (target, cat_type),
    )
    if row:
        return int(row["id"])
    row = query_one(
        "SELECT id FROM categories WHERE type = ? AND (is_default = 1 OR user_id = ?) LIMIT 1",
        (cat_type, user_id),
    )
    return int(row["id"]) if row else None


def create_user_category(
    user_id: int,
    name: str,
    cat_type: str,
    allocation_bucket: str = "other",
    icon: str = "bi-tag",
    color: str = "#6366f1",
) -> int:
    return execute(
        """INSERT INTO categories (name, type, allocation_bucket, icon, color, is_default, user_id)
           VALUES (?, ?, ?, ?, ?, 0, ?)""",
        (name.strip(), cat_type, allocation_bucket, icon, color, user_id),
    )


def delete_user_category(user_id: int, category_id: int) -> bool:
    row = query_one(
        "SELECT id FROM categories WHERE id = ? AND user_id = ? AND is_default = 0",
        (category_id, user_id),
    )
    if not row:
        return False
    # Check if in use
    used = query_one(
        """SELECT 1 FROM transactions WHERE category_id = ?
           UNION SELECT 1 FROM income WHERE category_id = ?
           UNION SELECT 1 FROM expenses WHERE category_id = ?
           LIMIT 1""",
        (category_id, category_id, category_id),
    )
    if used:
        raise ValueError("Cannot delete a category that is currently used by existing transactions.")
    execute("DELETE FROM categories WHERE id = ? AND user_id = ?", (category_id, user_id))
    return True


# ---------------------------------------------------------------------------
# Income CRUD (synced atomically with transactions table)
# ---------------------------------------------------------------------------
def add_income(
    user_id: int,
    category_id: int,
    source: str,
    amount: float,
    income_date: str,
    payment_method: str,
    description: str = "",
    import_id: Optional[int] = None,
    fingerprint: Optional[str] = None,
) -> int:
    db = get_db()
    cur = db.execute(
        """INSERT INTO income
           (user_id, category_id, source, amount, income_date, payment_method, description, import_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, category_id, source, amount, income_date, payment_method, description, import_id),
    )
    income_id = int(cur.lastrowid)
    db.execute(
        """INSERT INTO transactions
           (user_id, category_id, type, title, amount, transaction_date, payment_method, description,
            source_table, source_id, import_id, fingerprint)
           VALUES (?, ?, 'income', ?, ?, ?, ?, ?, 'income', ?, ?, ?)""",
        (user_id, category_id, source, amount, income_date, payment_method, description, income_id, import_id, fingerprint),
    )
    db.commit()
    return income_id


def update_income(
    user_id: int,
    income_id: int,
    category_id: int,
    source: str,
    amount: float,
    income_date: str,
    payment_method: str,
    description: str = "",
) -> bool:
    existing = query_one("SELECT id FROM income WHERE id = ? AND user_id = ?", (income_id, user_id))
    if not existing:
        return False
    db = get_db()
    db.execute(
        """UPDATE income
           SET category_id = ?, source = ?, amount = ?, income_date = ?, payment_method = ?,
               description = ?, updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (category_id, source, amount, income_date, payment_method, description, income_id, user_id),
    )
    db.execute(
        """UPDATE transactions
           SET category_id = ?, title = ?, amount = ?, transaction_date = ?, payment_method = ?,
               description = ?, updated_at = datetime('now')
           WHERE source_table = 'income' AND source_id = ? AND user_id = ?""",
        (category_id, source, amount, income_date, payment_method, description, income_id, user_id),
    )
    db.commit()
    return True


def delete_income(user_id: int, income_id: int) -> bool:
    existing = query_one("SELECT id FROM income WHERE id = ? AND user_id = ?", (income_id, user_id))
    if not existing:
        return False
    db = get_db()
    db.execute("DELETE FROM transactions WHERE source_table = 'income' AND source_id = ? AND user_id = ?", (income_id, user_id))
    db.execute("DELETE FROM income WHERE id = ? AND user_id = ?", (income_id, user_id))
    db.commit()
    return True


def get_income_list(
    user_id: int,
    year: Optional[int] = None,
    month: Optional[int] = None,
    category_id: Optional[int] = None,
    search: str = "",
) -> list[dict[str, Any]]:
    sql = """SELECT i.*, c.name AS category_name, c.color AS category_color, c.icon AS category_icon
             FROM income i
             JOIN categories c ON c.id = i.category_id
             WHERE i.user_id = ?"""
    params: list[Any] = [user_id]
    if year and month:
        s, e = month_date_bounds(year, month)
        sql += " AND i.income_date BETWEEN ? AND ?"
        params.extend([s, e])
    elif year:
        sql += " AND strftime('%Y', i.income_date) = ?"
        params.append(f"{year:04d}")
    if category_id:
        sql += " AND i.category_id = ?"
        params.append(category_id)
    if search:
        like = f"%{search}%"
        sql += " AND (i.source LIKE ? OR i.description LIKE ? OR c.name LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY i.income_date DESC, i.id DESC"
    return [dict(r) for r in query_all(sql, params)]


def get_income_summary(user_id: int, year: int, month: int) -> dict[str, Any]:
    s, e = month_date_bounds(year, month)
    m_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt FROM income WHERE user_id = ? AND income_date BETWEEN ? AND ?",
        (user_id, s, e),
    )
    y_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt FROM income WHERE user_id = ? AND strftime('%Y', income_date) = ?",
        (user_id, f"{year:04d}"),
    )
    all_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM income WHERE user_id = ?",
        (user_id,),
    )
    by_month_rows = query_all(
        """SELECT CAST(strftime('%m', income_date) AS INTEGER) AS m, COALESCE(SUM(amount), 0) AS total
           FROM income WHERE user_id = ? AND strftime('%Y', income_date) = ?
           GROUP BY m ORDER BY m""",
        (user_id, f"{year:04d}"),
    )
    month_totals = {r["m"]: float(r["total"]) for r in by_month_rows}
    return {
        "monthly_total": float(m_row["total"]),
        "monthly_count": int(m_row["cnt"]),
        "yearly_total": float(y_row["total"]),
        "yearly_count": int(y_row["cnt"]),
        "all_time_total": float(all_row["total"]),
        "monthly_series": [month_totals.get(m, 0.0) for m in range(1, 13)],
    }


# ---------------------------------------------------------------------------
# Expense CRUD (synced atomically with transactions table)
# ---------------------------------------------------------------------------
def add_expense(
    user_id: int,
    category_id: int,
    title: str,
    amount: float,
    expense_date: str,
    payment_method: str,
    description: str = "",
    import_id: Optional[int] = None,
    fingerprint: Optional[str] = None,
) -> int:
    db = get_db()
    cur = db.execute(
        """INSERT INTO expenses
           (user_id, category_id, title, amount, expense_date, payment_method, description, import_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, category_id, title, amount, expense_date, payment_method, description, import_id),
    )
    expense_id = int(cur.lastrowid)
    db.execute(
        """INSERT INTO transactions
           (user_id, category_id, type, title, amount, transaction_date, payment_method, description,
            source_table, source_id, import_id, fingerprint)
           VALUES (?, ?, 'expense', ?, ?, ?, ?, ?, 'expenses', ?, ?, ?)""",
        (user_id, category_id, title, amount, expense_date, payment_method, description, expense_id, import_id, fingerprint),
    )
    db.commit()
    return expense_id


def update_expense(
    user_id: int,
    expense_id: int,
    category_id: int,
    title: str,
    amount: float,
    expense_date: str,
    payment_method: str,
    description: str = "",
) -> bool:
    existing = query_one("SELECT id FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    if not existing:
        return False
    db = get_db()
    db.execute(
        """UPDATE expenses
           SET category_id = ?, title = ?, amount = ?, expense_date = ?, payment_method = ?,
               description = ?, updated_at = datetime('now')
           WHERE id = ? AND user_id = ?""",
        (category_id, title, amount, expense_date, payment_method, description, expense_id, user_id),
    )
    db.execute(
        """UPDATE transactions
           SET category_id = ?, title = ?, amount = ?, transaction_date = ?, payment_method = ?,
               description = ?, updated_at = datetime('now')
           WHERE source_table = 'expenses' AND source_id = ? AND user_id = ?""",
        (category_id, title, amount, expense_date, payment_method, description, expense_id, user_id),
    )
    db.commit()
    return True


def delete_expense(user_id: int, expense_id: int) -> bool:
    existing = query_one("SELECT id FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    if not existing:
        return False
    db = get_db()
    db.execute("DELETE FROM transactions WHERE source_table = 'expenses' AND source_id = ? AND user_id = ?", (expense_id, user_id))
    db.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    db.commit()
    return True


def get_expense_list(
    user_id: int,
    year: Optional[int] = None,
    month: Optional[int] = None,
    category_id: Optional[int] = None,
    payment_method: str = "",
    search: str = "",
) -> list[dict[str, Any]]:
    sql = """SELECT e.*, c.name AS category_name, c.color AS category_color, c.icon AS category_icon
             FROM expenses e
             JOIN categories c ON c.id = e.category_id
             WHERE e.user_id = ?"""
    params: list[Any] = [user_id]
    if year and month:
        s, e = month_date_bounds(year, month)
        sql += " AND e.expense_date BETWEEN ? AND ?"
        params.extend([s, e])
    elif year:
        sql += " AND strftime('%Y', e.expense_date) = ?"
        params.append(f"{year:04d}")
    if category_id:
        sql += " AND e.category_id = ?"
        params.append(category_id)
    if payment_method:
        sql += " AND e.payment_method = ?"
        params.append(payment_method)
    if search:
        like = f"%{search}%"
        sql += " AND (e.title LIKE ? OR e.description LIKE ? OR c.name LIKE ?)"
        params.extend([like, like, like])
    sql += " ORDER BY e.expense_date DESC, e.id DESC"
    return [dict(r) for r in query_all(sql, params)]


def get_expense_summary(user_id: int, year: int, month: int) -> dict[str, Any]:
    s, e = month_date_bounds(year, month)
    m_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt FROM expenses WHERE user_id = ? AND expense_date BETWEEN ? AND ?",
        (user_id, s, e),
    )
    y_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt FROM expenses WHERE user_id = ? AND strftime('%Y', expense_date) = ?",
        (user_id, f"{year:04d}"),
    )
    all_row = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE user_id = ?",
        (user_id,),
    )
    by_month_rows = query_all(
        """SELECT CAST(strftime('%m', expense_date) AS INTEGER) AS m, COALESCE(SUM(amount), 0) AS total
           FROM expenses WHERE user_id = ? AND strftime('%Y', expense_date) = ?
           GROUP BY m ORDER BY m""",
        (user_id, f"{year:04d}"),
    )
    month_totals = {r["m"]: float(r["total"]) for r in by_month_rows}
    return {
        "monthly_total": float(m_row["total"]),
        "monthly_count": int(m_row["cnt"]),
        "yearly_total": float(y_row["total"]),
        "yearly_count": int(y_row["cnt"]),
        "all_time_total": float(all_row["total"]),
        "monthly_series": [month_totals.get(m, 0.0) for m in range(1, 13)],
    }


# ---------------------------------------------------------------------------
# Unified Transactions Query / Edit / Delete
# ---------------------------------------------------------------------------
def get_transactions_paginated(
    user_id: int,
    search: str = "",
    tx_type: str = "",
    category_id: Optional[int] = None,
    payment_method: str = "",
    date_from: str = "",
    date_to: str = "",
    sort_by: str = "date_desc",
    page: int = 1,
    per_page: int = 15,
) -> dict[str, Any]:
    where = ["t.user_id = ?"]
    params: list[Any] = [user_id]
    if tx_type in ("income", "expense"):
        where.append("t.type = ?")
        params.append(tx_type)
    if category_id:
        where.append("t.category_id = ?")
        params.append(category_id)
    if payment_method:
        where.append("t.payment_method = ?")
        params.append(payment_method)
    if date_from:
        where.append("t.transaction_date >= ?")
        params.append(date_from)
    if date_to:
        where.append("t.transaction_date <= ?")
        params.append(date_to)
    if search:
        like = f"%{search}%"
        where.append("(t.title LIKE ? OR t.description LIKE ? OR c.name LIKE ? OR t.payment_method LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = " AND ".join(where)
    order_map = {
        "date_desc": "t.transaction_date DESC, t.id DESC",
        "date_asc": "t.transaction_date ASC, t.id ASC",
        "amount_desc": "t.amount DESC, t.transaction_date DESC",
        "amount_asc": "t.amount ASC, t.transaction_date DESC",
    }
    order_sql = order_map.get(sort_by, order_map["date_desc"])

    count_row = query_one(
        f"""SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(CASE WHEN t.type = 'income' THEN t.amount ELSE 0 END), 0) AS sum_income,
                   COALESCE(SUM(CASE WHEN t.type = 'expense' THEN t.amount ELSE 0 END), 0) AS sum_expense
            FROM transactions t
            JOIN categories c ON c.id = t.category_id
            WHERE {where_sql}""",
        params,
    )
    total = int(count_row["cnt"])
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, pages))
    offset = (page - 1) * per_page

    rows = query_all(
        f"""SELECT t.*, c.name AS category_name, c.color AS category_color, c.icon AS category_icon
            FROM transactions t
            JOIN categories c ON c.id = t.category_id
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?""",
        params + [per_page, offset],
    )
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
        "sum_income": float(count_row["sum_income"]),
        "sum_expense": float(count_row["sum_expense"]),
    }


def get_transaction_by_id(user_id: int, tx_id: int) -> Optional[dict[str, Any]]:
    row = query_one(
        """SELECT t.*, c.name AS category_name, c.color AS category_color
           FROM transactions t
           JOIN categories c ON c.id = t.category_id
           WHERE t.id = ? AND t.user_id = ?""",
        (tx_id, user_id),
    )
    return dict(row) if row else None


def update_transaction(
    user_id: int,
    tx_id: int,
    category_id: int,
    title: str,
    amount: float,
    tx_date: str,
    payment_method: str,
    description: str,
) -> bool:
    tx = get_transaction_by_id(user_id, tx_id)
    if not tx:
        return False
    if tx["source_table"] == "income":
        return update_income(user_id, tx["source_id"], category_id, title, amount, tx_date, payment_method, description)
    return update_expense(user_id, tx["source_id"], category_id, title, amount, tx_date, payment_method, description)


def delete_transaction(user_id: int, tx_id: int) -> bool:
    tx = get_transaction_by_id(user_id, tx_id)
    if not tx:
        return False
    if tx["source_table"] == "income":
        return delete_income(user_id, tx["source_id"])
    return delete_expense(user_id, tx["source_id"])


# ---------------------------------------------------------------------------
# Categorization Rules & Bank Statement Imports
# ---------------------------------------------------------------------------
def get_categorization_rules(user_id: int) -> list[dict[str, Any]]:
    rows = query_all(
        """SELECT r.*, c.name AS category_name, c.color AS category_color
           FROM categorization_rules r
           JOIN categories c ON c.id = r.category_id
           WHERE r.user_id = ?
           ORDER BY r.priority ASC, r.keyword ASC""",
        (user_id,),
    )
    return [dict(r) for r in rows]


def add_categorization_rule(
    user_id: int,
    keyword: str,
    transaction_type: str,
    category_id: int,
    priority: int = 10,
) -> int:
    return execute(
        """INSERT INTO categorization_rules (user_id, keyword, transaction_type, category_id, priority, is_active)
           VALUES (?, ?, ?, ?, ?, 1)""",
        (user_id, keyword.strip().lower(), transaction_type, category_id, priority),
    )


def delete_categorization_rule(user_id: int, rule_id: int) -> bool:
    row = query_one("SELECT id FROM categorization_rules WHERE id = ? AND user_id = ?", (rule_id, user_id))
    if not row:
        return False
    execute("DELETE FROM categorization_rules WHERE id = ? AND user_id = ?", (rule_id, user_id))
    return True


def existing_transaction_fingerprints(user_id: int) -> set[str]:
    """Return both stored fingerprints and computed fingerprints for existing transactions."""
    rows = query_all(
        "SELECT transaction_date, amount, title, type, fingerprint FROM transactions WHERE user_id = ?",
        (user_id,),
    )
    fps: set[str] = set()
    for r in rows:
        if r["fingerprint"]:
            fps.add(r["fingerprint"])
        fps.add(make_tx_fingerprint(user_id, r["transaction_date"], r["amount"], r["title"], r["type"]))
    return fps


def record_import_header(
    user_id: int,
    original_filename: str,
    stored_filename: str,
    total_rows: int,
    status: str = "completed",
) -> int:
    return execute(
        """INSERT INTO bank_statement_imports
           (user_id, original_filename, stored_filename, total_rows, status)
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, original_filename, stored_filename, total_rows, status),
    )


def update_import_stats(
    user_id: int,
    import_id: int,
    imported_count: int,
    duplicate_count: int,
    skipped_count: int,
    status: str = "completed",
) -> None:
    execute(
        """UPDATE bank_statement_imports
           SET imported_count = ?, duplicate_count = ?, skipped_count = ?, status = ?
           WHERE id = ? AND user_id = ?""",
        (imported_count, duplicate_count, skipped_count, status, import_id, user_id),
    )


def get_import_history(user_id: int) -> list[dict[str, Any]]:
    rows = query_all(
        """SELECT * FROM bank_statement_imports
           WHERE user_id = ?
           ORDER BY imported_at DESC, id DESC""",
        (user_id,),
    )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Dashboard Aggregates & Charts
# ---------------------------------------------------------------------------
def get_dashboard_data(user_id: int, year: Optional[int] = None, month: Optional[int] = None) -> dict[str, Any]:
    today = date.today()
    year = year or today.year
    month = month or today.month
    start_d, end_d = month_date_bounds(year, month)

    totals = query_one(
        """SELECT
             COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) AS total_income,
             COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) AS total_expenses
           FROM transactions WHERE user_id = ?""",
        (user_id,),
    )
    month_totals = query_one(
        """SELECT
             COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) AS month_income,
             COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) AS month_expenses
           FROM transactions WHERE user_id = ? AND transaction_date BETWEEN ? AND ?""",
        (user_id, start_d, end_d),
    )

    total_income = float(totals["total_income"])
    total_expenses = float(totals["total_expenses"])
    balance = total_income - total_expenses
    month_income = float(month_totals["month_income"])
    month_expenses = float(month_totals["month_expenses"])
    month_savings = month_income - month_expenses
    savings_rate = round((month_savings / month_income * 100), 1) if month_income > 0 else 0.0

    # Budgets for selected month
    budget_rows = query_all(
        """SELECT b.*, c.name AS category_name, c.color AS category_color
           FROM budgets b
           LEFT JOIN categories c ON c.id = b.category_id
           WHERE b.user_id = ? AND b.month = ? AND b.year = ?""",
        (user_id, month, year),
    )
    budget_total = 0.0
    budget_spent = 0.0
    budget_items = []
    for b in budget_rows:
        if b["category_id"] is None:
            sp = month_expenses
        else:
            sr = query_one(
                """SELECT COALESCE(SUM(amount), 0) AS s FROM expenses
                   WHERE user_id = ? AND category_id = ? AND expense_date BETWEEN ? AND ?""",
                (user_id, b["category_id"], start_d, end_d),
            )
            sp = float(sr["s"])
        budget_total += float(b["amount"])
        budget_spent += sp
        pct = round((sp / float(b["amount"]) * 100), 1) if float(b["amount"]) > 0 else 0.0
        budget_items.append(
            {
                "id": b["id"],
                "name": b["name"],
                "category_name": b["category_name"] or "All Expenses",
                "amount": float(b["amount"]),
                "spent": sp,
                "remaining": float(b["amount"]) - sp,
                "percent": pct,
                "warning_percent": b["warning_percent"],
            }
        )
    budget_used_pct = round((budget_spent / budget_total * 100), 1) if budget_total > 0 else 0.0

    # Recent transactions
    recent = [
        dict(r)
        for r in query_all(
            """SELECT t.*, c.name AS category_name, c.color AS category_color, c.icon AS category_icon
               FROM transactions t
               JOIN categories c ON c.id = t.category_id
               WHERE t.user_id = ?
               ORDER BY t.transaction_date DESC, t.id DESC
               LIMIT 8""",
            (user_id,),
        )
    ]

    # Category breakdowns (selected month)
    exp_cats = [
        dict(r)
        for r in query_all(
            """SELECT c.name, c.color, COALESCE(SUM(e.amount), 0) AS total
               FROM expenses e
               JOIN categories c ON c.id = e.category_id
               WHERE e.user_id = ? AND e.expense_date BETWEEN ? AND ?
               GROUP BY c.id ORDER BY total DESC""",
            (user_id, start_d, end_d),
        )
    ]
    inc_cats = [
        dict(r)
        for r in query_all(
            """SELECT c.name, c.color, COALESCE(SUM(i.amount), 0) AS total
               FROM income i
               JOIN categories c ON c.id = i.category_id
               WHERE i.user_id = ? AND i.income_date BETWEEN ? AND ?
               GROUP BY c.id ORDER BY total DESC""",
            (user_id, start_d, end_d),
        )
    ]

    # Savings goals summary
    goal_rows = query_all(
        "SELECT * FROM savings_goals WHERE user_id = ? ORDER BY status = 'active' DESC, target_date ASC",
        (user_id,),
    )
    goals = []
    total_goal_target = 0.0
    total_goal_saved = 0.0
    for g in goal_rows:
        t_amt = float(g["target_amount"])
        s_amt = float(g["current_saved_amount"])
        total_goal_target += t_amt
        total_goal_saved += min(s_amt, t_amt)
        pct = min(100.0, round((s_amt / t_amt * 100), 1)) if t_amt > 0 else 0.0
        goals.append(
            {
                "id": g["id"],
                "name": g["name"],
                "target_amount": t_amt,
                "current_saved_amount": s_amt,
                "remaining": max(0.0, t_amt - s_amt),
                "percent": pct,
                "status": g["status"],
                "target_date": g["target_date"],
            }
        )

    # Monthly Income vs Expense chart (12 months for selected year)
    inc_m = {
        r["m"]: float(r["total"])
        for r in query_all(
            """SELECT CAST(strftime('%m', income_date) AS INTEGER) AS m, COALESCE(SUM(amount), 0) AS total
               FROM income WHERE user_id = ? AND strftime('%Y', income_date) = ? GROUP BY m""",
            (user_id, f"{year:04d}"),
        )
    }
    exp_m = {
        r["m"]: float(r["total"])
        for r in query_all(
            """SELECT CAST(strftime('%m', expense_date) AS INTEGER) AS m, COALESCE(SUM(amount), 0) AS total
               FROM expenses WHERE user_id = ? AND strftime('%Y', expense_date) = ? GROUP BY m""",
            (user_id, f"{year:04d}"),
        )
    }
    month_labels = [month_short(m) for m in range(1, 13)]
    monthly_income_series = [round(inc_m.get(m, 0.0), 2) for m in range(1, 13)]
    monthly_expense_series = [round(exp_m.get(m, 0.0), 2) for m in range(1, 13)]

    # Daily expense line chart for selected month
    days_in_month = calendar.monthrange(year, month)[1]
    daily_rows = {
        r["d"]: float(r["total"])
        for r in query_all(
            """SELECT CAST(strftime('%d', expense_date) AS INTEGER) AS d, COALESCE(SUM(amount), 0) AS total
               FROM expenses WHERE user_id = ? AND expense_date BETWEEN ? AND ? GROUP BY d""",
            (user_id, start_d, end_d),
        )
    }
    daily_labels = [str(d) for d in range(1, days_in_month + 1)]
    daily_expense_series = [round(daily_rows.get(d, 0.0), 2) for d in range(1, days_in_month + 1)]

    # Investments summary
    inv_row = query_one(
        "SELECT COALESCE(SUM(invested_amount), 0) AS inv, COALESCE(SUM(current_value), 0) AS val, COUNT(*) AS cnt FROM investments WHERE user_id = ?",
        (user_id,),
    )
    inv_invested = float(inv_row["inv"])
    inv_value = float(inv_row["val"])

    # Upcoming reminders count
    rem_row = query_one(
        "SELECT COUNT(*) AS cnt FROM reminders WHERE user_id = ? AND status = 'pending'",
        (user_id,),
    )
    overdue_row = query_one(
        "SELECT COUNT(*) AS cnt FROM reminders WHERE user_id = ? AND status = 'pending' AND due_date < ?",
        (user_id, today.isoformat()),
    )

    return {
        "year": year,
        "month": month,
        "kpis": {
            "total_income": round(total_income, 2),
            "total_expenses": round(total_expenses, 2),
            "current_balance": round(balance, 2),
            "month_income": round(month_income, 2),
            "month_expenses": round(month_expenses, 2),
            "month_savings": round(month_savings, 2),
            "savings_rate": savings_rate,
            "budget_total": round(budget_total, 2),
            "budget_spent": round(budget_spent, 2),
            "budget_used_pct": budget_used_pct,
            "invested_total": round(inv_invested, 2),
            "investment_value": round(inv_value, 2),
            "investment_pnl": round(inv_value - inv_invested, 2),
            "pending_reminders": int(rem_row["cnt"]),
            "overdue_reminders": int(overdue_row["cnt"]),
            "goals_saved": round(total_goal_saved, 2),
            "goals_target": round(total_goal_target, 2),
            "goals_progress_pct": round((total_goal_saved / total_goal_target * 100), 1) if total_goal_target > 0 else 0.0,
        },
        "recent_transactions": recent,
        "expense_breakdown": exp_cats,
        "income_breakdown": inc_cats,
        "budgets": budget_items,
        "goals": goals,
        "charts": {
            "month_labels": month_labels,
            "monthly_income": monthly_income_series,
            "monthly_expense": monthly_expense_series,
            "daily_labels": daily_labels,
            "daily_expense": daily_expense_series,
            "expense_categories": {
                "labels": [c["name"] for c in exp_cats],
                "values": [round(float(c["total"]), 2) for c in exp_cats],
                "colors": [c["color"] for c in exp_cats],
            },
            "savings_goals": {
                "labels": [g["name"] for g in goals[:6]],
                "saved": [round(g["current_saved_amount"], 2) for g in goals[:6]],
                "remaining": [round(g["remaining"], 2) for g in goals[:6]],
            },
        },
    }
