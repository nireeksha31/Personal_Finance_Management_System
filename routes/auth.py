"""Authentication blueprint: login, registration, logout, forgot/reset password, profile."""

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from models.auth_model import (
    create_password_reset_token,
    create_user,
    get_app_setting,
    get_user_by_email,
    get_user_by_login,
    get_valid_reset_token,
    mark_reset_token_used,
    update_last_login,
    update_password,
    update_profile,
    update_user_theme,
    verify_password,
)
from utils.decorators import login_required
from utils.notifications_engine import sync_user_notifications
from utils.security import (
    generate_csrf_token,
    generate_reset_token,
    get_role_home_endpoint,
    hash_token,
    is_safe_url,
    log_audit,
    send_reset_email,
)
from utils.validators import clean_str, is_valid_email, is_valid_username, validate_password

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    if g.get("user"):
        return redirect(url_for(get_role_home_endpoint(g.user["role_name"])))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user"):
        return redirect(url_for(get_role_home_endpoint(g.user["role_name"])))

    if request.method == "POST":
        identifier = clean_str(request.form.get("identifier"), 120)
        password = request.form.get("password") or ""
        remember = request.form.get("remember") == "on"

        if not identifier or not password:
            flash("Please enter your username/email and password.", "danger")
            return render_template("auth/login.html", identifier=identifier), 400

        user = get_user_by_login(identifier)
        if not user or not verify_password(user, password):
            log_audit(
                "LOGIN_FAILED",
                target_type="user",
                target_id=identifier,
                details="Invalid credentials provided.",
                actor_user_id=None,
                actor_username=identifier,
            )
            flash("Invalid username/email or password.", "danger")
            return render_template("auth/login.html", identifier=identifier), 401

        if not user["is_active"]:
            log_audit(
                "LOGIN_BLOCKED_INACTIVE",
                target_type="user",
                target_id=user["id"],
                details="Deactivated account attempted login.",
                actor_user_id=user["id"],
                actor_username=user["username"],
            )
            flash("Your account is deactivated. Please contact an administrator.", "danger")
            return render_template("auth/login.html", identifier=identifier), 403

        # Regenerate session to prevent session fixation
        session.clear()
        session["user_id"] = user["id"]
        session["role_name"] = user["role_name"]
        session.permanent = remember
        generate_csrf_token()

        update_last_login(user["id"])
        if user["role_name"] == "regular_user":
            sync_user_notifications(user["id"])

        log_audit(
            "USER_LOGIN",
            target_type="user",
            target_id=user["id"],
            details=f"Logged in with role '{user['role_name']}'.",
            actor_user_id=user["id"],
            actor_username=user["username"],
        )

        next_url = request.args.get("next") or request.form.get("next")
        if next_url and is_safe_url(next_url) and not next_url.startswith("/logout"):
            return redirect(next_url)
        return redirect(url_for(get_role_home_endpoint(user["role_name"])))

    return render_template(
        "auth/login.html",
        allow_registration=get_app_setting("allow_registration", "1") == "1",
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.get("user"):
        return redirect(url_for(get_role_home_endpoint(g.user["role_name"])))

    if get_app_setting("allow_registration", "1") != "1":
        flash("New user registration is currently disabled by the administrator.", "warning")
        return redirect(url_for("auth.login"))

    form_data = {"full_name": "", "username": "", "email": "", "phone": ""}

    if request.method == "POST":
        full_name = clean_str(request.form.get("full_name"), 100)
        username = clean_str(request.form.get("username"), 32)
        email = clean_str(request.form.get("email"), 120).lower()
        phone = clean_str(request.form.get("phone"), 30)
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        form_data = {"full_name": full_name, "username": username, "email": email, "phone": phone}

        errors = []
        if len(full_name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not is_valid_username(username):
            errors.append("Username must be 3–32 characters (letters, numbers, _, ., -).")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        pw_err = validate_password(password)
        if pw_err:
            errors.append(pw_err)
        if password != confirm:
            errors.append("Passwords do not match.")
        if get_user_by_login(username):
            errors.append("That username is already taken.")
        if get_user_by_email(email):
            errors.append("An account with that email already exists.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("auth/register.html", form_data=form_data), 400

        # Security: always assign 'regular_user' on public registration regardless of any posted field
        user_id = create_user(
            username=username,
            email=email,
            password=password,
            full_name=full_name,
            phone=phone,
            role_name="regular_user",
        )
        log_audit(
            "USER_REGISTERED",
            target_type="user",
            target_id=user_id,
            details=f"Registered new Regular User account '{username}'.",
            actor_user_id=user_id,
            actor_username=username,
        )
        flash("Account created successfully! Please sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form_data=form_data)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_audit("USER_LOGOUT", target_type="user", target_id=g.user["id"], details="User signed out.")
    session.clear()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if g.get("user"):
        return redirect(url_for(get_role_home_endpoint(g.user["role_name"])))

    dev_reset_url = None
    if request.method == "POST":
        email = clean_str(request.form.get("email"), 120).lower()
        if not is_valid_email(email):
            flash("Please enter a valid email address.", "danger")
            return render_template("auth/forgot_password.html"), 400

        user = get_user_by_email(email)
        if user and user["is_active"]:
            raw_token, token_hash = generate_reset_token()
            expiry_mins = current_app.config.get("PASSWORD_RESET_EXPIRY_MINUTES", 30)
            create_password_reset_token(user["id"], token_hash, expiry_mins)
            reset_url = url_for("auth.reset_password", token=raw_token, _external=True)

            email_sent = send_reset_email(user["email"], user["full_name"], reset_url)
            log_audit(
                "PASSWORD_RESET_REQUESTED",
                target_type="user",
                target_id=user["id"],
                details=f"Reset link generated (email_sent={email_sent}).",
                actor_user_id=user["id"],
                actor_username=user["username"],
            )
            if not email_sent and current_app.config.get("APP_ENV") == "development":
                dev_reset_url = reset_url

        # Generic message prevents email enumeration
        flash(
            "If an active account matches that email, a single-use password reset link has been generated.",
            "info",
        )
        return render_template("auth/forgot_password.html", dev_reset_url=dev_reset_url)

    return render_template("auth/forgot_password.html")


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    token_record = get_valid_reset_token(hash_token(token))
    if not token_record or not token_record["is_active"]:
        flash("This password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        pw_err = validate_password(password)
        if pw_err:
            flash(pw_err, "danger")
            return render_template("auth/reset_password.html", token=token), 400
        if password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("auth/reset_password.html", token=token), 400

        update_password(token_record["user_id"], password)
        mark_reset_token_used(token_record["id"])
        log_audit(
            "PASSWORD_RESET_COMPLETED",
            target_type="user",
            target_id=token_record["user_id"],
            details="Password updated via one-time reset token.",
            actor_user_id=token_record["user_id"],
            actor_username=token_record["username"],
        )
        flash("Your password has been reset. You can now sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", token=token)


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        action = request.form.get("action", "profile")
        if action == "password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""
            if not verify_password(g.user, current_pw):
                flash("Current password is incorrect.", "danger")
                return redirect(url_for("auth.profile"))
            pw_err = validate_password(new_pw)
            if pw_err:
                flash(pw_err, "danger")
                return redirect(url_for("auth.profile"))
            if new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
                return redirect(url_for("auth.profile"))
            update_password(g.user["id"], new_pw)
            log_audit("PASSWORD_CHANGED", target_type="user", target_id=g.user["id"], details="User changed own password.")
            flash("Password updated successfully.", "success")
            return redirect(url_for("auth.profile"))

        # Profile info update (Viewer is strictly read-only for settings/records)
        if g.user["role_name"] == "viewer":
            flash("Viewers have read-only profile access. Contact an administrator to change details.", "warning")
            return redirect(url_for("auth.profile"))

        full_name = clean_str(request.form.get("full_name"), 100)
        email = clean_str(request.form.get("email"), 120).lower()
        phone = clean_str(request.form.get("phone"), 30)
        if len(full_name) < 2 or not is_valid_email(email):
            flash("Please provide a valid full name and email address.", "danger")
            return redirect(url_for("auth.profile"))
        existing = get_user_by_email(email)
        if existing and existing["id"] != g.user["id"]:
            flash("That email address is already in use by another account.", "danger")
            return redirect(url_for("auth.profile"))

        update_profile(g.user["id"], full_name, email, phone)
        log_audit("PROFILE_UPDATED", target_type="user", target_id=g.user["id"], details="Updated profile details.")
        flash("Profile updated successfully.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/profile.html")


@auth_bp.route("/api/theme", methods=["POST"])
@login_required
def api_theme():
    payload = request.get_json(silent=True) or {}
    theme = str(payload.get("theme", "light")).lower()
    if theme not in ("light", "dark", "system"):
        return jsonify({"error": "Invalid theme value."}), 400
    update_user_theme(g.user["id"], theme)
    return jsonify({"status": "ok", "theme": theme})
