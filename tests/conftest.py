"""Pytest fixtures providing isolated temporary SQLite databases and authenticated clients."""

import re
import tempfile
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig
from database.db import query_one
from models.auth_model import update_password


TEST_ACCOUNT_PASSWORDS = {
    "admin": "Admin@123",
    "demo_user": "User@123",
    "demo_viewer": "Viewer@123",
}


def set_test_account_passwords(flask_app):
    """Assign predictable credentials to demo accounts in isolated test databases."""
    with flask_app.app_context():
        for username, password in TEST_ACCOUNT_PASSWORDS.items():
            user = query_one("SELECT id FROM users WHERE username = ?", (username,))
            if user:
                update_password(user["id"], password)


@pytest.fixture()
def temp_db_path():
    with tempfile.TemporaryDirectory() as tmp:
        yield str(Path(tmp) / "test_finance.db"), str(Path(tmp) / "uploads")


@pytest.fixture()
def app(temp_db_path):
    db_path, upload_dir = temp_db_path

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_path
        UPLOAD_FOLDER = upload_dir

    flask_app = create_app(LocalTestConfig)
    set_test_account_passwords(flask_app)
    yield flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


def get_csrf(client, url="/login") -> str:
    resp = client.get(url)
    html = resp.get_data(as_text=True)
    m = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
    if not m:
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    return m.group(1) if m else ""


def login(client, identifier: str, password: str):
    token = get_csrf(client, "/login")
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password, "csrf_token": token},
        follow_redirects=True,
    )


def logout(client):
    token = get_csrf(client, "/profile")
    return client.post("/logout", data={"csrf_token": token}, follow_redirects=True)
