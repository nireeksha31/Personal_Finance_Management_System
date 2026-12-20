"""Income allocation planner blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from models.auth_model import get_user_settings
from models.planning_model import get_allocations_with_actuals, save_allocations
from utils.decorators import user_required
from utils.formatting import month_name
from utils.validators import parse_non_negative_float

allocations_bp = Blueprint("allocations", __name__, url_prefix="/allocations")

PRESETS = {
    "50_30_20": {"needs": 50.0, "wants": 30.0, "savings": 12.0, "investments": 8.0, "other": 0.0},
    "50_30_20_pure": {"needs": 50.0, "wants": 30.0, "savings": 20.0, "investments": 0.0, "other": 0.0},
    "60_20_20": {"needs": 60.0, "wants": 20.0, "savings": 10.0, "investments": 10.0, "other": 0.0},
    "40_25_35": {"needs": 40.0, "wants": 25.0, "savings": 15.0, "investments": 20.0, "other": 0.0},
}


@allocations_bp.route("", methods=["GET"])
@user_required
def index():
    today = date.today()
    year = int(request.args.get("year", today.year)) if str(request.args.get("year", "")).isdigit() else today.year
    month = int(request.args.get("month", today.month)) if str(request.args.get("month", "")).isdigit() else today.month
    month = max(1, min(12, month))

    data = get_allocations_with_actuals(g.user["id"], year, month)
    settings = get_user_settings(g.user["id"])
    return render_template(
        "allocations/index.html",
        data=data,
        monthly_income_target=float(settings.get("monthly_income_target") or 0),
        selected_year=year,
        selected_month=month,
        selected_month_name=month_name(month),
        months=[(m, month_name(m)) for m in range(1, 13)],
        years=list(range(today.year + 1, today.year - 4, -1)),
    )


@allocations_bp.route("/save", methods=["POST"])
@user_required
def save():
    preset = request.form.get("preset", "").strip()
    if preset in PRESETS:
        updates = [{"bucket_key": k, "percentage": v} for k, v in PRESETS[preset].items()]
        save_allocations(g.user["id"], updates)
        flash("Allocation preset applied successfully.", "success")
        return redirect(url_for("allocations.index"))

    keys = ("needs", "wants", "savings", "investments", "other")
    updates = []
    total = 0.0
    for k in keys:
        val, err = parse_non_negative_float(request.form.get(f"pct_{k}", "0"), k.title())
        if err:
            flash(err, "danger")
            return redirect(url_for("allocations.index"))
        updates.append({"bucket_key": k, "percentage": val})
        total += val

    if abs(total - 100.0) > 0.01:
        flash(f"Allocation percentages must add up to exactly 100% (currently {total:.1f}%).", "danger")
        return redirect(url_for("allocations.index"))

    save_allocations(g.user["id"], updates)
    flash("Income allocation percentages updated.", "success")
    return redirect(url_for("allocations.index"))
