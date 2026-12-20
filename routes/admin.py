"""Admin blueprint: user & role management, default categories, audit logs, app settings.

Security guarantee: Admin CANNOT view any user's private financial records (income, expenses,
budgets, savings goals, investments, insurance, or bank statements).
"""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from models.admin_model import (
    add_default_category,
    delete_default_category,
    get_all_app_settings,
    get_audit_logs_paginated,
    get_system_statistics,
    get_user_admin_detail,
    list_default_categories,
    list_users,
    set_user_active_status,
    set_user_role,
    update_app_setting,
    update_default_category,
)
from models.auth_model import create_user, get_all_roles, get_user_by_email, get_user_by_id, get_user_by_login
from utils.decorators import admin_required
from utils.security import log_audit
from utils.validators import clean_str, is_valid_email, is_valid_username, normalize_hex_color, validate_password

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    stats = get_system_statistics()
    return render_template("admin/dashboard.html", stats=stats)


@admin_bp.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    if request.method == "POST":
        # Admin can create new user accounts (including Viewer/Admin/Regular User)
        full_name = clean_str(request.form.get("full_name"), 100)
        username = clean_str(request.form.get("username"), 32)
        email = clean_str(request.form.get("email"), 120).lower()
        phone = clean_str(request.form.get("phone"), 30)
        password = request.form.get("password") or ""
        role_name = clean_str(request.form.get("role_name"), 30)
        valid_roles = {r["name"] for r in get_all_roles()}

        if len(full_name) < 2 or not is_valid_username(username) or not is_valid_email(email):
            flash("Please enter valid full name, username, and email.", "danger")
            return redirect(url_for("admin.users"))
        pw_err = validate_password(password)
        if pw_err:
            flash(pw_err, "danger")
            return redirect(url_for("admin.users"))
        if role_name not in valid_roles:
            flash("Invalid role selected.", "danger")
            return redirect(url_for("admin.users"))
        if get_user_by_login(username) or get_user_by_email(email):
            flash("Username or email already exists.", "danger")
            return redirect(url_for("admin.users"))

        new_id = create_user(username, email, password, full_name, phone, role_name)
        log_audit(
            "ADMIN_USER_CREATED",
            target_type="user",
            target_id=new_id,
            details=f"Created user '{username}' with role '{role_name}'.",
        )
        flash(f"User '{username}' created with role {role_name}.", "success")
        return redirect(url_for("admin.users"))

    search = clean_str(request.args.get("search"), 80)
    role_filter = clean_str(request.args.get("role"), 30)
    status_filter = clean_str(request.args.get("status"), 20)
    user_list = list_users(search=search, role_filter=role_filter, status_filter=status_filter)
    roles = get_all_roles()
    return render_template(
        "admin/users.html",
        users=user_list,
        roles=roles,
        search=search,
        role_filter=role_filter,
        status_filter=status_filter,
    )


@admin_bp.route("/users/<int:user_id>")
@admin_required
def user_detail(user_id: int):
    detail = get_user_admin_detail(user_id)
    if not detail:
        flash("User not found.", "warning")
        return redirect(url_for("admin.users"))
    roles = get_all_roles()
    return render_template("admin/user_detail.html", target=detail, roles=roles)


@admin_bp.route("/users/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
def toggle_user_status(user_id: int):
    if user_id == g.user["id"]:
        flash("You cannot deactivate your own admin account.", "warning")
        return redirect(url_for("admin.users"))
    target = get_user_by_id(user_id)
    if not target:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))
    new_status = not bool(target["is_active"])
    set_user_active_status(user_id, new_status)
    log_audit(
        "ADMIN_USER_ACTIVATED" if new_status else "ADMIN_USER_DEACTIVATED",
        target_type="user",
        target_id=user_id,
        details=f"Set '{target['username']}' active={new_status}.",
    )
    flash(f"Account '{target['username']}' has been {'activated' if new_status else 'deactivated'}.", "success")
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def update_user_role(user_id: int):
    target = get_user_by_id(user_id)
    if not target:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))
    try:
        role_id = int(request.form.get("role_id", "0"))
    except ValueError:
        flash("Invalid role selected.", "danger")
        return redirect(url_for("admin.users"))

    roles = {r["id"]: r for r in get_all_roles()}
    if role_id not in roles:
        flash("Role does not exist.", "danger")
        return redirect(url_for("admin.users"))
    if user_id == g.user["id"] and roles[role_id]["name"] != "admin":
        flash("You cannot remove the Admin role from your own active account.", "warning")
        return redirect(url_for("admin.users"))

    old_role = target["role_name"]
    new_role = roles[role_id]["name"]
    set_user_role(user_id, role_id)
    log_audit(
        "ADMIN_ROLE_CHANGED",
        target_type="user",
        target_id=user_id,
        details=f"Changed '{target['username']}' role from '{old_role}' to '{new_role}'.",
    )
    flash(f"Updated '{target['username']}' role to {roles[role_id]['display_name']}.", "success")
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/categories", methods=["GET", "POST"])
@admin_required
def categories():
    if request.method == "POST":
        action = request.form.get("action", "add")
        name = clean_str(request.form.get("name"), 60)
        cat_type = clean_str(request.form.get("type"), 15)
        bucket = clean_str(request.form.get("allocation_bucket"), 20) or "other"
        icon = clean_str(request.form.get("icon"), 40) or "bi-tag"
        color = normalize_hex_color(request.form.get("color"))

        if cat_type not in ("income", "expense"):
            flash("Invalid category type.", "danger")
            return redirect(url_for("admin.categories"))
        if bucket not in ("needs", "wants", "savings", "investments", "other"):
            bucket = "other"

        try:
            if action == "add":
                if not name:
                    flash("Category name is required.", "danger")
                else:
                    cid = add_default_category(name, cat_type, bucket, icon, color)
                    log_audit("ADMIN_CATEGORY_ADDED", "category", cid, f"Added default {cat_type} category '{name}'.")
                    flash(f"Default category '{name}' added.", "success")
            elif action == "edit":
                cat_id = int(request.form.get("category_id", "0"))
                if update_default_category(cat_id, name, cat_type, bucket, icon, color):
                    log_audit("ADMIN_CATEGORY_UPDATED", "category", cat_id, f"Updated default category to '{name}'.")
                    flash("Default category updated.", "success")
                else:
                    flash("Category not found.", "warning")
        except Exception as exc:
            flash(f"Could not save category: {exc}", "danger")
        return redirect(url_for("admin.categories"))

    cats = list_default_categories()
    return render_template("admin/categories.html", categories=cats)


@admin_bp.route("/categories/<int:cat_id>/delete", methods=["POST"])
@admin_required
def delete_category(cat_id: int):
    try:
        if delete_default_category(cat_id):
            log_audit("ADMIN_CATEGORY_DELETED", "category", cat_id, "Deleted default category.")
            flash("Default category deleted.", "success")
        else:
            flash("Default category not found.", "warning")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.categories"))


@admin_bp.route("/audit-logs")
@admin_required
def audit_logs():
    search = clean_str(request.args.get("search"), 80)
    action = clean_str(request.args.get("action"), 80)
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    result = get_audit_logs_paginated(search=search, action=action, page=page, per_page=25)
    return render_template("admin/audit_logs.html", result=result, search=search, action_filter=action)


@admin_bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    if request.method == "POST":
        updates = {
            "app_name": clean_str(request.form.get("app_name"), 50) or "FinLedger",
            "allow_registration": "1" if request.form.get("allow_registration") == "1" else "0",
            "default_currency": clean_str(request.form.get("default_currency"), 6).upper() or "INR",
            "default_budget_warning_percent": str(max(10, min(100, int(request.form.get("default_budget_warning_percent", 80) or 80)))),
            "max_upload_mb": str(max(1, min(20, int(request.form.get("max_upload_mb", 5) or 5)))),
            "session_timeout_hours": str(max(1, min(72, int(request.form.get("session_timeout_hours", 8) or 8)))),
            "maintenance_notice": clean_str(request.form.get("maintenance_notice"), 250),
        }
        for key, val in updates.items():
            update_app_setting(key, val, g.user["id"])
        log_audit("ADMIN_SETTINGS_UPDATED", "app_settings", "global", "Updated global application settings.")
        flash("Application settings saved.", "success")
        return redirect(url_for("admin.settings"))

    rows = get_all_app_settings()
    settings_map = {r["key"]: r["value"] for r in rows}
    return render_template("admin/settings.html", settings=settings_map, rows=rows)
