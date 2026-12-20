"""Bank statement CSV upload, preview, auto-categorization, dedup, import history blueprint."""

import json
import uuid
from pathlib import Path

from flask import Blueprint, Response, current_app, flash, g, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

from models.auth_model import get_app_setting
from models.finance_model import (
    add_categorization_rule,
    add_expense,
    add_income,
    delete_categorization_rule,
    existing_transaction_fingerprints,
    get_categories_for_user,
    get_categorization_rules,
    get_category_for_user,
    get_fallback_category_id,
    get_import_history,
    record_import_header,
    update_import_stats,
)
from utils.csv_helper import auto_categorize, build_csv_response_bytes, make_tx_fingerprint, parse_statement_csv
from utils.decorators import user_required
from utils.notifications_engine import sync_user_notifications
from utils.security import log_audit
from utils.validators import allowed_file, clean_str, parse_iso_date, parse_positive_float

statements_bp = Blueprint("statements", __name__, url_prefix="/statements")


def _preview_dir() -> Path:
    path = Path(current_app.config["UPLOAD_FOLDER"]) / "previews"
    path.mkdir(parents=True, exist_ok=True)
    return path


@statements_bp.route("", methods=["GET"])
@user_required
def upload():
    history = get_import_history(g.user["id"])[:5]
    rules = get_categorization_rules(g.user["id"])
    max_mb = int(get_app_setting("max_upload_mb", "5") or 5)
    return render_template("statements/upload.html", history=history, rule_count=len(rules), max_mb=max_mb)


@statements_bp.route("/sample-csv")
@user_required
def sample_csv():
    headers = ["Date", "Description", "Debit", "Credit", "Payment Method"]
    rows = [
        ["2026-12-01", "ACME Payroll Salary Credit", "", "85000.00", "Bank Transfer"],
        ["2026-12-02", "Apartment Rent Transfer", "22000.00", "", "Bank Transfer"],
        ["2026-12-03", "BigBasket Grocery Order", "3240.50", "", "UPI"],
        ["2026-12-04", "Swiggy Food Delivery", "680.00", "", "UPI"],
        ["2026-12-05", "Nifty 50 Mutual Fund SIP", "10000.00", "", "Auto Debit"],
        ["2026-12-06", "Uber Airport Ride", "890.00", "", "Credit Card"],
        ["2026-12-07", "Netflix Monthly Subscription", "649.00", "", "Credit Card"],
        ["2026-12-08", "Cashback Refund Amazon", "", "450.00", "Credit Card"],
    ]
    data = build_csv_response_bytes(headers, rows)
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=sample_bank_statement.csv"},
    )


@statements_bp.route("/upload", methods=["POST"])
@user_required
def parse_upload():
    file = request.files.get("statement_file")
    if not file or not file.filename:
        flash("Please choose a CSV bank statement file to upload.", "danger")
        return redirect(url_for("statements.upload"))

    original_name = secure_filename(file.filename) or "statement.csv"
    if not allowed_file(original_name, current_app.config["ALLOWED_EXTENSIONS"]):
        flash("Only .csv files are accepted for bank statement imports.", "danger")
        return redirect(url_for("statements.upload"))

    raw_bytes = file.read()
    max_mb = int(get_app_setting("max_upload_mb", "5") or 5)
    if len(raw_bytes) > max_mb * 1024 * 1024:
        flash(f"File exceeds the {max_mb} MB upload limit.", "danger")
        return redirect(url_for("statements.upload"))
    if not raw_bytes.strip():
        flash("The uploaded CSV file is empty.", "danger")
        return redirect(url_for("statements.upload"))

    try:
        parsed = parse_statement_csv(raw_bytes)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("statements.upload"))

    if not parsed["rows"]:
        flash("No valid transaction rows could be parsed from this CSV file.", "warning")
        return redirect(url_for("statements.upload"))

    # Save raw file safely with UUID name
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{g.user['id']}_{uuid.uuid4().hex}.csv"
    (upload_dir / stored_filename).write_bytes(raw_bytes)

    # Auto-categorize and mark duplicates
    rules = get_categorization_rules(g.user["id"])
    fallback_inc = get_fallback_category_id(g.user["id"], "income")
    fallback_exp = get_fallback_category_id(g.user["id"], "expense")
    existing_fps = existing_transaction_fingerprints(g.user["id"])
    seen_in_batch: set[str] = set()

    preview_rows = []
    duplicate_count = 0
    for idx, row in enumerate(parsed["rows"]):
        fp = make_tx_fingerprint(g.user["id"], row["date"], row["amount"], row["description"], row["type"])
        is_dup = fp in existing_fps or fp in seen_in_batch
        if is_dup:
            duplicate_count += 1
        seen_in_batch.add(fp)
        cat_id = auto_categorize(row["description"], row["type"], rules, fallback_inc, fallback_exp)
        preview_rows.append(
            {
                "index": idx,
                "date": row["date"],
                "description": row["description"],
                "amount": row["amount"],
                "type": row["type"],
                "payment_method": row["payment_method"],
                "category_id": cat_id,
                "fingerprint": fp,
                "is_duplicate": is_dup,
            }
        )

    preview_token = uuid.uuid4().hex
    payload = {
        "user_id": g.user["id"],
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "detected": parsed["detected"],
        "skipped_unparseable": parsed["skipped_unparseable"],
        "duplicate_count": duplicate_count,
        "rows": preview_rows,
    }
    (_preview_dir() / f"{preview_token}.json").write_text(json.dumps(payload), encoding="utf-8")

    income_cats = get_categories_for_user(g.user["id"], "income")
    expense_cats = get_categories_for_user(g.user["id"], "expense")
    return render_template(
        "statements/preview.html",
        preview_token=preview_token,
        payload=payload,
        income_cats=income_cats,
        expense_cats=expense_cats,
    )


@statements_bp.route("/confirm", methods=["POST"])
@user_required
def confirm_import():
    token = clean_str(request.form.get("preview_token"), 64)
    if not token.isalnum():
        flash("Invalid import session.", "danger")
        return redirect(url_for("statements.upload"))

    preview_file = _preview_dir() / f"{token}.json"
    if not preview_file.exists():
        flash("Import preview expired or already processed. Please upload the CSV again.", "warning")
        return redirect(url_for("statements.upload"))

    payload = json.loads(preview_file.read_text(encoding="utf-8"))
    if payload.get("user_id") != g.user["id"]:
        flash("Unauthorized import token.", "danger")
        return redirect(url_for("statements.upload"))

    rows = payload["rows"]
    import_id = record_import_header(
        g.user["id"],
        payload["original_filename"],
        payload["stored_filename"],
        len(rows),
        status="completed",
    )

    existing_fps = existing_transaction_fingerprints(g.user["id"])
    imported = 0
    duplicates = 0
    skipped = payload.get("skipped_unparseable", 0)

    fallback_inc = get_fallback_category_id(g.user["id"], "income")
    fallback_exp = get_fallback_category_id(g.user["id"], "expense")

    for row in rows:
        idx = row["index"]
        if request.form.get(f"include_{idx}") != "1":
            skipped += 1
            continue

        tx_type = clean_str(request.form.get(f"type_{idx}"), 15)
        if tx_type not in ("income", "expense"):
            tx_type = row["type"]
        tx_date, err_d = parse_iso_date(request.form.get(f"date_{idx}") or row["date"])
        amount, err_a = parse_positive_float(request.form.get(f"amount_{idx}") or str(row["amount"]))
        desc = clean_str(request.form.get(f"description_{idx}") or row["description"], 180)
        method = clean_str(request.form.get(f"method_{idx}") or row["payment_method"], 40) or "Bank Transfer"

        if err_d or err_a or not desc:
            skipped += 1
            continue

        fp = make_tx_fingerprint(g.user["id"], tx_date, amount, desc, tx_type)
        if fp in existing_fps:
            duplicates += 1
            continue

        try:
            cat_id = int(request.form.get(f"category_id_{idx}", row["category_id"] or 0))
        except ValueError:
            cat_id = 0
        cat = get_category_for_user(cat_id, g.user["id"])
        if not cat or cat["type"] != tx_type:
            cat_id = fallback_inc if tx_type == "income" else fallback_exp

        if tx_type == "income":
            add_income(g.user["id"], cat_id, desc, amount, tx_date, method, "Imported from bank CSV", import_id=import_id, fingerprint=fp)
        else:
            add_expense(g.user["id"], cat_id, desc, amount, tx_date, method, "Imported from bank CSV", import_id=import_id, fingerprint=fp)
        existing_fps.add(fp)
        imported += 1

    update_import_stats(g.user["id"], import_id, imported, duplicates, skipped, "completed")
    preview_file.unlink(missing_ok=True)
    sync_user_notifications(g.user["id"])

    log_audit(
        "STATEMENT_IMPORTED",
        target_type="bank_statement_import",
        target_id=import_id,
        details=f"Imported {imported}, duplicates skipped {duplicates}, skipped {skipped}.",
    )
    flash(
        f"Import complete: {imported} transaction(s) added, {duplicates} duplicate(s) prevented, {skipped} skipped.",
        "success",
    )
    return redirect(url_for("statements.history"))


@statements_bp.route("/history")
@user_required
def history():
    items = get_import_history(g.user["id"])
    return render_template("statements/history.html", items=items)


@statements_bp.route("/rules", methods=["GET", "POST"])
@user_required
def rules():
    if request.method == "POST":
        keyword = clean_str(request.form.get("keyword"), 60).lower()
        tx_type = clean_str(request.form.get("transaction_type"), 15)
        try:
            category_id = int(request.form.get("category_id", "0"))
            priority = max(1, min(100, int(request.form.get("priority", 10) or 10)))
        except ValueError:
            category_id, priority = 0, 10
        cat = get_category_for_user(category_id, g.user["id"])
        if not keyword or tx_type not in ("income", "expense") or not cat or cat["type"] != tx_type:
            flash("Please provide a valid keyword, type, and matching category.", "danger")
        else:
            add_categorization_rule(g.user["id"], keyword, tx_type, category_id, priority)
            flash(f"Auto-categorization rule for '{keyword}' saved.", "success")
        return redirect(url_for("statements.rules"))

    all_rules = get_categorization_rules(g.user["id"])
    income_cats = get_categories_for_user(g.user["id"], "income")
    expense_cats = get_categories_for_user(g.user["id"], "expense")
    return render_template(
        "statements/rules.html",
        rules=all_rules,
        income_cats=income_cats,
        expense_cats=expense_cats,
    )


@statements_bp.route("/rules/<int:rule_id>/delete", methods=["POST"])
@user_required
def delete_rule(rule_id: int):
    if delete_categorization_rule(g.user["id"], rule_id):
        flash("Rule deleted.", "success")
    else:
        flash("Rule not found.", "warning")
    return redirect(url_for("statements.rules"))
