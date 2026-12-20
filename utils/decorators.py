"""Reusable authentication and role-based access control (RBAC) decorators."""

from functools import wraps
from typing import Callable

from flask import abort, flash, g, jsonify, redirect, request, session, url_for

from utils.security import log_audit


def _wants_json() -> bool:
    return (
        request.path.startswith("/api/")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or (
            request.accept_mimetypes.accept_json
            and not request.accept_mimetypes.accept_html
        )
    )


def login_required(view: Callable) -> Callable:
    """Ensure the user is authenticated and their account is active."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.get("user"):
            if _wants_json():
                return jsonify({"error": "Authentication required."}), 401
            flash("Please sign in to access that page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        if not g.user["is_active"]:
            session.clear()
            if _wants_json():
                return jsonify({"error": "Account is deactivated."}), 403
            flash("Your account has been deactivated. Contact an administrator.", "danger")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles: str) -> Callable:
    """Restrict access to users whose role name is in allowed_roles."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not g.get("user"):
                if _wants_json():
                    return jsonify({"error": "Authentication required."}), 401
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if not g.user["is_active"]:
                session.clear()
                if _wants_json():
                    return jsonify({"error": "Account is deactivated."}), 403
                flash("Your account has been deactivated.", "danger")
                return redirect(url_for("auth.login"))
            if g.user["role_name"] not in allowed_roles:
                log_audit(
                    "UNAUTHORIZED_ACCESS_DENIED",
                    target_type="route",
                    target_id=request.path,
                    details=f"Role '{g.user['role_name']}' attempted access requiring {allowed_roles}",
                )
                if _wants_json():
                    return jsonify({"error": "Forbidden: insufficient role permissions."}), 403
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def admin_required(view: Callable) -> Callable:
    """Allow access exclusively to Admin users."""
    return role_required("admin")(view)


def user_required(view: Callable) -> Callable:
    """Allow access exclusively to Regular Users (protects private financial records)."""
    return role_required("regular_user")(view)


def viewer_required(view: Callable) -> Callable:
    """Allow access exclusively to Viewer users."""
    return role_required("viewer")(view)
