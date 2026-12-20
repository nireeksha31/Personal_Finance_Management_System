"""Expense management and custom category blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from models.finance_model import (
    add_expense,
    create_user_category,
    delete_expense,
    delete_user_category,
    get_categories_for_user,
    get_category_for_user,
    get_expense_list,
    get_expense_summary,
    update_expense,
)
from utils.decorators import user_required
from utils.formatting import month_name
from utils.notifications_engine import sync_user_notifications
from utils.validators import clean_str, normalize_hex_color, parse_iso_date, parse_positive_float

expenses_bp = Blueprint("expenses", __name__, url_prefix="/expenses")


@expenses_bp.route("", methods=["GET"])
@user_required
def index():
    today = date.today()
    year = int(request.args.get("year", today.year)) if str(request.args.get("year", "")).isdigit() else today.year
    month_raw = request.args.get("month", str(today.month))
    month = int(month_raw) if month_raw.isdigit() and 1 <= int(month_raw) <= 12 else None
    if month_raw == "all":
        month = None
    cat_raw = request.args.get("category_id", "")
    cat_id = int(cat_raw) if cat_raw.isdigit() else None
    payment_method = clean_str(request.args.get("payment_method"), 40)
    search = clean_str(request.args.get("search"), 80)

    items = get_expense_list(
        g.user["id"],
        year=year,
        month=month,
        category_id=cat_id,
        payment_method=payment_method,
        search=search,
    )
    summary = get_expense_summary(g.user["id"], year=year, month=month or today.month)
    categories = get_categories_for_user(g.user["id"], "expense")
    return render_template(
        "expenses/index.html",
        items=items,
        summary=summary,
        categories=categories,
        payment_methods=current_app.config["PAYMENT_METHODS"],
        selected_year=year,
        selected_month=month,
        month_raw=month_raw,
        selected_cat_id=cat_id,
        selected_method=payment_method,
        search=search,
        months=[(m, month_name(m)) for m in range(1, 13)],
        years=list(range(today.year + 1, today.year - 6, -1)),
        today_iso=today.isoformat(),
    )


@expenses_bp.route("/add", methods=["POST"])
@user_required
def add():
    title = clean_str(request.form.get("title"), 120)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Amount")
    exp_date, err_date = parse_iso_date(request.form.get("expense_date"), "Date")
    payment_method = clean_str(request.form.get("payment_method"), 40) or "UPI"
    description = clean_str(request.form.get("description"), 300)
    try:
        category_id = int(request.form.get("category_id", "0"))
    except ValueError:
        category_id = 0

    cat = get_category_for_user(category_id, g.user["id"])
    if not title:
        flash("Expense title / merchant is required.", "danger")
    elif err_amt:
        flash(err_amt, "danger")
    elif err_date:
        flash(err_date, "danger")
    elif not cat or cat["type"] != "expense":
        flash("Please choose a valid expense category.", "danger")
    else:
        add_expense(g.user["id"], category_id, title, amount, exp_date, payment_method, description)
        sync_user_notifications(g.user["id"])
        flash(f"Expense '{title}' recorded.", "success")
    return redirect(request.referrer or url_for("expenses.index"))


@expenses_bp.route("/<int:expense_id>/edit", methods=["POST"])
@user_required
def edit(expense_id: int):
    title = clean_str(request.form.get("title"), 120)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Amount")
    exp_date, err_date = parse_iso_date(request.form.get("expense_date"), "Date")
    payment_method = clean_str(request.form.get("payment_method"), 40) or "UPI"
    description = clean_str(request.form.get("description"), 300)
    try:
        category_id = int(request.form.get("category_id", "0"))
    except ValueError:
        category_id = 0

    cat = get_category_for_user(category_id, g.user["id"])
    if not title or err_amt or err_date or not cat or cat["type"] != "expense":
        flash(err_amt or err_date or "Please provide valid expense details.", "danger")
        return redirect(url_for("expenses.index"))

    if update_expense(g.user["id"], expense_id, category_id, title, amount, exp_date, payment_method, description):
        sync_user_notifications(g.user["id"])
        flash("Expense record updated.", "success")
    else:
        flash("Expense record not found.", "warning")
    return redirect(request.referrer or url_for("expenses.index"))


@expenses_bp.route("/<int:expense_id>/delete", methods=["POST"])
@user_required
def delete(expense_id: int):
    if delete_expense(g.user["id"], expense_id):
        flash("Expense record deleted.", "success")
    else:
        flash("Expense record not found.", "warning")
    return redirect(request.referrer or url_for("expenses.index"))


@expenses_bp.route("/categories/add", methods=["POST"])
@user_required
def add_category():
    name = clean_str(request.form.get("name"), 50)
    bucket = clean_str(request.form.get("allocation_bucket"), 20) or "wants"
    color = normalize_hex_color(request.form.get("color"), "#6366f1")
    icon = clean_str(request.form.get("icon"), 40) or "bi-tag"
    if bucket not in ("needs", "wants", "savings", "investments", "other"):
        bucket = "other"
    if not name:
        flash("Category name is required.", "danger")
        return redirect(url_for("expenses.index"))
    try:
        create_user_category(g.user["id"], name, "expense", bucket, icon, color)
        flash(f"Expense category '{name}' added.", "success")
    except Exception:
        flash("That category name already exists.", "warning")
    return redirect(url_for("expenses.index"))


@expenses_bp.route("/categories/<int:cat_id>/delete", methods=["POST"])
@user_required
def delete_category(cat_id: int):
    try:
        if delete_user_category(g.user["id"], cat_id):
            flash("Custom category removed.", "success")
        else:
            flash("Custom category not found or is a protected system default.", "warning")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("expenses.index"))
