"""Tests for Income CRUD, Expense CRUD, unified transactions sync, and persistence across restarts."""

from datetime import date

from app import create_app
from config import TestConfig
from database.db import query_one
from tests.conftest import get_csrf, login, set_test_account_passwords


def test_income_and_expense_crud_sync_with_transactions(client, app):
    login(client, "demo_user", "User@123")
    today_iso = date.today().isoformat()

    with app.app_context():
        inc_cat = query_one("SELECT id FROM categories WHERE name = 'Bonus' AND type = 'income'")["id"]
        exp_cat = query_one("SELECT id FROM categories WHERE name = 'Groceries' AND type = 'expense'")["id"]

    # Add income
    tok = get_csrf(client, "/income")
    resp = client.post(
        "/income/add",
        data={
            "source": "Annual Performance Bonus",
            "amount": "25000.50",
            "income_date": today_iso,
            "category_id": str(inc_cat),
            "payment_method": "Bank Transfer",
            "description": "FY bonus",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    assert b"Annual Performance Bonus" in resp.data

    with app.app_context():
        inc_row = query_one("SELECT * FROM income WHERE source = 'Annual Performance Bonus'")
        assert inc_row is not None
        tx_row = query_one("SELECT * FROM transactions WHERE source_table = 'income' AND source_id = ?", (inc_row["id"],))
        assert tx_row is not None
        assert float(tx_row["amount"]) == 25000.50

    # Edit income
    client.post(
        f"/income/{inc_row['id']}/edit",
        data={
            "source": "Updated Bonus",
            "amount": "30000",
            "income_date": today_iso,
            "category_id": str(inc_cat),
            "payment_method": "Bank Transfer",
            "description": "Revised",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    with app.app_context():
        tx_row = query_one("SELECT * FROM transactions WHERE source_table = 'income' AND source_id = ?", (inc_row["id"],))
        assert tx_row["title"] == "Updated Bonus"
        assert float(tx_row["amount"]) == 30000.0

    # Add expense
    tok_e = get_csrf(client, "/expenses")
    client.post(
        "/expenses/add",
        data={
            "title": "Organic Market",
            "amount": "1250.75",
            "expense_date": today_iso,
            "category_id": str(exp_cat),
            "payment_method": "UPI",
            "description": "Veggies",
            "csrf_token": tok_e,
        },
        follow_redirects=True,
    )
    with app.app_context():
        exp_row = query_one("SELECT * FROM expenses WHERE title = 'Organic Market'")
        assert exp_row is not None
        assert query_one("SELECT * FROM transactions WHERE source_table = 'expenses' AND source_id = ?", (exp_row["id"],)) is not None

    # Delete both & confirm cascade sync
    client.post(f"/income/{inc_row['id']}/delete", data={"csrf_token": tok}, follow_redirects=True)
    client.post(f"/expenses/{exp_row['id']}/delete", data={"csrf_token": tok_e}, follow_redirects=True)
    with app.app_context():
        assert query_one("SELECT * FROM transactions WHERE source_table = 'income' AND source_id = ?", (inc_row["id"],)) is None
        assert query_one("SELECT * FROM transactions WHERE source_table = 'expenses' AND source_id = ?", (exp_row["id"],)) is None


def test_database_persistence_across_app_restart(temp_db_path):
    db_path, upload_dir = temp_db_path

    class Cfg(TestConfig):
        DATABASE_PATH = db_path
        UPLOAD_FOLDER = upload_dir

    app1 = create_app(Cfg)
    set_test_account_passwords(app1)
    c1 = app1.test_client()
    login(c1, "demo_user", "User@123")
    with app1.app_context():
        cat_id = query_one("SELECT id FROM categories WHERE name = 'Salary' AND type = 'income'")["id"]
    tok = get_csrf(c1, "/income")
    c1.post(
        "/income/add",
        data={
            "source": "Persistence Check Income",
            "amount": "7777",
            "income_date": date.today().isoformat(),
            "category_id": str(cat_id),
            "payment_method": "Cash",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )

    # Recreate a brand new Flask app instance pointing at the same SQLite file
    app2 = create_app(Cfg)
    with app2.app_context():
        persisted = query_one("SELECT * FROM income WHERE source = 'Persistence Check Income'")
        assert persisted is not None
        assert float(persisted["amount"]) == 7777.0
