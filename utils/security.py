"""Security helpers: CSRF protection, audit logging, safe redirects, reset tokens."""

import hashlib
import hmac
import secrets
import smtplib
from email.message import EmailMessage
from typing import Optional
from urllib.parse import urljoin, urlparse

from flask import current_app, g, request, session

from database.db import execute


def generate_csrf_token() -> str:
    """Return the active session CSRF token, creating one if absent."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_token() -> bool:
    """Validate CSRF token from form data or request headers."""
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return True
    expected = session.get("_csrf_token", "")
    provided = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or request.headers.get("X-CSRFToken")
        or ""
    )
    if not provided and request.is_json:
        json_data = request.get_json(silent=True) or {}
        if isinstance(json_data, dict):
            provided = str(json_data.get("csrf_token", ""))
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected, provided)


def is_safe_url(target: Optional[str]) -> bool:
    """Ensure redirect targets stay on the same origin."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a secret token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_reset_token() -> tuple[str, str]:
    """Generate a URL-safe reset token and its SHA-256 hash."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def get_client_ip() -> str:
    """Best-effort client IP address for audit logs."""
    return (request.remote_addr or "unknown")[:64]


def log_audit(
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    details: str = "",
    actor_user_id: Optional[int] = None,
    actor_username: Optional[str] = None,
) -> None:
    """Record an important security or administrative event in audit_logs."""
    try:
        user = getattr(g, "user", None)
        if actor_user_id is None and user:
            actor_user_id = user["id"]
        if actor_username is None:
            actor_username = user["username"] if user else "anonymous"
        ip_addr = ""
        try:
            ip_addr = get_client_ip()
        except RuntimeError:
            ip_addr = "cli"
        execute(
            """INSERT INTO audit_logs
               (actor_user_id, actor_username, action, target_type, target_id, details, ip_address)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                actor_user_id,
                str(actor_username)[:80],
                str(action)[:80],
                str(target_type)[:60],
                str(target_id)[:60],
                str(details)[:500],
                ip_addr,
            ),
        )
    except Exception:
        # Never crash a primary flow due to an audit write issue in edge cases
        current_app.logger.exception("Failed to write audit log for action=%s", action)


def send_reset_email(to_email: str, full_name: str, reset_url: str) -> bool:
    """Send password reset email if SMTP is configured. Returns True if sent."""
    server = current_app.config.get("MAIL_SERVER", "")
    if not server:
        return False
    port = current_app.config.get("MAIL_PORT", 587)
    username = current_app.config.get("MAIL_USERNAME", "")
    password = current_app.config.get("MAIL_PASSWORD", "")
    use_tls = current_app.config.get("MAIL_USE_TLS", True)
    mail_from = current_app.config.get("MAIL_FROM", "no-reply@finledger.local")

    msg = EmailMessage()
    msg["Subject"] = f"{current_app.config['APP_NAME']} - Password Reset Request"
    msg["From"] = mail_from
    msg["To"] = to_email
    msg.set_content(
        f"Hello {full_name},\n\n"
        f"We received a request to reset your password.\n"
        f"Use the link below (valid for {current_app.config['PASSWORD_RESET_EXPIRY_MINUTES']} minutes):\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email."
    )
    try:
        with smtplib.SMTP(server, port, timeout=10) as smtp:
            if use_tls:
                smtp.starttls()
            if username and password:
                smtp.login(username, password)
            smtp.send_message(msg)
        return True
    except Exception:
        current_app.logger.exception("Failed to send password reset email to %s", to_email)
        return False


def get_role_home_endpoint(role_name: Optional[str]) -> str:
    """Return the landing dashboard endpoint name for a given role."""
    if role_name == "admin":
        return "admin.dashboard"
    if role_name == "viewer":
        return "viewer.dashboard"
    return "dashboard.index"
