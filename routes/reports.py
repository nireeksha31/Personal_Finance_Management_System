"""Reports, analytics, and safe CSV export blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, Response, g, render_template, request

from models.planning_model import build_report
from utils.csv_helper import build_csv_response_bytes
from utils.decorators import user_required
from utils.formatting import month_name
from utils.validators import clean_str, parse_iso_date

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")

REPORT_TYPES = [
    ("daily", "Daily Report"),
    ("weekly", "Weekly Report"),
    ("monthly", "Monthly Report"),
    ("yearly", "Yearly Report"),
    ("income", "Income Report"),
    ("expense", "Expense Report"),
    ("category", "Category-Wise Report"),
    ("savings", "Savings Goals Report"),
    ("investment", "Investment Summary"),
]


def _parse_params():
    today = date.today()
    rep_type = clean_str(request.args.get("type"), 20) or "monthly"
    valid_types = {k for k, _ in REPORT_TYPES}
    if rep_type not in valid_types:
        rep_type = "monthly"
    year = int(request.args.get("year", today.year)) if str(request.args.get("year", "")).isdigit() else today.year
    month = int(request.args.get("month", today.month)) if str(request.args.get("month", "")).isdigit() else today.month
    month = max(1, min(12, month))
    ref_raw = request.args.get("ref_date", today.isoformat())
    ref_date, err = parse_iso_date(ref_raw, required=False)
    if err or not ref_date:
        ref_date = today.isoformat()
    return rep_type, year, month, ref_date


@reports_bp.route("")
@user_required
def index():
    rep_type, year, month, ref_date = _parse_params()
    report = build_report(g.user["id"], rep_type, year, month, ref_date=ref_date)
    return render_template(
        "reports/index.html",
        report=report,
        report_types=REPORT_TYPES,
        selected_type=rep_type,
        selected_year=year,
        selected_month=month,
        ref_date=ref_date,
        months=[(m, month_name(m)) for m in range(1, 13)],
        years=list(range(date.today().year + 1, date.today().year - 6, -1)),
    )


@reports_bp.route("/export")
@user_required
def export():
    rep_type, year, month, ref_date = _parse_params()
    report = build_report(g.user["id"], rep_type, year, month, ref_date=ref_date)

    if rep_type == "savings":
        headers = ["Goal Name", "Category", "Target Amount", "Saved Amount", "Remaining", "Progress %", "Target Date", "Status"]
        rows = [
            [g_i["name"], g_i["category"], f"{g_i['target_amount']:.2f}", f"{g_i['current_saved_amount']:.2f}", f"{g_i['remaining']:.2f}", f"{g_i['percent']:.1f}%", g_i["target_date"] or "", g_i["status"]]
            for g_i in report["goals"]
        ]
    elif rep_type == "investment":
        headers = ["Name", "Category", "Invested Amount", "Current Value", "Profit / Loss", "Return %", "Date", "Mutual Fund"]
        rows = [
            [i["name"], i["category"], f"{i['invested_amount']:.2f}", f"{i['current_value']:.2f}", f"{i['profit_loss']:.2f}", f"{i['return_percent']:.2f}%", i["investment_date"], i.get("fund_name") or ""]
            for i in report["investments"]["items"]
        ]
    elif rep_type == "category":
        headers = ["Category", "Type", "Transaction Count", "Total Amount"]
        rows = [[c["category_name"], c["type"].title(), c["count"], f"{c['total']:.2f}"] for c in report["categories"]]
    else:
        headers = ["Date", "Type", "Title", "Category", "Amount", "Payment Method", "Description"]
        rows = [
            [t["transaction_date"], t["type"].title(), t["title"], t["category_name"], f"{t['amount']:.2f}", t["payment_method"], t["description"]]
            for t in report["transactions"]
        ]

    filename = f"finledger_{rep_type}_report_{year}_{month:02d}.csv"
    data = build_csv_response_bytes(headers, rows)
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
