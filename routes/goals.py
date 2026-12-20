"""Savings goals and contributions blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from models.planning_model import add_goal, add_goal_contribution, delete_goal, get_goals, update_goal
from utils.decorators import user_required
from utils.validators import clean_str, parse_iso_date, parse_non_negative_float, parse_positive_float

goals_bp = Blueprint("goals", __name__, url_prefix="/goals")


@goals_bp.route("")
@user_required
def index():
    goals = get_goals(g.user["id"])
    active_goals = [g_item for g_item in goals if g_item["status"] != "completed"]
    completed_goals = [g_item for g_item in goals if g_item["status"] == "completed"]
    total_target = sum(x["target_amount"] for x in goals)
    total_saved = sum(x["current_saved_amount"] for x in goals)
    overall_pct = min(100.0, round((total_saved / total_target * 100), 1)) if total_target > 0 else 0.0
    return render_template(
        "goals/index.html",
        goals=goals,
        active_goals=active_goals,
        completed_goals=completed_goals,
        total_target=round(total_target, 2),
        total_saved=round(total_saved, 2),
        total_remaining=round(max(0.0, total_target - total_saved), 2),
        overall_pct=overall_pct,
        today_iso=date.today().isoformat(),
    )


@goals_bp.route("/add", methods=["POST"])
@user_required
def add():
    name = clean_str(request.form.get("name"), 100)
    target, err_t = parse_positive_float(request.form.get("target_amount"), "Target amount")
    saved, err_s = parse_non_negative_float(request.form.get("current_saved_amount"), "Current saved amount")
    t_date, err_d = parse_iso_date(request.form.get("target_date"), "Target date", required=False)
    category = clean_str(request.form.get("category"), 40) or "General"
    notes = clean_str(request.form.get("notes"), 250)

    if not name or err_t or err_s or err_d:
        flash(err_t or err_s or err_d or "Goal name is required.", "danger")
        return redirect(url_for("goals.index"))

    add_goal(g.user["id"], name, target, saved, t_date, category, notes)
    flash(f"Savings goal '{name}' created.", "success")
    return redirect(url_for("goals.index"))


@goals_bp.route("/<int:goal_id>/edit", methods=["POST"])
@user_required
def edit(goal_id: int):
    name = clean_str(request.form.get("name"), 100)
    target, err_t = parse_positive_float(request.form.get("target_amount"), "Target amount")
    saved, err_s = parse_non_negative_float(request.form.get("current_saved_amount"), "Current saved amount")
    t_date, err_d = parse_iso_date(request.form.get("target_date"), "Target date", required=False)
    category = clean_str(request.form.get("category"), 40) or "General"
    status = clean_str(request.form.get("status"), 20) or "active"
    if status not in ("active", "paused", "completed"):
        status = "active"
    notes = clean_str(request.form.get("notes"), 250)

    if not name or err_t or err_s or err_d:
        flash(err_t or err_s or err_d or "Invalid goal values.", "danger")
        return redirect(url_for("goals.index"))

    if update_goal(g.user["id"], goal_id, name, target, saved, t_date, category, status, notes):
        flash("Savings goal updated.", "success")
    else:
        flash("Savings goal not found.", "warning")
    return redirect(url_for("goals.index"))


@goals_bp.route("/<int:goal_id>/contribute", methods=["POST"])
@user_required
def contribute(goal_id: int):
    amount, err_a = parse_positive_float(request.form.get("amount"), "Contribution amount")
    c_date, err_d = parse_iso_date(request.form.get("contribution_date"), "Contribution date")
    notes = clean_str(request.form.get("notes"), 200)
    if err_a or err_d:
        flash(err_a or err_d, "danger")
        return redirect(url_for("goals.index"))

    res = add_goal_contribution(g.user["id"], goal_id, amount, c_date, notes)
    if not res:
        flash("Savings goal not found.", "warning")
    elif res["just_completed"]:
        flash(f"Contribution added! Congratulations — '{res['name']}' is now COMPLETED!", "success")
    else:
        flash(f"Added contribution to '{res['name']}'.", "success")
    return redirect(url_for("goals.index"))


@goals_bp.route("/<int:goal_id>/delete", methods=["POST"])
@user_required
def delete(goal_id: int):
    if delete_goal(g.user["id"], goal_id):
        flash("Savings goal deleted.", "success")
    else:
        flash("Savings goal not found.", "warning")
    return redirect(url_for("goals.index"))
