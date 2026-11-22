from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from . import validation as v
from .extensions import db
from .emails import html_email
from .mailer import mail_enabled, send_mail
from .models import User
from .security import is_safe_url
from .settings import site

bp = Blueprint("auth", __name__)

def home_url(user):
    return url_for("admin.dashboard" if user.is_admin else "student.dashboard")


def invalid(template, form, **context):
    return render_template(template, form=form.data, errors=form.errors, **context), 400


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))

    if request.method == "POST":
        form = v.Form(request.form)
        email = form.check("email", v.email)
        if not request.form.get("password"):
            form.error("password", "Password is required.")
        if not form.ok:
            return invalid("auth/login.html", form)
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(request.form["password"]):
            login_user(user, remember=bool(request.form.get("remember")))
            next_url = request.args.get("next")
            return redirect(next_url if is_safe_url(next_url) else home_url(user))
        flash("Invalid email or password.", "error")

    return render_template("auth/login.html", form=request.form)


def read_student_details(form, user=None):
    """Fields shared by registration and the student profile. Returns a dict of clean values."""
    current = user or User()
    details = {
        "name": form.check("name", v.person_name),
        "phone": form.check("phone", v.mobile),
        "program": form.check("program", v.option, "program", "Programme", current.program),
        "department": form.check("department", v.option, "department", "Department", current.department),
        "branch": form.check("branch", v.option, "branch", "Branch", current.branch),
        "section_name": form.check("section", v.section_name),
        "batch": form.check("batch", v.option, "batch", "Batch", current.batch),
        "cgpa": form.check("cgpa", v.number, "CGPA", 0, 10),
        "backlogs": form.check("backlogs", v.whole_number, "Active backlogs", 0, 50, required=False, default=0),
    }
    # a branch may belong to certain departments
    department, branch = details["department"], details["branch"]
    if branch and department and not branch.fits(department):
        form.error("branch", f"{branch.name} is not a branch of {department.name}.")
    return details


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))

    if request.method == "POST":
        form = v.Form(request.form)
        details = read_student_details(form)
        roll_no = form.check("roll_no", v.roll_number)
        email = form.check("email", v.email, site()["email_domain"])
        password = form.check("password", v.password)
        form.check("confirm_password", v.matches, request.form.get("password"))
        if email and User.query.filter_by(email=email).first():
            form.error("email", "An account with this email already exists.")
        if roll_no and User.query.filter_by(roll_no=roll_no).first():
            form.error("roll_no", "This roll number is already registered.")
        if not form.ok:
            return invalid("auth/register.html", form)

        user = User(roll_no=roll_no, email=email, **details)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        flash("Welcome! Upload your resume from My Profile before applying to drives.", "success")
        return redirect(url_for("student.dashboard"))

    return render_template("auth/register.html", form={})


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        form = v.Form(request.form)
        if not current_user.check_password(request.form.get("current_password", "")):
            form.error("current_password", "Current password is incorrect.")
        password = form.check("new_password", v.password)
        form.check("confirm_password", v.matches, request.form.get("new_password"))
        if password and current_user.check_password(password):
            form.error("new_password", "The new password must be different from the current one.")
        if not form.ok:
            return invalid("auth/change_password.html", form)

        current_user.set_password(password)
        db.session.commit()
        flash("Password changed successfully.", "success")
        return redirect(home_url(current_user))

    return render_template("auth/change_password.html", form={})


# Password reset

def reset_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")


def reset_token(user):
    # includes part of the current hash, so the link stops working once the password changes
    return reset_serializer().dumps({"id": user.id, "h": user.password_hash[-12:]})


def user_from_token(token):
    max_age = current_app.config["RESET_LINK_HOURS"] * 3600
    try:
        data = reset_serializer().loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("id"))
    if user and user.password_hash[-12:] == data.get("h"):
        return user
    return None


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        form = v.Form(request.form)
        email = form.check("email", v.email)
        if not form.ok:
            return invalid("auth/forgot_password.html", form)
        user = User.query.filter_by(email=email).first()
        if user:
            link = url_for("auth.reset_password", token=reset_token(user), _external=True)
            hours = current_app.config["RESET_LINK_HOURS"]
            body = (f"Hello {user.name},\n\n"
                    f"Use this link to set a new password. It works for {hours} hour(s) and only once:\n"
                    f"{link}\n\n"
                    f"If you did not ask for this, ignore this email.\n\n{site()['cell_name']}")
            send_mail([user.email], "Reset your placement portal password", body,
                      html=html_email("Reset your password", body, link, button="Set a new password"))
        # same message either way, so the form cannot be used to find out who is registered
        flash("If an account exists for that email, a reset link has been sent to it.", "success")
        if not mail_enabled():
            flash("Email is not set up on this portal yet. Ask the placement cell to reset your password.", "error")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html", form={})


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = user_from_token(token)
    if not user:
        flash("This reset link is invalid or has expired. Request a new one.", "error")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        form = v.Form(request.form)
        password = form.check("password", v.password)
        form.check("confirm_password", v.matches, request.form.get("password"))
        if not form.ok:
            return invalid("auth/reset_password.html", form)
        user.set_password(password)
        db.session.commit()
        flash("Password updated. You can log in now.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset_password.html", form={})
