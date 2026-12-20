"""Reminders and in-app notifications blueprint (Regular User only)."""

from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from models.planning_model import (
    add_reminder,
    complete_reminder,
    delete_notification,
    delete_reminder,
    get_notifications,
    get_reminders,
    mark_all_notifications_read,
    mark_notification_read,
    update_reminder,
)
from utils.decorators import user_required
from utils.notifications_engine import sync_user_notifications
from utils.validators import clean_str, parse_iso_date, parse_non_negative_float

reminders_bp = Blueprint("reminders", __name__, url_prefix="/reminders")


@reminders_bp.route("")
@user_required
def index():
    sync_user_notifications(g.user["id"])
    reminders = get_reminders(g.user["id"])
    notifications = get_notifications(g.user["id"], limit=50)
    return render_template(
        "reminders/index.html",
        reminders=reminders,
        notifications=notifications,
        today_iso=date.today().isoformat(),
    )


@reminders_bp.route("/add", methods=["POST"])
@user_required
def add():
    title = clean_str(request.form.get("title"), 120)
    rem_type = clean_str(request.form.get("reminder_type"), 20) or "bill"
    if rem_type not in ("bill", "insurance", "budget", "savings_goal", "investment", "other"):
        rem_type = "other"
    amount, err_a = parse_non_negative_float(request.form.get("amount"), "Amount")
    due_date, err_d = parse_iso_date(request.form.get("due_date"), "Due date")
    recurrence = clean_str(request.form.get("recurrence"), 20) or "once"
    if recurrence not in ("once", "monthly", "quarterly", "yearly"):
        recurrence = "once"
    priority = clean_str(request.form.get("priority"), 15) or "medium"
    if priority not in ("low", "medium", "high"):
        priority = "medium"
    notes = clean_str(request.form.get("notes"), 250)

    if not title or err_a or err_d:
        flash(err_a or err_d or "Reminder title is required.", "danger")
        return redirect(url_for("reminders.index"))

    add_reminder(g.user["id"], title, rem_type, amount, due_date, recurrence, priority, notes)
    sync_user_notifications(g.user["id"])
    flash(f"Reminder '{title}' created.", "success")
    return redirect(url_for("reminders.index"))


@reminders_bp.route("/<int:rem_id>/edit", methods=["POST"])
@user_required
def edit(rem_id: int):
    title = clean_str(request.form.get("title"), 120)
    rem_type = clean_str(request.form.get("reminder_type"), 20) or "bill"
    amount, err_a = parse_non_negative_float(request.form.get("amount"), "Amount")
    due_date, err_d = parse_iso_date(request.form.get("due_date"), "Due date")
    recurrence = clean_str(request.form.get("recurrence"), 20) or "once"
    priority = clean_str(request.form.get("priority"), 15) or "medium"
    notes = clean_str(request.form.get("notes"), 250)

    if not title or err_a or err_d:
        flash(err_a or err_d or "Invalid reminder details.", "danger")
        return redirect(url_for("reminders.index"))

    if update_reminder(g.user["id"], rem_id, title, rem_type, amount, due_date, recurrence, priority, notes):
        sync_user_notifications(g.user["id"])
        flash("Reminder updated.", "success")
    else:
        flash("Reminder not found.", "warning")
    return redirect(url_for("reminders.index"))


@reminders_bp.route("/<int:rem_id>/complete", methods=["POST"])
@user_required
def complete(rem_id: int):
    if complete_reminder(g.user["id"], rem_id):
        flash("Reminder marked as completed.", "success")
    else:
        flash("Reminder not found.", "warning")
    return redirect(url_for("reminders.index"))


@reminders_bp.route("/<int:rem_id>/delete", methods=["POST"])
@user_required
def delete(rem_id: int):
    if delete_reminder(g.user["id"], rem_id):
        flash("Reminder deleted.", "success")
    else:
        flash("Reminder not found.", "warning")
    return redirect(url_for("reminders.index"))


@reminders_bp.route("/notifications/<int:notif_id>/read", methods=["POST"])
@user_required
def read_notification(notif_id: int):
    mark_notification_read(g.user["id"], notif_id)
    return redirect(request.referrer or url_for("reminders.index"))


@reminders_bp.route("/notifications/read-all", methods=["POST"])
@user_required
def read_all_notifications():
    mark_all_notifications_read(g.user["id"])
    flash("All notifications marked as read.", "info")
    return redirect(request.referrer or url_for("reminders.index"))


@reminders_bp.route("/notifications/<int:notif_id>/delete", methods=["POST"])
@user_required
def remove_notification(notif_id: int):
    delete_notification(g.user["id"], notif_id)
    return redirect(request.referrer or url_for("reminders.index"))
