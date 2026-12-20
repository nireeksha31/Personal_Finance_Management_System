"""Viewer blueprint: strictly read-only views explicitly shared by account owners."""

from datetime import date

from flask import Blueprint, abort, g, jsonify, render_template, request

from models.finance_model import get_dashboard_data, get_transactions_paginated
from models.planning_model import (
    build_report,
    get_budgets_with_usage,
    get_goals,
    get_insurance_policies,
    get_investments,
)
from models.viewer_model import get_grants_for_viewer, get_permission_grant
from utils.decorators import viewer_required
from utils.security import log_audit

viewer_bp = Blueprint("viewer", __name__, url_prefix="/viewer")

SECTION_PERM_MAP = {
    "dashboard": "can_view_dashboard",
    "transactions": "can_view_transactions",
    "budgets": "can_view_budgets",
    "goals": "can_view_goals",
    "investments": "can_view_investments",
    "insurance": "can_view_insurance",
    "reports": "can_view_reports",
}


@viewer_bp.route("/dashboard")
@viewer_required
def dashboard():
    grants = get_grants_for_viewer(g.user["id"])
    return render_template("viewer/dashboard.html", grants=grants)


@viewer_bp.route("/shared/<int:owner_id>/<section>")
@viewer_required
def shared_section(owner_id: int, section: str):
    perm_key = SECTION_PERM_MAP.get(section)
    if not perm_key:
        abort(404)
    grant = get_permission_grant(g.user["id"], owner_id)
    if not grant or not grant.get(perm_key):
        log_audit(
            "VIEWER_ACCESS_DENIED",
            target_type="viewer_permission",
            target_id=f"{owner_id}:{section}",
            details=f"Viewer attempted unauthorized access to owner {owner_id} section '{section}'.",
        )
        abort(403)

    today = date.today()
    year = int(request.args.get("year", today.year)) if str(request.args.get("year", "")).isdigit() else today.year
    month = int(request.args.get("month", today.month)) if str(request.args.get("month", "")).isdigit() else today.month
    month = max(1, min(12, month))

    payload = {}
    if section == "dashboard":
        payload = get_dashboard_data(owner_id, year=year, month=month)
    elif section == "transactions":
        page = int(request.args.get("page", 1)) if str(request.args.get("page", "")).isdigit() else 1
        payload = get_transactions_paginated(owner_id, page=page, per_page=15)
    elif section == "budgets":
        payload = {"items": get_budgets_with_usage(owner_id, year, month)}
    elif section == "goals":
        payload = {"items": get_goals(owner_id)}
    elif section == "investments":
        payload = get_investments(owner_id)
    elif section == "insurance":
        payload = get_insurance_policies(owner_id)
    elif section == "reports":
        rep_type = request.args.get("type", "monthly")
        payload = build_report(owner_id, rep_type, year, month)

    return render_template(
        "viewer/shared_view.html",
        grant=grant,
        section=section,
        payload=payload,
        year=year,
        month=month,
        owner_currency=grant.get("owner_currency") or "INR",
    )


@viewer_bp.route("/api/shared/<int:owner_id>/dashboard")
@viewer_required
def api_shared_dashboard(owner_id: int):
    grant = get_permission_grant(g.user["id"], owner_id)
    if not grant or not grant.get("can_view_dashboard"):
        return jsonify({"error": "Forbidden"}), 403
    today = date.today()
    data = get_dashboard_data(owner_id, year=today.year, month=today.month)
    return jsonify(data)
