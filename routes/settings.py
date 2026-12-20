"""User settings & viewer access sharing blueprint (Regular User only)."""

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from models.auth_model import (
    get_user_by_email,
    get_user_settings,
    update_password,
    update_profile,
    update_user_settings,
    verify_password,
)
from models.viewer_model import get_grants_by_owner, list_viewer_accounts, revoke_viewer_grant, upsert_viewer_grant
from utils.decorators import user_required
from utils.formatting import month_name
from utils.security import log_audit
from utils.validators import clean_str, is_valid_email, parse_int_range, parse_non_negative_float, validate_password

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.route("", methods=["GET", "POST"])
@user_required
def index():
    if request.method == "POST":
        section = request.form.get("section", "preferences")
        if section == "profile":
            full_name = clean_str(request.form.get("full_name"), 100)
            email = clean_str(request.form.get("email"), 120).lower()
            phone = clean_str(request.form.get("phone"), 30)
            if len(full_name) < 2 or not is_valid_email(email):
                flash("Please provide a valid name and email address.", "danger")
                return redirect(url_for("settings.index"))
            existing = get_user_by_email(email)
            if existing and existing["id"] != g.user["id"]:
                flash("That email address is already in use.", "danger")
                return redirect(url_for("settings.index"))
            update_profile(g.user["id"], full_name, email, phone)
            log_audit("PROFILE_UPDATED", "user", g.user["id"], "Updated profile from settings.")
            flash("Profile details updated.", "success")
            return redirect(url_for("settings.index"))

        if section == "password":
            cur_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            conf_pw = request.form.get("confirm_password") or ""
            if not verify_password(g.user, cur_pw):
                flash("Current password is incorrect.", "danger")
                return redirect(url_for("settings.index"))
            pw_err = validate_password(new_pw)
            if pw_err:
                flash(pw_err, "danger")
                return redirect(url_for("settings.index"))
            if new_pw != conf_pw:
                flash("New passwords do not match.", "danger")
                return redirect(url_for("settings.index"))
            update_password(g.user["id"], new_pw)
            log_audit("PASSWORD_CHANGED", "user", g.user["id"], "Changed password from settings.")
            flash("Password changed successfully.", "success")
            return redirect(url_for("settings.index"))

        # Preferences update
        currency = clean_str(request.form.get("currency"), 6).upper()
        if currency not in current_app.config["CURRENCIES"]:
            currency = "INR"
        theme = clean_str(request.form.get("theme"), 10).lower()
        if theme not in ("light", "dark", "system"):
            theme = "light"
        warn_pct, err_w = parse_int_range(request.form.get("budget_warning_percent", 80), 10, 100, "Budget warning %")
        fy_month, err_fy = parse_int_range(request.form.get("financial_year_start_month", 4), 1, 12, "FY start month")
        income_target, err_it = parse_non_negative_float(request.form.get("monthly_income_target", 0), "Monthly income target")
        if err_w or err_fy or err_it:
            flash(err_w or err_fy or err_it, "danger")
            return redirect(url_for("settings.index"))

        update_user_settings(
            g.user["id"],
            {
                "currency": currency,
                "theme": theme,
                "budget_warning_percent": warn_pct,
                "notify_budget": 1 if request.form.get("notify_budget") == "1" else 0,
                "notify_reminders": 1 if request.form.get("notify_reminders") == "1" else 0,
                "notify_insurance": 1 if request.form.get("notify_insurance") == "1" else 0,
                "notify_goals": 1 if request.form.get("notify_goals") == "1" else 0,
                "financial_year_start_month": fy_month,
                "monthly_income_target": income_target,
                "allocation_method": clean_str(request.form.get("allocation_method"), 30) or "50/30/20",
            },
        )
        flash("Preferences saved successfully.", "success")
        return redirect(url_for("settings.index"))

    settings = get_user_settings(g.user["id"])
    viewers = list_viewer_accounts()
    grants = get_grants_by_owner(g.user["id"])
    return render_template(
        "settings/index.html",
        settings=settings,
        currencies=current_app.config["CURRENCIES"],
        months=[(m, month_name(m)) for m in range(1, 13)],
        viewers=viewers,
        grants=grants,
    )


@settings_bp.route("/sharing/grant", methods=["POST"])
@user_required
def grant_viewer():
    try:
        viewer_id = int(request.form.get("viewer_id", "0"))
    except ValueError:
        viewer_id = 0
    valid_viewer_ids = {v["id"] for v in list_viewer_accounts()}
    if viewer_id not in valid_viewer_ids:
        flash("Please select a valid active Viewer account.", "danger")
        return redirect(url_for("settings.index"))

    perms = {
        "can_view_dashboard": 1 if request.form.get("can_view_dashboard") == "1" else 0,
        "can_view_transactions": 1 if request.form.get("can_view_transactions") == "1" else 0,
        "can_view_budgets": 1 if request.form.get("can_view_budgets") == "1" else 0,
        "can_view_goals": 1 if request.form.get("can_view_goals") == "1" else 0,
        "can_view_investments": 1 if request.form.get("can_view_investments") == "1" else 0,
        "can_view_insurance": 1 if request.form.get("can_view_insurance") == "1" else 0,
        "can_view_reports": 1 if request.form.get("can_view_reports") == "1" else 0,
    }
    if not any(perms.values()):
        flash("Please enable at least one section to share.", "warning")
        return redirect(url_for("settings.index"))
    notes = clean_str(request.form.get("notes"), 180)
    upsert_viewer_grant(g.user["id"], viewer_id, perms, notes)
    log_audit("VIEWER_PERMISSION_GRANTED", "viewer_permission", f"{g.user['id']}:{viewer_id}", f"Updated viewer share permissions.")
    flash("Viewer read-only access saved.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.route("/sharing/<int:grant_id>/revoke", methods=["POST"])
@user_required
def revoke_viewer(grant_id: int):
    if revoke_viewer_grant(g.user["id"], grant_id):
        log_audit("VIEWER_PERMISSION_REVOKED", "viewer_permission", grant_id, "Revoked viewer access.")
        flash("Viewer access revoked.", "success")
    else:
        flash("Access grant not found.", "warning")
    return redirect(url_for("settings.index"))
