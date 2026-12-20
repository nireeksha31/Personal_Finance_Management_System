"""Tests for CSV bank statement upload/preview/duplicate prevention, budgets, alerts, and savings goals."""

import io
import re
from datetime import date

import pytest

from database.db import execute, query_one
from tests.conftest import get_csrf, login


def test_bank_statement_csv_upload_preview_and_duplicate_prevention(client, app):
    login(client, "demo_user", "User@123")
    tok = get_csrf(client, "/statements")

    csv_content = (
        "Date,Description,Debit,Credit,Payment Method\n"
        "2026-11-01,Test Payroll Salary Credit,,91000.00,Bank Transfer\n"
        "2026-11-02,Swiggy Lunch Order,540.00,,UPI\n"
        "2026-11-02,Swiggy Lunch Order,540.00,,UPI\n"
    ).encode("utf-8")

    # 1. Upload & preview
    resp = client.post(
        "/statements/upload",
        data={
            "statement_file": (io.BytesIO(csv_content), "nov_statement.csv"),
            "csrf_token": tok,
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Preview Statement" in html
    assert "Dup" in html  # Duplicate row flagged!

    m = re.search(r'name="preview_token"\s+value="([^"]+)"', html)
    assert m is not None
    preview_token = m.group(1)

    # Confirm import including ALL 3 rows — backend must still block the duplicate!
    tok2 = get_csrf(client, "/statements")
    form_data = {
        "csrf_token": tok2,
        "preview_token": preview_token,
        "include_0": "1",
        "include_1": "1",
        "include_2": "1",
    }
    resp2 = client.post("/statements/confirm", data=form_data, follow_redirects=True)
    assert b"2 transaction(s) added" in resp2.data
    assert b"1 duplicate(s) prevented" in resp2.data

    with app.app_context():
        hist = query_one("SELECT * FROM bank_statement_imports ORDER BY id DESC LIMIT 1")
        assert hist["imported_count"] == 2
        assert hist["duplicate_count"] == 1


def test_budget_calculation_and_warning_exceeded_notifications(client, app):
    login(client, "demo_user", "User@123")
    today = date.today()
    tok = get_csrf(client, "/budgets")

    with app.app_context():
        cat_id = query_one("SELECT id FROM categories WHERE name = 'Travel' AND type = 'expense'")["id"]

    # Create a tight Travel budget
    client.post(
        "/budgets/add",
        data={
            "name": "Tight Travel Budget",
            "category_id": str(cat_id),
            "amount": "1000",
            "month": str(today.month),
            "year": str(today.year),
            "warning_percent": "70",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )

    # Add expense reaching 120% of budget
    tok_e = get_csrf(client, "/expenses")
    client.post(
        "/expenses/add",
        data={
            "title": "Cab Trip",
            "amount": "1200",
            "expense_date": today.isoformat(),
            "category_id": str(cat_id),
            "payment_method": "UPI",
            "csrf_token": tok_e,
        },
        follow_redirects=True,
    )

    with app.app_context():
        notif = query_one(
            "SELECT * FROM notifications WHERE title LIKE '%Budget Exceeded: Tight Travel Budget%'"
        )
        assert notif is not None
        assert notif["severity"] == "danger"


def test_savings_goal_contribution_and_auto_completion(client, app):
    login(client, "demo_user", "User@123")
    tok = get_csrf(client, "/goals")
    client.post(
        "/goals/add",
        data={
            "name": "Bike Helmet Fund",
            "target_amount": "5000",
            "current_saved_amount": "3000",
            "target_date": date.today().isoformat(),
            "category": "Gear",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    with app.app_context():
        goal = query_one("SELECT * FROM savings_goals WHERE name = 'Bike Helmet Fund'")
        assert goal["status"] == "active"

    resp = client.post(
        f"/goals/{goal['id']}/contribute",
        data={
            "amount": "2500",
            "contribution_date": date.today().isoformat(),
            "notes": "Final push",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    assert b"COMPLETED" in resp.data
    with app.app_context():
        goal2 = query_one("SELECT * FROM savings_goals WHERE id = ?", (goal["id"],))
        assert goal2["status"] == "completed"
        assert float(goal2["current_saved_amount"]) == 5500.0
        notification = query_one(
            "SELECT * FROM notifications WHERE dedup_key = ?",
            (f"goal-done-{goal['id']}",),
        )
        assert notification is not None


@pytest.mark.parametrize(
    ("notify_goals", "expect_notification"),
    [(1, True), (0, False)],
)
def test_goal_completion_notification_respects_preference(
    client, app, notify_goals, expect_notification
):
    login(client, "demo_user", "User@123")
    with app.app_context():
        execute(
            "UPDATE user_settings SET notify_goals = ? WHERE user_id = "
            "(SELECT id FROM users WHERE username = 'demo_user')",
            (notify_goals,),
        )

    token = get_csrf(client, "/goals")
    client.post(
        "/goals/add",
        data={
            "name": "Notification Preference Goal",
            "target_amount": "100",
            "current_saved_amount": "0",
            "csrf_token": token,
        },
        follow_redirects=True,
    )
    with app.app_context():
        goal = query_one(
            "SELECT id FROM savings_goals WHERE name = 'Notification Preference Goal'"
        )

    client.post(
        f"/goals/{goal['id']}/contribute",
        data={
            "amount": "100",
            "contribution_date": date.today().isoformat(),
            "csrf_token": token,
        },
        follow_redirects=True,
    )
    with app.app_context():
        notification = query_one(
            "SELECT id FROM notifications WHERE dedup_key = ?",
            (f"goal-done-{goal['id']}",),
        )
        assert (notification is not None) is expect_notification
