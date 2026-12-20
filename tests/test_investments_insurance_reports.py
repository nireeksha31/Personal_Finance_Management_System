"""Tests for investments, insurance, income allocations, reminders, reports, and CSV exports."""

from datetime import date, timedelta

from database.db import query_one
from tests.conftest import get_csrf, login


def test_investment_and_mutual_fund_pnl(client, app):
    login(client, "demo_user", "User@123")
    tok = get_csrf(client, "/investments")
    resp = client.post(
        "/investments/add",
        data={
            "name": "Test Midcap Fund",
            "category": "Mutual Fund",
            "invested_amount": "50000",
            "current_value": "60000",
            "investment_date": date.today().isoformat(),
            "fund_name": "Parag Parikh Test MF",
            "amc_name": "PPFAS",
            "scheme_type": "Flexi Cap",
            "folio_number": "TEST-123",
            "units": "1000",
            "avg_nav": "50",
            "current_nav": "60",
            "sip_amount": "5000",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    assert b"Test Midcap Fund" in resp.data
    assert b"20.0%" in resp.data

    with app.app_context():
        mf = query_one("SELECT * FROM mutual_funds WHERE folio_number = 'TEST-123'")
        assert mf is not None


def test_insurance_policy_and_auto_reminder(client, app):
    login(client, "demo_user", "User@123")
    tok = get_csrf(client, "/insurance")
    today = date.today()
    resp = client.post(
        "/insurance/add",
        data={
            "provider": "Star Health",
            "policy_name": "Family Shield",
            "policy_number": "SH-998877",
            "insurance_type": "Health",
            "sum_assured": "500000",
            "premium_amount": "12500",
            "payment_frequency": "Yearly",
            "start_date": today.isoformat(),
            "renewal_date": (today + timedelta(days=10)).isoformat(),
            "expiry_date": (today + timedelta(days=10)).isoformat(),
            "create_reminder": "1",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    assert b"Family Shield" in resp.data
    with app.app_context():
        assert query_one("SELECT id FROM insurance_policies WHERE policy_number = 'SH-998877'") is not None
        assert query_one("SELECT id FROM reminders WHERE title = 'Insurance Premium: Family Shield'") is not None


def test_income_allocation_validates_sum_100(client):
    login(client, "demo_user", "User@123")
    tok = get_csrf(client, "/allocations")

    # Invalid sum (90%)
    bad = client.post(
        "/allocations/save",
        data={
            "pct_needs": "50",
            "pct_wants": "20",
            "pct_savings": "10",
            "pct_investments": "10",
            "pct_other": "0",
            "csrf_token": tok,
        },
        follow_redirects=True,
    )
    assert b"100%" in bad.data

    # Preset 50/30/20
    good = client.post(
        "/allocations/save",
        data={"preset": "50_30_20_pure", "csrf_token": tok},
        follow_redirects=True,
    )
    assert b"preset applied" in good.data.lower()


def test_reports_and_csv_exports(client):
    login(client, "demo_user", "User@123")
    for rep_type in ("daily", "weekly", "monthly", "yearly", "income", "expense", "category", "savings", "investment"):
        r = client.get(f"/reports?type={rep_type}")
        assert r.status_code == 200
        exp = client.get(f"/reports/export?type={rep_type}")
        assert exp.status_code == 200
        assert "text/csv" in exp.content_type
        assert len(exp.data) > 10

    # Transactions CSV export
    tx_exp = client.get("/transactions/export")
    assert tx_exp.status_code == 200
    assert "text/csv" in tx_exp.content_type
