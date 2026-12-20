"""Unified transaction history blueprint (Regular User only)."""

from flask import Blueprint, Response, current_app, flash, g, redirect, render_template, request, url_for

from models.finance_model import (
    delete_transaction,
    get_categories_for_user,
    get_category_for_user,
    get_transaction_by_id,
    get_transactions_paginated,
    update_transaction,
)
from utils.csv_helper import build_csv_response_bytes
from utils.decorators import user_required
from utils.validators import clean_str, parse_iso_date, parse_positive_float

transactions_bp = Blueprint("transactions", __name__, url_prefix="/transactions")


@transactions_bp.route("")
@user_required
def index():
    search = clean_str(request.args.get("search"), 80)
    tx_type = clean_str(request.args.get("type"), 15)
    cat_raw = request.args.get("category_id", "")
    cat_id = int(cat_raw) if cat_raw.isdigit() else None
    payment_method = clean_str(request.args.get("payment_method"), 40)
    date_from = clean_str(request.args.get("date_from"), 20)
    date_to = clean_str(request.args.get("date_to"), 20)
    sort_by = clean_str(request.args.get("sort"), 20) or "date_desc"
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    result = get_transactions_paginated(
        g.user["id"],
        search=search,
        tx_type=tx_type,
        category_id=cat_id,
        payment_method=payment_method,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        page=page,
        per_page=current_app.config.get("DEFAULT_PAGE_SIZE", 15),
    )
    categories = get_categories_for_user(g.user["id"])
    return render_template(
        "transactions/index.html",
        result=result,
        categories=categories,
        payment_methods=current_app.config["PAYMENT_METHODS"],
        filters={
            "search": search,
            "type": tx_type,
            "category_id": cat_id,
            "payment_method": payment_method,
            "date_from": date_from,
            "date_to": date_to,
            "sort": sort_by,
        },
    )


@transactions_bp.route("/<int:tx_id>/edit", methods=["POST"])
@user_required
def edit(tx_id: int):
    existing = get_transaction_by_id(g.user["id"], tx_id)
    if not existing:
        flash("Transaction not found.", "warning")
        return redirect(url_for("transactions.index"))

    title = clean_str(request.form.get("title"), 120)
    amount, err_amt = parse_positive_float(request.form.get("amount"), "Amount")
    tx_date, err_date = parse_iso_date(request.form.get("transaction_date"), "Date")
    payment_method = clean_str(request.form.get("payment_method"), 40) or existing["payment_method"]
    description = clean_str(request.form.get("description"), 300)
    try:
        category_id = int(request.form.get("category_id", "0"))
    except ValueError:
        category_id = 0

    cat = get_category_for_user(category_id, g.user["id"])
    if not title or err_amt or err_date or not cat or cat["type"] != existing["type"]:
        flash(err_amt or err_date or "Invalid transaction details or category type mismatch.", "danger")
        return redirect(request.referrer or url_for("transactions.index"))

    update_transaction(g.user["id"], tx_id, category_id, title, amount, tx_date, payment_method, description)
    flash("Transaction updated.", "success")
    return redirect(request.referrer or url_for("transactions.index"))


@transactions_bp.route("/<int:tx_id>/delete", methods=["POST"])
@user_required
def delete(tx_id: int):
    if delete_transaction(g.user["id"], tx_id):
        flash("Transaction deleted.", "success")
    else:
        flash("Transaction not found.", "warning")
    return redirect(request.referrer or url_for("transactions.index"))


@transactions_bp.route("/export")
@user_required
def export_csv():
    result = get_transactions_paginated(
        g.user["id"],
        search=clean_str(request.args.get("search"), 80),
        tx_type=clean_str(request.args.get("type"), 15),
        category_id=int(request.args.get("category_id")) if str(request.args.get("category_id", "")).isdigit() else None,
        payment_method=clean_str(request.args.get("payment_method"), 40),
        date_from=clean_str(request.args.get("date_from"), 20),
        date_to=clean_str(request.args.get("date_to"), 20),
        sort_by=clean_str(request.args.get("sort"), 20) or "date_desc",
        page=1,
        per_page=10000,
    )
    headers = ["Date", "Type", "Title", "Category", "Amount", "Payment Method", "Description"]
    rows = [
        [t["transaction_date"], t["type"].title(), t["title"], t["category_name"], f"{t['amount']:.2f}", t["payment_method"], t["description"]]
        for t in result["items"]
    ]
    data = build_csv_response_bytes(headers, rows)
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=transactions_export.csv"},
    )
