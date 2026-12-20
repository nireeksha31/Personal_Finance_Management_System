"""Regular User dashboard blueprint and live Chart.js JSON API."""

from datetime import date

from flask import Blueprint, g, jsonify, render_template, request

from models.finance_model import get_dashboard_data
from utils.decorators import user_required
from utils.formatting import month_name
from utils.notifications_engine import sync_user_notifications

dashboard_bp = Blueprint("dashboard", __name__)


def _parse_period():
    today = date.today()
    try:
        year = int(request.args.get("year", today.year))
        if year < 2000 or year > 2100:
            year = today.year
    except ValueError:
        year = today.year
    try:
        month = int(request.args.get("month", today.month))
        if month < 1 or month > 12:
            month = today.month
    except ValueError:
        month = today.month
    return year, month


@dashboard_bp.route("/dashboard")
@user_required
def index():
    year, month = _parse_period()
    sync_user_notifications(g.user["id"])
    data = get_dashboard_data(g.user["id"], year=year, month=month)
    months = [(m, month_name(m)) for m in range(1, 13)]
    years = list(range(date.today().year + 1, date.today().year - 6, -1))
    return render_template(
        "dashboard/user_dashboard.html",
        data=data,
        selected_year=year,
        selected_month=month,
        selected_month_name=month_name(month),
        months=months,
        years=years,
    )


@dashboard_bp.route("/api/dashboard/data")
@user_required
def api_data():
    year, month = _parse_period()
    data = get_dashboard_data(g.user["id"], year=year, month=month)
    return jsonify(data)
