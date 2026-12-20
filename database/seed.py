"""Idempotent seed data for roles, default categories, app settings, and starter accounts."""

import sqlite3
import secrets
from datetime import date, timedelta
from pathlib import Path

from flask import current_app
from werkzeug.security import generate_password_hash

DEFAULT_ROLES = [
    ("admin", "Admin", "Manages users, roles, default categories, system settings, and audit logs."),
    ("regular_user", "Regular User", "Full access to personal financial tracking, planning, and reports."),
    ("viewer", "Viewer", "Read-only access to explicitly permitted shared financial views."),
]

DEFAULT_CATEGORIES = [
    # Income categories
    ("Salary", "income", "other", "bi-briefcase", "#10b981"),
    ("Freelance", "income", "other", "bi-laptop", "#06b6d4"),
    ("Business Income", "income", "other", "bi-shop", "#0ea5e9"),
    ("Dividends & Interest", "income", "investments", "bi-graph-up-arrow", "#14b8a6"),
    ("Rental Income", "income", "other", "bi-house-check", "#22c55e"),
    ("Bonus", "income", "other", "bi-award", "#84cc16"),
    ("Refund / Cashback", "income", "other", "bi-arrow-return-left", "#6366f1"),
    ("Other Income", "income", "other", "bi-cash-coin", "#64748b"),
    # Expense categories
    ("Housing & Rent", "expense", "needs", "bi-house-door", "#4f46e5"),
    ("Groceries", "expense", "needs", "bi-basket2", "#16a34a"),
    ("Utilities & Bills", "expense", "needs", "bi-lightning-charge", "#eab308"),
    ("Transportation", "expense", "needs", "bi-fuel-pump", "#0284c7"),
    ("Healthcare", "expense", "needs", "bi-heart-pulse", "#ef4444"),
    ("Insurance", "expense", "needs", "bi-shield-check", "#0d9488"),
    ("Education", "expense", "needs", "bi-book", "#7c3aed"),
    ("EMI / Loan", "expense", "needs", "bi-bank", "#dc2626"),
    ("Dining Out", "expense", "wants", "bi-cup-hot", "#f97316"),
    ("Shopping", "expense", "wants", "bi-bag", "#ec4899"),
    ("Entertainment", "expense", "wants", "bi-controller", "#a855f7"),
    ("Travel", "expense", "wants", "bi-airplane", "#06b6d4"),
    ("Subscriptions", "expense", "wants", "bi-repeat", "#8b5cf6"),
    ("Personal Care", "expense", "wants", "bi-sparkles", "#f43f5e"),
    ("Savings Transfer", "expense", "savings", "bi-piggy-bank", "#10b981"),
    ("Investment / SIP", "expense", "investments", "bi-graph-up", "#2563eb"),
    ("Other Expense", "expense", "other", "bi-three-dots", "#64748b"),
]

DEFAULT_APP_SETTINGS = [
    ("app_name", "FinLedger", "Displayed application name across the portal."),
    ("allow_registration", "1", "Allow new users to register Regular User accounts (1=Yes, 0=No)."),
    ("default_currency", "INR", "Default currency assigned to newly registered users."),
    ("default_budget_warning_percent", "80", "Default budget warning threshold percentage for new users."),
    ("max_upload_mb", "5", "Maximum allowed CSV bank statement upload size in MB."),
    ("session_timeout_hours", "8", "Session expiry duration in hours."),
    ("maintenance_notice", "", "Optional announcement banner displayed on dashboards."),
]

DEFAULT_ALLOCATIONS = [
    ("Needs", "needs", 50.0, "#4f46e5", "Essential living costs: rent, groceries, bills, transport, insurance, healthcare.", 1),
    ("Wants", "wants", 30.0, "#f59e0b", "Lifestyle spending: dining, shopping, entertainment, travel, subscriptions.", 2),
    ("Savings", "savings", 12.0, "#10b981", "Emergency fund, short-term goals, and liquid reserves.", 3),
    ("Investments", "investments", 8.0, "#0ea5e9", "Long-term wealth building: mutual funds, SIPs, stocks, retirement.", 4),
    ("Other", "other", 0.0, "#64748b", "Miscellaneous or uncategorized allocations.", 5),
]

DEFAULT_RULES = [
    ("salary", "income", "Salary", 10),
    ("payroll", "income", "Salary", 10),
    ("freelance", "income", "Freelance", 15),
    ("dividend", "income", "Dividends & Interest", 15),
    ("interest credit", "income", "Dividends & Interest", 15),
    ("refund", "income", "Refund / Cashback", 15),
    ("cashback", "income", "Refund / Cashback", 15),
    ("rent", "expense", "Housing & Rent", 10),
    ("bigbasket", "expense", "Groceries", 10),
    ("dmart", "expense", "Groceries", 10),
    ("grocery", "expense", "Groceries", 15),
    ("supermarket", "expense", "Groceries", 15),
    ("electricity", "expense", "Utilities & Bills", 10),
    ("broadband", "expense", "Utilities & Bills", 10),
    ("airtel", "expense", "Utilities & Bills", 15),
    ("jio", "expense", "Utilities & Bills", 15),
    ("swiggy", "expense", "Dining Out", 10),
    ("zomato", "expense", "Dining Out", 10),
    ("starbucks", "expense", "Dining Out", 15),
    ("uber", "expense", "Transportation", 10),
    ("ola", "expense", "Transportation", 10),
    ("petrol", "expense", "Transportation", 15),
    ("fuel", "expense", "Transportation", 15),
    ("metro", "expense", "Transportation", 15),
    ("amazon", "expense", "Shopping", 10),
    ("flipkart", "expense", "Shopping", 10),
    ("myntra", "expense", "Shopping", 10),
    ("netflix", "expense", "Subscriptions", 10),
    ("spotify", "expense", "Subscriptions", 10),
    ("hotstar", "expense", "Subscriptions", 10),
    ("pharmacy", "expense", "Healthcare", 10),
    ("hospital", "expense", "Healthcare", 10),
    ("apollo", "expense", "Healthcare", 10),
    ("insurance", "expense", "Insurance", 10),
    ("lic", "expense", "Insurance", 10),
    ("sip", "expense", "Investment / SIP", 10),
    ("mutual fund", "expense", "Investment / SIP", 10),
    ("zerodha", "expense", "Investment / SIP", 10),
    ("groww", "expense", "Investment / SIP", 10),
    ("emi", "expense", "EMI / Loan", 10),
    ("movie", "expense", "Entertainment", 15),
    ("bookmyshow", "expense", "Entertainment", 10),
    ("flight", "expense", "Travel", 10),
    ("irctc", "expense", "Travel", 10),
    ("hotel", "expense", "Travel", 15),
]


def seed_defaults(conn: sqlite3.Connection) -> None:
    """Seed baseline roles, categories, app settings, and default demo accounts if empty."""
    for name, display_name, desc in DEFAULT_ROLES:
        conn.execute(
            "INSERT OR IGNORE INTO roles (name, display_name, description) VALUES (?, ?, ?)",
            (name, display_name, desc),
        )

    for name, cat_type, bucket, icon, color in DEFAULT_CATEGORIES:
        exists = conn.execute(
            "SELECT id FROM categories WHERE lower(name) = lower(?) AND type = ? AND user_id IS NULL",
            (name, cat_type),
        ).fetchone()
        if not exists:
            conn.execute(
                """INSERT INTO categories (name, type, allocation_bucket, icon, color, is_default, user_id)
                   VALUES (?, ?, ?, ?, ?, 1, NULL)""",
                (name, cat_type, bucket, icon, color),
            )

    for key, value, desc in DEFAULT_APP_SETTINGS:
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value, description) VALUES (?, ?, ?)",
            (key, value, desc),
        )

    # Seed initial accounts only if no users exist yet
    user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        credentials = _seed_demo_accounts(conn)
        if (
            not current_app.config.get("TESTING")
            and current_app.config.get("APP_ENV", "development") != "production"
        ):
            credentials_file = Path(current_app.instance_path) / ".demo_credentials"
            credentials_file.parent.mkdir(parents=True, exist_ok=True)
            credentials_file.write_text(
                "\n".join(f"{username}: {password}" for username, password in credentials.items())
                + "\n",
                encoding="utf-8",
            )


def seed_user_defaults(conn: sqlite3.Connection, user_id: int) -> None:
    """Create default settings, income allocations, and categorization rules for a new user."""
    cur_currency = conn.execute(
        "SELECT value FROM app_settings WHERE key = 'default_currency'"
    ).fetchone()
    cur_warn = conn.execute(
        "SELECT value FROM app_settings WHERE key = 'default_budget_warning_percent'"
    ).fetchone()
    currency = cur_currency[0] if cur_currency else "INR"
    warn_pct = int(cur_warn[0]) if cur_warn and str(cur_warn[0]).isdigit() else 80

    conn.execute(
        """INSERT OR IGNORE INTO user_settings
           (user_id, currency, theme, budget_warning_percent)
           VALUES (?, ?, 'light', ?)""",
        (user_id, currency, warn_pct),
    )

    for name, key, pct, color, desc, order in DEFAULT_ALLOCATIONS:
        conn.execute(
            """INSERT OR IGNORE INTO income_allocations
               (user_id, bucket_name, bucket_key, percentage, color, description, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, name, key, pct, color, desc, order),
        )

    cat_rows = conn.execute(
        "SELECT id, name, type FROM categories WHERE user_id IS NULL"
    ).fetchall()
    cat_map = {(r[1].lower(), r[2]): r[0] for r in cat_rows}

    existing_rules = conn.execute(
        "SELECT COUNT(*) FROM categorization_rules WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    if existing_rules == 0:
        for keyword, tx_type, cat_name, priority in DEFAULT_RULES:
            cat_id = cat_map.get((cat_name.lower(), tx_type))
            if cat_id:
                conn.execute(
                    """INSERT INTO categorization_rules
                       (user_id, keyword, transaction_type, category_id, priority, is_active)
                       VALUES (?, ?, ?, ?, ?, 1)""",
                    (user_id, keyword, tx_type, cat_id, priority),
                )


def _seed_demo_accounts(conn: sqlite3.Connection) -> dict[str, str]:
    """Create starter Admin, Regular User, and Viewer accounts with realistic demo data."""
    roles = {r[1]: r[0] for r in conn.execute("SELECT id, name FROM roles").fetchall()}
    credentials = {
        "admin": secrets.token_urlsafe(32),
        "demo_user": secrets.token_urlsafe(32),
        "demo_viewer": secrets.token_urlsafe(32),
    }

    admin_id = conn.execute(
        """INSERT INTO users (username, email, password_hash, full_name, phone, role_id, is_active)
           VALUES (?, ?, ?, ?, ?, ?, 1)""",
        (
            "admin",
            "admin@finledger.local",
            generate_password_hash(credentials["admin"]),
            "System Administrator",
            "+91 90000 00001",
            roles["admin"],
        ),
    ).lastrowid
    conn.execute(
        "INSERT OR IGNORE INTO user_settings (user_id, currency, theme, budget_warning_percent) VALUES (?, 'INR', 'light', 80)",
        (admin_id,),
    )

    user_id = conn.execute(
        """INSERT INTO users (username, email, password_hash, full_name, phone, role_id, is_active)
           VALUES (?, ?, ?, ?, ?, ?, 1)""",
        (
            "demo_user",
            "user@finledger.local",
            generate_password_hash(credentials["demo_user"]),
            "Aarav Sharma",
            "+91 98765 43210",
            roles["regular_user"],
        ),
    ).lastrowid
    seed_user_defaults(conn, user_id)
    conn.execute(
        "UPDATE user_settings SET monthly_income_target = 95000 WHERE user_id = ?",
        (user_id,),
    )

    viewer_id = conn.execute(
        """INSERT INTO users (username, email, password_hash, full_name, phone, role_id, is_active)
           VALUES (?, ?, ?, ?, ?, ?, 1)""",
        (
            "demo_viewer",
            "viewer@finledger.local",
            generate_password_hash(credentials["demo_viewer"]),
            "Priya Verma",
            "+91 98765 11122",
            roles["viewer"],
        ),
    ).lastrowid
    conn.execute(
        "INSERT OR IGNORE INTO user_settings (user_id, currency, theme, budget_warning_percent) VALUES (?, 'INR', 'light', 80)",
        (viewer_id,),
    )

    # Grant explicit read-only viewer access from demo_user to demo_viewer
    conn.execute(
        """INSERT OR IGNORE INTO viewer_permissions
           (owner_id, viewer_id, can_view_dashboard, can_view_transactions, can_view_budgets,
            can_view_goals, can_view_investments, can_view_insurance, can_view_reports, notes)
           VALUES (?, ?, 1, 1, 1, 1, 0, 0, 1, 'Shared family budget & reports overview')""",
        (user_id, viewer_id),
    )

    # Sample financial records for demo_user across last 4 months
    cat_map = {
        (r[1], r[2]): r[0]
        for r in conn.execute("SELECT id, name, type FROM categories WHERE user_id IS NULL").fetchall()
    }
    today = date.today()

    def _add_income(source: str, amount: float, dt: date, cat: str, method: str, desc: str) -> None:
        cid = cat_map.get((cat, "income")) or cat_map[("Other Income", "income")]
        inc_id = conn.execute(
            """INSERT INTO income (user_id, category_id, source, amount, income_date, payment_method, description)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, cid, source, amount, dt.isoformat(), method, desc),
        ).lastrowid
        conn.execute(
            """INSERT INTO transactions (user_id, category_id, type, title, amount, transaction_date, payment_method, description, source_table, source_id)
               VALUES (?, ?, 'income', ?, ?, ?, ?, ?, 'income', ?)""",
            (user_id, cid, source, amount, dt.isoformat(), method, desc, inc_id),
        )

    def _add_expense(title: str, amount: float, dt: date, cat: str, method: str, desc: str) -> None:
        cid = cat_map.get((cat, "expense")) or cat_map[("Other Expense", "expense")]
        exp_id = conn.execute(
            """INSERT INTO expenses (user_id, category_id, title, amount, expense_date, payment_method, description)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, cid, title, amount, dt.isoformat(), method, desc),
        ).lastrowid
        conn.execute(
            """INSERT INTO transactions (user_id, category_id, type, title, amount, transaction_date, payment_method, description, source_table, source_id)
               VALUES (?, ?, 'expense', ?, ?, ?, ?, ?, 'expenses', ?)""",
            (user_id, cid, title, amount, dt.isoformat(), method, desc, exp_id),
        )

    # Seed 4 months of income & expenses so charts look rich immediately
    for months_ago in range(3, -1, -1):
        y = today.year
        m = today.month - months_ago
        while m <= 0:
            m += 12
            y -= 1
        d1 = date(y, m, 1)
        _add_income("Monthly Salary", 85000, d1, "Salary", "Bank Transfer", "Tech Corp Payroll")
        if months_ago % 2 == 0:
            _add_income("UI Consulting Project", 14500, date(y, m, min(12, today.day if months_ago == 0 else 12)), "Freelance", "Bank Transfer", "Client milestone payment")
        _add_expense("Apartment Rent", 22000, date(y, m, min(3, today.day if months_ago == 0 else 3)), "Housing & Rent", "Bank Transfer", "Monthly house rent")
        _add_expense("Monthly Groceries", 6800 + months_ago * 450, date(y, m, min(6, today.day if months_ago == 0 else 6)), "Groceries", "UPI", "Supermarket & fresh produce")
        _add_expense("Electricity & Internet", 3150 + months_ago * 120, date(y, m, min(8, today.day if months_ago == 0 else 8)), "Utilities & Bills", "Net Banking", "Power & fiber broadband")
        _add_expense("Fuel & Commute", 3400, date(y, m, min(10, today.day if months_ago == 0 else 10)), "Transportation", "Credit Card", "Petrol and metro card recharge")
        _add_expense("Dining & Coffee", 2950 + (1200 if months_ago == 0 else 0), date(y, m, min(11, today.day if months_ago == 0 else 11)), "Dining Out", "UPI", "Weekend restaurants & cafes")
        _add_expense("Index Fund SIP", 12000, date(y, m, min(5, today.day if months_ago == 0 else 5)), "Investment / SIP", "Auto Debit", "Nifty 50 Index monthly SIP")
        if months_ago in (0, 2):
            _add_expense("Online Shopping", 4200 if months_ago == 0 else 2800, date(y, m, min(14, today.day if months_ago == 0 else 14)), "Shopping", "Credit Card", "Clothing & home essentials")
        _add_expense("Streaming Subscriptions", 949, date(y, m, min(2, today.day if months_ago == 0 else 2)), "Subscriptions", "Credit Card", "Video & music streaming")

    # Current month budgets
    budgets_seed = [
        ("Groceries", "Monthly Groceries Budget", 8000, 80),
        ("Dining Out", "Dining & Takeout", 4000, 75),
        ("Utilities & Bills", "Utilities & Telecom", 4500, 80),
        ("Shopping", "Lifestyle Shopping", 4000, 80),
        ("Transportation", "Commute & Fuel", 5000, 80),
    ]
    for cat_name, b_name, amt, warn in budgets_seed:
        cid = cat_map.get((cat_name, "expense"))
        conn.execute(
            """INSERT INTO budgets (user_id, category_id, name, amount, month, year, warning_percent, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'Starter budget')""",
            (user_id, cid, b_name, amt, today.month, today.year, warn),
        )

    # Savings goals
    g1 = conn.execute(
        """INSERT INTO savings_goals (user_id, name, target_amount, current_saved_amount, target_date, category, status, notes)
           VALUES (?, 'Emergency Fund (6 Months)', 300000, 185000, ?, 'Emergency', 'active', 'Liquid reserve in high-yield savings')""",
        (user_id, (today + timedelta(days=240)).isoformat()),
    ).lastrowid
    conn.execute(
        """INSERT INTO savings_contributions (goal_id, user_id, amount, contribution_date, notes)
           VALUES (?, ?, 15000, ?, 'Monthly auto transfer')""",
        (g1, user_id, (today - timedelta(days=10)).isoformat()),
    )

    g2 = conn.execute(
        """INSERT INTO savings_goals (user_id, name, target_amount, current_saved_amount, target_date, category, status, notes)
           VALUES (?, 'Vacation Trip', 80000, 42000, ?, 'Travel', 'active', 'Annual holiday savings')""",
        (user_id, (today + timedelta(days=150)).isoformat()),
    ).lastrowid
    conn.execute(
        """INSERT INTO savings_contributions (goal_id, user_id, amount, contribution_date, notes)
           VALUES (?, ?, 8000, ?, 'Bonus set-aside')""",
        (g2, user_id, (today - timedelta(days=22)).isoformat()),
    )

    conn.execute(
        """INSERT INTO savings_goals (user_id, name, target_amount, current_saved_amount, target_date, category, status, completed_at, notes)
           VALUES (?, 'New Laptop Fund', 65000, 65000, ?, 'Gadgets', 'completed', datetime('now'), 'Goal reached and reserved')""",
        (user_id, (today - timedelta(days=15)).isoformat()),
    )

    # Investments & Mutual Fund
    inv1 = conn.execute(
        """INSERT INTO investments (user_id, name, category, invested_amount, investment_date, current_value, notes)
           VALUES (?, 'Nifty 50 Index Direct Growth', 'Mutual Fund', 180000, ?, 214500, 'Long-term passive core portfolio (manual estimate)')""",
        (user_id, (today - timedelta(days=420)).isoformat()),
    ).lastrowid
    conn.execute(
        """INSERT INTO mutual_funds (investment_id, user_id, fund_name, amc_name, scheme_type, folio_number, units, avg_nav, current_nav, sip_amount)
           VALUES (?, ?, 'UTI Nifty 50 Index Fund - Direct Plan', 'UTI Mutual Fund', 'Equity Index', 'UTI-889241', 1420.5, 126.72, 151.00, 12000)""",
        (inv1, user_id),
    )

    conn.execute(
        """INSERT INTO investments (user_id, name, category, invested_amount, investment_date, current_value, notes)
           VALUES (?, 'Public Provident Fund (PPF)', 'PPF / EPF', 150000, ?, 169200, 'Tax-saving long-term debt allocation')""",
        (user_id, (today - timedelta(days=540)).isoformat()),
    )
    conn.execute(
        """INSERT INTO investments (user_id, name, category, invested_amount, investment_date, current_value, notes)
           VALUES (?, 'Bank Fixed Deposit', 'Fixed Deposit', 100000, ?, 107100, '1-year cumulative FD at 7.1%')""",
        (user_id, (today - timedelta(days=260)).isoformat()),
    )

    # Insurance policies
    conn.execute(
        """INSERT INTO insurance_policies
           (user_id, provider, policy_name, policy_number, insurance_type, sum_assured, premium_amount, payment_frequency, start_date, renewal_date, expiry_date, status, notes)
           VALUES (?, 'HDFC Ergo', 'Optima Secure Health Plan', 'HLT-2025-4410', 'Health', 1000000, 18500, 'Yearly', ?, ?, ?, 'active', 'Family floater health coverage')""",
        (
            user_id,
            (today - timedelta(days=345)).isoformat(),
            (today + timedelta(days=20)).isoformat(),
            (today + timedelta(days=20)).isoformat(),
        ),
    )
    conn.execute(
        """INSERT INTO insurance_policies
           (user_id, provider, policy_name, policy_number, insurance_type, sum_assured, premium_amount, payment_frequency, start_date, renewal_date, expiry_date, status, notes)
           VALUES (?, 'ICICI Prudential', 'iProtect Smart Term', 'TRM-2023-9821', 'Term Life', 10000000, 14200, 'Yearly', ?, ?, ?, 'active', 'Pure term life protection')""",
        (
            user_id,
            (today - timedelta(days=600)).isoformat(),
            (today + timedelta(days=130)).isoformat(),
            (today + timedelta(days=130)).isoformat(),
        ),
    )

    # Reminders (1 overdue, 2 upcoming)
    conn.execute(
        """INSERT INTO reminders (user_id, title, reminder_type, amount, due_date, recurrence, priority, status, notes)
           VALUES (?, 'Credit Card Statement Bill', 'bill', 11200, ?, 'monthly', 'high', 'pending', 'Pay full amount before late fee')""",
        (user_id, (today - timedelta(days=2)).isoformat()),
    )
    conn.execute(
        """INSERT INTO reminders (user_id, title, reminder_type, amount, due_date, recurrence, priority, status, notes)
           VALUES (?, 'Monthly Rent Payment', 'bill', 22000, ?, 'monthly', 'high', 'pending', 'Transfer to landlord')""",
        (user_id, (today + timedelta(days=12)).isoformat()),
    )
    conn.execute(
        """INSERT INTO reminders (user_id, title, reminder_type, amount, due_date, recurrence, priority, status, notes)
           VALUES (?, 'Health Insurance Renewal', 'insurance', 18500, ?, 'yearly', 'medium', 'pending', 'Review coverage before renewal')""",
        (user_id, (today + timedelta(days=20)).isoformat()),
    )

    # Initial audit log entry
    conn.execute(
        """INSERT INTO audit_logs (actor_user_id, actor_username, action, target_type, target_id, details, ip_address)
           VALUES (?, 'system', 'SYSTEM_INITIALIZED', 'database', 'schema', 'Initial schema and starter accounts seeded.', '127.0.0.1')""",
        (admin_id,),
    )
    return credentials
