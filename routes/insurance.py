"""Insurance policy management blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from models.planning_model import (
    add_insurance_policy,
    add_reminder,
    delete_insurance_policy,
    get_insurance_policies,
    update_insurance_policy,
)
from utils.decorators import user_required
from utils.notifications_engine import sync_user_notifications
from utils.validators import clean_str, parse_iso_date, parse_non_negative_float, parse_positive_float

insurance_bp = Blueprint("insurance", __name__, url_prefix="/insurance")


def _extract_policy_form():
    provider = clean_str(request.form.get("provider"), 100)
    policy_name = clean_str(request.form.get("policy_name"), 120)
    policy_number = clean_str(request.form.get("policy_number"), 60)
    insurance_type = clean_str(request.form.get("insurance_type"), 40) or "Health"
    sum_assured, err_sa = parse_non_negative_float(request.form.get("sum_assured"), "Sum assured")
    premium, err_p = parse_positive_float(request.form.get("premium_amount"), "Premium amount")
    frequency = clean_str(request.form.get("payment_frequency"), 20) or "Yearly"
    if frequency not in current_app.config["PAYMENT_FREQUENCIES"]:
        frequency = "Yearly"
    start_date, err_sd = parse_iso_date(request.form.get("start_date"), "Start date")
    renewal_date, err_rd = parse_iso_date(request.form.get("renewal_date"), "Renewal date", required=False)
    expiry_date, err_ed = parse_iso_date(request.form.get("expiry_date"), "Expiry date")
    status = clean_str(request.form.get("status"), 20) or "active"
    if status not in ("active", "expired", "lapsed", "cancelled"):
        status = "active"
    notes = clean_str(request.form.get("notes"), 300)

    err = err_sa or err_p or err_sd or err_rd or err_ed
    if not provider or not policy_name or not policy_number:
        err = "Provider, policy name, and policy number are required."
    return {
        "provider": provider,
        "policy_name": policy_name,
        "policy_number": policy_number,
        "insurance_type": insurance_type,
        "sum_assured": sum_assured,
        "premium_amount": premium,
        "payment_frequency": frequency,
        "start_date": start_date,
        "renewal_date": renewal_date or expiry_date,
        "expiry_date": expiry_date,
        "status": status,
        "notes": notes,
    }, err


@insurance_bp.route("")
@user_required
def index():
    sync_user_notifications(g.user["id"])
    data = get_insurance_policies(g.user["id"])
    return render_template(
        "insurance/index.html",
        data=data,
        insurance_types=current_app.config["INSURANCE_TYPES"],
        frequencies=current_app.config["PAYMENT_FREQUENCIES"],
        today_iso=date.today().isoformat(),
    )


@insurance_bp.route("/add", methods=["POST"])
@user_required
def add():
    data, err = _extract_policy_form()
    if err:
        flash(err, "danger")
        return redirect(url_for("insurance.index"))
    add_insurance_policy(g.user["id"], data)
    if request.form.get("create_reminder") == "1":
        rec = data["payment_frequency"].lower()
        if rec not in ("monthly", "quarterly", "yearly"):
            rec = "once"
        add_reminder(
            g.user["id"],
            f"Insurance Premium: {data['policy_name']}",
            "insurance",
            data["premium_amount"],
            data["renewal_date"],
            rec,
            "high",
            f"{data['provider']} policy #{data['policy_number']}",
        )
    sync_user_notifications(g.user["id"])
    flash(f"Policy '{data['policy_name']}' added.", "success")
    return redirect(url_for("insurance.index"))


@insurance_bp.route("/<int:policy_id>/edit", methods=["POST"])
@user_required
def edit(policy_id: int):
    data, err = _extract_policy_form()
    if err:
        flash(err, "danger")
        return redirect(url_for("insurance.index"))
    if update_insurance_policy(g.user["id"], policy_id, data):
        sync_user_notifications(g.user["id"])
        flash("Insurance policy updated.", "success")
    else:
        flash("Policy not found.", "warning")
    return redirect(url_for("insurance.index"))


@insurance_bp.route("/<int:policy_id>/delete", methods=["POST"])
@user_required
def delete(policy_id: int):
    if delete_insurance_policy(g.user["id"], policy_id):
        flash("Insurance policy deleted.", "success")
    else:
        flash("Policy not found.", "warning")
    return redirect(url_for("insurance.index"))
