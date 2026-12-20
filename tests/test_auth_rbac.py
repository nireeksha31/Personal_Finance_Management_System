"""Tests for authentication, CSRF, password reset, RBAC, Admin isolation, Viewer scoping, and user isolation."""

import sqlite3

import pytest
from flask import Flask
from werkzeug.security import check_password_hash

from config import _load_or_create_secret_key
from database.db import init_db, query_one
from models.auth_model import get_user_by_login, verify_password
from tests.conftest import get_csrf, login, logout


def test_production_requires_configured_secret_key(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _load_or_create_secret_key()


@pytest.mark.parametrize(
    ("app_env", "credentials_file_created"),
    [("development", True), ("production", False)],
)
def test_new_demo_accounts_get_random_local_credentials(
    tmp_path, app_env, credentials_file_created
):
    instance_path = tmp_path / "instance"
    flask_app = Flask(
        "seed_test",
        instance_path=str(instance_path),
        instance_relative_config=True,
    )
    db_path = tmp_path / "finance.db"
    flask_app.config.update(
        DATABASE_PATH=str(db_path),
        TESTING=False,
        APP_ENV=app_env,
        APP_NAME="FinLedger",
    )

    with flask_app.app_context():
        init_db()

    credentials_file = instance_path / ".demo_credentials"
    assert credentials_file.is_file() is credentials_file_created
    if not credentials_file_created:
        return
    credentials = dict(
        line.split(": ", 1)
        for line in credentials_file.read_text(encoding="utf-8").splitlines()
    )
    assert set(credentials) == {"admin", "demo_user", "demo_viewer"}
    assert len(set(credentials.values())) == 3

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT username, password_hash FROM users WHERE username IN (?, ?, ?)",
            tuple(credentials),
        ).fetchall()
    hashes = dict(rows)
    assert all(
        check_password_hash(hashes[username], password)
        for username, password in credentials.items()
    )


def test_create_admin_cli_hides_password_and_resets_seeded_admin(app):
    password = "BootstrapSecure99"
    result = app.test_cli_runner().invoke(
        args=["create-admin"],
        input=(
            "admin\n"
            "admin@finledger.local\n"
            "System Administrator\n"
            f"{password}\n"
            f"{password}\n"
        ),
    )

    assert result.exit_code == 0, result.output
    assert "Admin account updated" in result.output
    assert password not in result.output
    with app.app_context():
        admin = get_user_by_login("admin")
        assert admin is not None
        assert admin["role_name"] == "admin"
        assert verify_password(admin, password)


def test_registration_defaults_to_regular_user_and_ignores_role_escalation(client, app):
    token = get_csrf(client, "/register")
    resp = client.post(
        "/register",
        data={
            "full_name": "Test Escalate",
            "username": "newbie",
            "email": "newbie@example.com",
            "phone": "1234567890",
            "password": "Password1",
            "confirm_password": "Password1",
            "role_name": "admin",  # Attempt privilege escalation
            "csrf_token": token,
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        row = query_one(
            """SELECT r.name FROM users u JOIN roles r ON r.id = u.role_id
               WHERE u.username = 'newbie'"""
        )
        assert row is not None
        assert row["name"] == "regular_user"


def test_csrf_protection_blocks_missing_token(client):
    resp = client.post("/login", data={"identifier": "demo_user", "password": "User@123"})
    assert resp.status_code == 400


def test_login_and_role_dashboards(client):
    # Unauthenticated redirect
    r = client.get("/dashboard")
    assert r.status_code == 302

    # Admin login lands on admin dashboard
    resp = login(client, "admin", "Admin@123")
    assert b"Admin Control Center" in resp.data
    logout(client)

    # Regular User login lands on user dashboard
    resp = login(client, "demo_user", "User@123")
    assert b"Financial Dashboard" in resp.data
    logout(client)

    # Viewer login lands on viewer dashboard
    resp = login(client, "demo_viewer", "Viewer@123")
    assert b"Read-Only Shared Overview" in resp.data


def test_admin_cannot_access_private_user_financial_records(client):
    login(client, "admin", "Admin@123")
    for route in ("/dashboard", "/income", "/expenses", "/transactions", "/budgets", "/goals", "/investments", "/insurance", "/reports", "/statements", "/allocations"):
        resp = client.get(route)
        assert resp.status_code == 403, f"Admin should get 403 on {route}, got {resp.status_code}"
    # Admin CAN access admin pages
    assert client.get("/admin/dashboard").status_code == 200
    assert client.get("/admin/users").status_code == 200
    assert client.get("/admin/categories").status_code == 200
    assert client.get("/admin/audit-logs").status_code == 200
    assert client.get("/admin/settings").status_code == 200


def test_regular_user_cannot_access_admin_pages(client):
    login(client, "demo_user", "User@123")
    for route in ("/admin/dashboard", "/admin/users", "/admin/categories", "/admin/audit-logs", "/admin/settings"):
        resp = client.get(route)
        assert resp.status_code == 403, f"Regular user should get 403 on {route}"


def test_viewer_read_only_and_explicit_permission_scoping(client, app):
    with app.app_context():
        owner_id = query_one("SELECT id FROM users WHERE username = 'demo_user'")["id"]

    login(client, "demo_viewer", "Viewer@123")
    # Allowed shared sections
    assert client.get(f"/viewer/shared/{owner_id}/dashboard").status_code == 200
    assert client.get(f"/viewer/shared/{owner_id}/transactions").status_code == 200
    # Denied unshared sections (investments & insurance not granted in seed)
    assert client.get(f"/viewer/shared/{owner_id}/investments").status_code == 403
    assert client.get(f"/viewer/shared/{owner_id}/insurance").status_code == 403
    # Viewer cannot access personal user mutation routes or admin routes
    assert client.get("/income").status_code == 403
    assert client.get("/admin/users").status_code == 403
    token = get_csrf(client, "/viewer/dashboard")
    assert client.post("/income/add", data={"csrf_token": token, "source": "Hack", "amount": "100"}).status_code == 403
    assert client.post("/expenses/add", data={"csrf_token": token, "title": "Hack", "amount": "100"}).status_code == 403


def test_admin_role_assignment_and_deactivation_audit_logged(client, app):
    login(client, "admin", "Admin@123")
    with app.app_context():
        user_id = query_one("SELECT id FROM users WHERE username = 'demo_viewer'")["id"]
        reg_role_id = query_one("SELECT id FROM roles WHERE name = 'regular_user'")["id"]

    token = get_csrf(client, "/admin/users")
    resp = client.post(
        f"/admin/users/{user_id}/role",
        data={"role_id": str(reg_role_id), "csrf_token": token},
        follow_redirects=True,
    )
    assert resp.status_code == 200

    # Deactivate user
    resp = client.post(
        f"/admin/users/{user_id}/toggle-status",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert resp.status_code == 200

    with app.app_context():
        u = query_one("SELECT is_active, role_id FROM users WHERE id = ?", (user_id,))
        assert u["is_active"] == 0
        assert u["role_id"] == reg_role_id
        audit = query_one("SELECT action FROM audit_logs WHERE action = 'ADMIN_ROLE_CHANGED'")
        assert audit is not None

    # Deactivated account cannot log in
    logout(client)
    resp = login(client, "demo_viewer", "Viewer@123")
    assert b"deactivated" in resp.data.lower()


def test_user_data_isolation(client, app):
    # Register a second regular user
    tok = get_csrf(client, "/register")
    client.post(
        "/register",
        data={
            "full_name": "Second User",
            "username": "user_two",
            "email": "two@example.com",
            "password": "Password2",
            "confirm_password": "Password2",
            "csrf_token": tok,
        },
    )
    with app.app_context():
        demo_inc = query_one(
            "SELECT i.id FROM income i JOIN users u ON u.id = i.user_id WHERE u.username = 'demo_user' LIMIT 1"
        )["id"]

    login(client, "user_two", "Password2")
    # Dashboard shows zero income for brand new user_two
    r = client.get("/api/dashboard/data")
    assert r.status_code == 200
    assert r.get_json()["kpis"]["total_income"] == 0.0

    # Attempt to delete demo_user's income record
    t2 = get_csrf(client, "/income")
    client.post(f"/income/{demo_inc}/delete", data={"csrf_token": t2}, follow_redirects=True)
    with app.app_context():
        still_exists = query_one("SELECT id FROM income WHERE id = ?", (demo_inc,))
        assert still_exists is not None


def test_forgot_and_reset_password_flow(client, app):
    with app.app_context():
        app.config["APP_ENV"] = "development"
        from models.auth_model import create_password_reset_token, get_user_by_email
        from utils.security import generate_reset_token

        u = get_user_by_email("user@finledger.local")
        raw, hashed = generate_reset_token()
        create_password_reset_token(u["id"], hashed, 30)

    tok = get_csrf(client, f"/reset-password/{raw}")
    resp = client.post(
        f"/reset-password/{raw}",
        data={"password": "NewPassword99", "confirm_password": "NewPassword99", "csrf_token": tok},
        follow_redirects=True,
    )
    assert b"reset" in resp.data.lower()

    # Old password fails, new password works
    bad = login(client, "demo_user", "User@123")
    assert b"invalid" in bad.data.lower()
    good = login(client, "demo_user", "NewPassword99")
    assert b"Financial Dashboard" in good.data
