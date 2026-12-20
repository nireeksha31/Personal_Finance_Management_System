"""Manual investment and mutual fund tracking blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from models.planning_model import add_investment, delete_investment, get_investments, update_investment
from utils.decorators import user_required
from utils.validators import clean_str, parse_iso_date, parse_non_negative_float, parse_positive_float

investments_bp = Blueprint("investments", __name__, url_prefix="/investments")


def _extract_investment_form():
    name = clean_str(request.form.get("name"), 120)
    category = clean_str(request.form.get("category"), 40) or "Mutual Fund"
    invested, err_i = parse_positive_float(request.form.get("invested_amount"), "Invested amount")
    current_val, err_c = parse_non_negative_float(request.form.get("current_value"), "Current estimated value")
    inv_date, err_d = parse_iso_date(request.form.get("investment_date"), "Investment date")
    notes = clean_str(request.form.get("notes"), 300)

    fund_name = clean_str(request.form.get("fund_name"), 140)
    amc_name = clean_str(request.form.get("amc_name"), 100)
    scheme_type = clean_str(request.form.get("scheme_type"), 40) or "Equity"
    folio_number = clean_str(request.form.get("folio_number"), 50)
    units, err_u = parse_non_negative_float(request.form.get("units"), "Units")
    avg_nav, err_an = parse_non_negative_float(request.form.get("avg_nav"), "Average NAV")
    cur_nav, err_cn = parse_non_negative_float(request.form.get("current_nav"), "Current NAV")
    sip_amt, err_sip = parse_non_negative_float(request.form.get("sip_amount"), "SIP amount")

    err = err_i or err_c or err_d or err_u or err_an or err_cn or err_sip
    if not name:
        err = "Investment name is required."
    return {
        "name": name,
        "category": category,
        "invested_amount": invested,
        "current_value": current_val,
        "investment_date": inv_date,
        "notes": notes,
        "fund_name": fund_name,
        "amc_name": amc_name,
        "scheme_type": scheme_type,
        "folio_number": folio_number,
        "units": units,
        "avg_nav": avg_nav,
        "current_nav": cur_nav,
        "sip_amount": sip_amt,
    }, err


@investments_bp.route("")
@user_required
def index():
    portfolio = get_investments(g.user["id"])
    return render_template(
        "investments/index.html",
        portfolio=portfolio,
        categories=current_app.config["INVESTMENT_CATEGORIES"],
        today_iso=date.today().isoformat(),
    )


@investments_bp.route("/add", methods=["POST"])
@user_required
def add():
    data, err = _extract_investment_form()
    if err:
        flash(err, "danger")
        return redirect(url_for("investments.index"))
    add_investment(g.user["id"], data)
    flash(f"Investment '{data['name']}' added.", "success")
    return redirect(url_for("investments.index"))


@investments_bp.route("/<int:inv_id>/edit", methods=["POST"])
@user_required
def edit(inv_id: int):
    data, err = _extract_investment_form()
    if err:
        flash(err, "danger")
        return redirect(url_for("investments.index"))
    if update_investment(g.user["id"], inv_id, data):
        flash("Investment updated.", "success")
    else:
        flash("Investment record not found.", "warning")
    return redirect(url_for("investments.index"))


@investments_bp.route("/<int:inv_id>/delete", methods=["POST"])
@user_required
def delete(inv_id: int):
    if delete_investment(g.user["id"], inv_id):
        flash("Investment deleted.", "success")
    else:
        flash("Investment record not found.", "warning")
    return redirect(url_for("investments.index"))
