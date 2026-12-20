"""Income management blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from models.finance_model import (
    add_income,
    create_user_category,
    delete_income,
    get_categories_for_user,
    get_category_for_user,
    get_income_list,
    get_income_summary,
    update_income,
)
from utils.decorators import user_required
from utils.formatting import month_name
from utils.validators import clean_str, normalize_hex_color, parse_iso_date, parse_positive_float

income_bp = Blueprint("income", __name__, url_prefix="/income")


@income_bp.route("", methods=["GET"])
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
    search = clean_str(request.args.get("search"), 80)

    items = get_income_list(g.user["id"], year=year, month=month, category_id=cat_id, search=search)
    summary = get_income_summary(g.user["id"], year=year, month=month or today.month)
    categories = get_categories_for_user(g.user["id"], "income")
    return render_template(
        "income/index.html",
        items=items,
        summary=summary,
        categories=categories,
        payment_methods=current_app.config["PAYMENT_METHODS"],
        selected_year=year,
        selected_month=month,
        month_raw=month_raw,
        selected_cat_id=cat_id,
        search=search,
        months=[(m, month_name(m)) for m in range(1, 13)],
        years=list(range(today.year + 1, today.year - 6, -1)),
        today_iso=today.isoformat(),
    )


@income_bp.route("/add", methods=["POST"])
@user_required
def add():
    source = clean_str(request.form.get("source"), 120)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Amount")
    inc_date, err_date = parse_iso_date(request.form.get("income_date"), "Date")
    payment_method = clean_str(request.form.get("payment_method"), 40) or "Bank Transfer"
    description = clean_str(request.form.get("description"), 300)
    try:
        category_id = int(request.form.get("category_id", "0"))
    except ValueError:
        category_id = 0

    cat = get_category_for_user(category_id, g.user["id"])
    if not source:
        flash("Income source is required.", "danger")
    elif err_amt:
        flash(err_amt, "danger")
    elif err_date:
        flash(err_date, "danger")
    elif not cat or cat["type"] != "income":
        flash("Please choose a valid income category.", "danger")
    else:
        add_income(g.user["id"], category_id, source, amount, inc_date, payment_method, description)
        flash(f"Income '{source}' added successfully.", "success")
    return redirect(request.referrer or url_for("income.index"))


@income_bp.route("/<int:income_id>/edit", methods=["POST"])
@user_required
def edit(income_id: int):
    source = clean_str(request.form.get("source"), 120)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Amount")
    inc_date, err_date = parse_iso_date(request.form.get("income_date"), "Date")
    payment_method = clean_str(request.form.get("payment_method"), 40) or "Bank Transfer"
    description = clean_str(request.form.get("description"), 300)
    try:
        category_id = int(request.form.get("category_id", "0"))
    except ValueError:
        category_id = 0

    cat = get_category_for_user(category_id, g.user["id"])
    if not source or err_amt or err_date or not cat or cat["type"] != "income":
        flash(err_amt or err_date or "Please provide valid income details.", "danger")
        return redirect(url_for("income.index"))

    if update_income(g.user["id"], income_id, category_id, source, amount, inc_date, payment_method, description):
        flash("Income record updated.", "success")
    else:
        flash("Income record not found.", "warning")
    return redirect(request.referrer or url_for("income.index"))


@income_bp.route("/<int:income_id>/delete", methods=["POST"])
@user_required
def delete(income_id: int):
    if delete_income(g.user["id"], income_id):
        flash("Income record deleted.", "success")
    else:
        flash("Income record not found.", "warning")
    return redirect(request.referrer or url_for("income.index"))


@income_bp.route("/categories/add", methods=["POST"])
@user_required
def add_category():
    name = clean_str(request.form.get("name"), 50)
    color = normalize_hex_color(request.form.get("color"), "#10b981")
    if not name:
        flash("Category name is required.", "danger")
        return redirect(url_for("income.index"))
    try:
        create_user_category(g.user["id"], name, "income", "other", "bi-cash-coin", color)
        flash(f"Income category '{name}' added.", "success")
    except Exception:
        flash("That category name already exists.", "warning")
    return redirect(url_for("income.index"))
