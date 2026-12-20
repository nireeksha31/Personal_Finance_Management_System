"""Main Flask application factory and entry point for FinLedger."""

import os
from pathlib import Path

import click
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from config import Config
from database.db import execute, init_app as init_db_app
from models.auth_model import (
    create_user,
    get_all_app_settings_map,
    get_user_by_email,
    get_user_by_id,
    get_user_by_login,
    get_user_settings,
    update_password,
    update_profile,
)
from models.planning_model import get_notifications, get_unread_notification_count
from utils.formatting import currency_symbol, format_date_human, format_money, month_name
from utils.security import generate_csrf_token, get_role_home_endpoint, validate_csrf_token
from utils.validators import clean_str, is_valid_email, is_valid_username, validate_password


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure required directories exist
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["DATABASE_PATH"]).parent.mkdir(parents=True, exist_ok=True)

    # Initialize SQLite database & seed defaults
    init_db_app(app)

    # Register blueprints
    from routes.admin import admin_bp
    from routes.allocations import allocations_bp
    from routes.auth import auth_bp
    from routes.budgets import budgets_bp
    from routes.dashboard import dashboard_bp
    from routes.expenses import expenses_bp
    from routes.goals import goals_bp
    from routes.income import income_bp
    from routes.insurance import insurance_bp
    from routes.investments import investments_bp
    from routes.reminders import reminders_bp
    from routes.reports import reports_bp
    from routes.settings import settings_bp
    from routes.statements import statements_bp
    from routes.transactions import transactions_bp
    from routes.viewer import viewer_bp

    for bp in (
        auth_bp,
        dashboard_bp,
        income_bp,
        expenses_bp,
        transactions_bp,
        statements_bp,
        budgets_bp,
        goals_bp,
        investments_bp,
        insurance_bp,
        allocations_bp,
        reminders_bp,
        reports_bp,
        settings_bp,
        admin_bp,
        viewer_bp,
    ):
        app.register_blueprint(bp)

    @app.cli.command("create-admin")
    def create_admin_command():
        """Create an Admin account or securely reset the seeded Admin account."""
        username = clean_str(click.prompt("Admin username"), 32)
        email = clean_str(click.prompt("Admin email"), 120).lower()
        full_name = clean_str(click.prompt("Admin full name"), 100)
        password = click.prompt(
            "Admin password",
            hide_input=True,
            confirmation_prompt=True,
        )

        if not is_valid_username(username):
            raise click.ClickException("Username must be 3–32 letters, numbers, _, ., or -.")
        if not is_valid_email(email):
            raise click.ClickException("Enter a valid email address.")
        if len(full_name) < 2:
            raise click.ClickException("Full name must be at least 2 characters.")
        password_error = validate_password(password)
        if password_error:
            raise click.ClickException(password_error)

        existing_user = get_user_by_login(username)
        if existing_user and existing_user["username"].lower() != username.lower():
            raise click.ClickException("That username conflicts with an existing email address.")
        email_user = get_user_by_email(email)
        if email_user and (
            not existing_user or email_user["id"] != existing_user["id"]
        ):
            raise click.ClickException("That email address is already in use.")

        if existing_user:
            if existing_user["role_name"] != "admin":
                raise click.ClickException(
                    "That username belongs to a non-Admin account; choose another username."
                )
            update_profile(existing_user["id"], full_name, email, existing_user["phone"])
            update_password(existing_user["id"], password)
            execute(
                "UPDATE users SET is_active = 1, updated_at = datetime('now') WHERE id = ?",
                (existing_user["id"],),
            )
            result = "updated"
        else:
            create_user(
                username=username,
                email=email,
                password=password,
                full_name=full_name,
                role_name="admin",
            )
            result = "created"

        click.echo(f"Admin account {result}. Password was not displayed.")

    # ------------------------------------------------------------------
    # Request Lifecycle: User loading, CSRF verification, Security headers
    # ------------------------------------------------------------------
    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = None
        g.user_settings = {
            "currency": "INR",
            "theme": "light",
            "budget_warning_percent": 80,
        }
        g.unread_notifications = 0
        g.recent_notifications = []
        g.app_settings = get_all_app_settings_map()

        if user_id is not None:
            user = get_user_by_id(int(user_id))
            if user and user["is_active"]:
                g.user = user
                g.user_settings = get_user_settings(user["id"])
                if user["role_name"] == "regular_user":
                    g.unread_notifications = get_unread_notification_count(user["id"])
                    g.recent_notifications = get_notifications(user["id"], limit=6)
            else:
                session.clear()

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not validate_csrf_token():
                if request.path.startswith("/api/"):
                    return {"error": "Invalid or missing CSRF token."}, 400
                flash("Your session form token expired. Please try again.", "warning")
                if request.endpoint == "auth.login" or not request.referrer:
                    abort(400)
                return redirect(request.referrer)

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
            "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com data:; "
            "img-src 'self' data:; "
            "connect-src 'self' https://cdn.jsdelivr.net;"
        )
        return response

    # ------------------------------------------------------------------
    # Template Globals & Filters
    # ------------------------------------------------------------------
    @app.context_processor
    def inject_globals():
        cur_code = g.user_settings.get("currency", "INR") if g.get("user_settings") else "INR"
        app_name = g.app_settings.get("app_name", app.config["APP_NAME"]) if g.get("app_settings") else app.config["APP_NAME"]
        notice = g.app_settings.get("maintenance_notice", "") if g.get("app_settings") else ""
        return {
            "csrf_token": generate_csrf_token,
            "current_user": g.get("user"),
            "user_settings": g.get("user_settings"),
            "currency_code": cur_code,
            "currency_sym": currency_symbol(cur_code),
            "app_name": app_name,
            "maintenance_notice": notice,
            "unread_notifications": g.get("unread_notifications", 0),
            "recent_notifications": g.get("recent_notifications", []),
            "role_home_url": url_for(get_role_home_endpoint(g.user["role_name"])) if g.get("user") else url_for("auth.login"),
        }

    @app.template_filter("money")
    def money_filter(value, override_currency=None):
        code = override_currency or (g.user_settings.get("currency", "INR") if g.get("user_settings") else "INR")
        return format_money(value, code)

    @app.template_filter("fdate")
    def fdate_filter(value):
        return format_date_human(value)

    @app.template_filter("mname")
    def mname_filter(value):
        return month_name(int(value))

    # ------------------------------------------------------------------
    # Error Handlers
    # ------------------------------------------------------------------
    @app.errorhandler(400)
    def handle_400(err):
        return render_template("errors/400.html", error=err), 400

    @app.errorhandler(403)
    def handle_403(err):
        return render_template("errors/403.html", error=err), 403

    @app.errorhandler(404)
    def handle_404(err):
        return render_template("errors/404.html", error=err), 404

    @app.errorhandler(413)
    def handle_413(err):
        flash("The uploaded file is too large. Please upload a smaller CSV file.", "danger")
        return render_template("errors/413.html", error=err), 413

    @app.errorhandler(500)
    def handle_500(err):
        return render_template("errors/500.html", error=err), 500

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host=host, port=port, debug=debug)
