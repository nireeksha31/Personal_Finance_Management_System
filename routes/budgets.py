"""Monthly and category-wise budget management blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from models.auth_model import get_user_settings
from models.finance_model import get_categories_for_user, get_category_for_user
from models.planning_model import add_budget, delete_budget, get_budgets_with_usage, update_budget
from utils.decorators import user_required
from utils.formatting import month_name
from utils.notifications_engine import sync_user_notifications
from utils.validators import clean_str, parse_int_range, parse_positive_float

budgets_bp = Blueprint("budgets", __name__, url_prefix="/budgets")


@budgets_bp.route("")
@user_required
def index():
    today = date.today()
    year = int(request.args.get("year", today.year)) if str(request.args.get("year", "")).isdigit() else today.year
    month = int(request.args.get("month", today.month)) if str(request.args.get("month", "")).isdigit() else today.month
    month = max(1, min(12, month))

    user_settings = get_user_settings(g.user["id"])
    default_warn = int(user_settings["budget_warning_percent"])
    sync_user_notifications(g.user["id"])

    items = get_budgets_with_usage(g.user["id"], year, month, default_warning=default_warn)
    total_budget = sum(i["amount"] for i in items)
    total_spent = sum(i["spent"] for i in items)
    total_remaining = total_budget - total_spent
    categories = get_categories_for_user(g.user["id"], "expense")
    return render_template(
        "budgets/index.html",
        items=items,
        categories=categories,
        selected_year=year,
        selected_month=month,
        selected_month_name=month_name(month),
        months=[(m, month_name(m)) for m in range(1, 13)],
        years=list(range(today.year + 1, today.year - 4, -1)),
        default_warn=default_warn,
        total_budget=round(total_budget, 2),
        total_spent=round(total_spent, 2),
        total_remaining=round(total_remaining, 2),
        exceeded_count=sum(1 for i in items if i["state"] == "exceeded"),
        warning_count=sum(1 for i in items if i["state"] == "warning"),
    )


@budgets_bp.route("/add", methods=["POST"])
@user_required
def add():
    name = clean_str(request.form.get("name"), 100)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Budget amount")
    month, err_m = parse_int_range(request.form.get("month"), 1, 12, "Month")
    year, err_y = parse_int_range(request.form.get("year"), 2000, 2100, "Year")
    warn_raw = clean_str(request.form.get("warning_percent"), 5)
    warning_percent = None
    if warn_raw:
        warning_percent, err_w = parse_int_range(warn_raw, 10, 100, "Warning percentage")
        if err_w:
            flash(err_w, "danger")
            return redirect(url_for("budgets.index"))

    cat_raw = clean_str(request.form.get("category_id"), 10)
    category_id = int(cat_raw) if cat_raw.isdigit() and int(cat_raw) > 0 else None
    if category_id is not None:
        cat = get_category_for_user(category_id, g.user["id"])
        if not cat or cat["type"] != "expense":
            flash("Invalid expense category.", "danger")
            return redirect(url_for("budgets.index"))

    notes = clean_str(request.form.get("notes"), 250)
    if not name or err_amt or err_m or err_y:
        flash(err_amt or err_m or err_y or "Budget name is required.", "danger")
        return redirect(url_for("budgets.index"))

    add_budget(g.user["id"], category_id, name, amount, month, year, warning_percent, notes)
    sync_user_notifications(g.user["id"])
    flash(f"Budget '{name}' created.", "success")
    return redirect(url_for("budgets.index", year=year, month=month))


@budgets_bp.route("/<int:budget_id>/edit", methods=["POST"])
@user_required
def edit(budget_id: int):
    name = clean_str(request.form.get("name"), 100)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Budget amount")
    month, err_m = parse_int_range(request.form.get("month"), 1, 12, "Month")
    year, err_y = parse_int_range(request.form.get("year"), 2000, 2100, "Year")
    warn_raw = clean_str(request.form.get("warning_percent"), 5)
    warning_percent = None
    if warn_raw:
        warning_percent, err_w = parse_int_range(warn_raw, 10, 100, "Warning percentage")
        if err_w:
            flash(err_w, "danger")
            return redirect(url_for("budgets.index"))

    cat_raw = clean_str(request.form.get("category_id"), 10)
    category_id = int(cat_raw) if cat_raw.isdigit() and int(cat_raw) > 0 else None
    notes = clean_str(request.form.get("notes"), 250)
    if not name or err_amt or err_m or err_y:
        flash(err_amt or err_m or err_y or "Invalid budget values.", "danger")
        return redirect(url_for("budgets.index"))

    if update_budget(g.user["id"], budget_id, category_id, name, amount, month, year, warning_percent, notes):
        sync_user_notifications(g.user["id"])
        flash("Budget updated.", "success")
    else:
        flash("Budget not found.", "warning")
    return redirect(url_for("budgets.index", year=year, month=month))


@budgets_bp.route("/<int:budget_id>/delete", methods=["POST"])
@user_required
def delete(budget_id: int):
    if delete_budget(g.user["id"], budget_id):
        flash("Budget deleted.", "success")
    else:
        flash("Budget not found.", "warning")
    return redirect(request.referrer or url_for("budgets.index"))
