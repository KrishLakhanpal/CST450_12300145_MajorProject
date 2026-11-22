from datetime import date

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   send_from_directory, url_for)
from flask_login import current_user, login_required

from . import validation as v
from .auth import home_url
from .extensions import db
from .models import Drive, Enquiry, Notification, User
from .security import is_safe_url
from .stats import placement_summary

bp = Blueprint("main", __name__)


def open_drives():
    return Drive.query.filter(Drive.deadline >= date.today()).order_by(Drive.deadline)


def render_home(form=None, errors=None, status=200):
    drives = open_drives().all()
    companies = [r[0] for r in db.session.query(Drive.company).distinct().order_by(Drive.company)]
    featured = max(drives, key=lambda d: d.top_package) if drives else None
    return render_template(
        "index.html",
        stats=placement_summary(),
        drives=drives[:6],
        companies=companies,
        featured=featured,
        form=form or {},
        errors=errors or {},
    ), status


@bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))
    return render_home()


@bp.route("/drives")
def drives():
    search = request.args.get("q", "").strip()[:100]
    query = open_drives()
    if search:
        like = f"%{search}%"
        query = query.filter(Drive.company.ilike(like) | Drive.role.ilike(like) | Drive.location.ilike(like))
    return render_template("public_drives.html", drives=query.all(), search=search)


@bp.route("/contact", methods=["POST"])
def contact():
    form = v.Form(request.form)
    name = form.check("name", v.person_name, "Your name")
    email = form.check("email", v.email)
    organisation = form.check("organisation", v.text, "Organisation", 150, required=False)
    message = form.check("message", v.long_text, "Message", 2000, required=True, min_len=10)
    if not form.ok:
        flash("Your message was not sent. Please correct the highlighted fields.", "error")
        return render_home(request.form, form.errors, 400)
    db.session.add(Enquiry(name=name, email=email, organisation=organisation, message=message))
    db.session.commit()
    flash("Thank you. The placement cell will get back to you soon.", "success")
    return redirect(url_for("main.index") + "#contact")


def send_upload(name, download_name=None):
    if not name:
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], name, download_name=download_name)


def file_owner(user_id):
    user = db.get_or_404(User, user_id)
    if not (current_user.is_admin or current_user.id == user.id):
        abort(403)
    return user


@bp.route("/files/resume/<int:user_id>")
@login_required
def resume(user_id):
    user = file_owner(user_id)
    return send_upload(user.resume, user.resume_name)


@bp.route("/files/photo/<int:user_id>")
@login_required
def photo(user_id):
    return send_upload(file_owner(user_id).photo)


@bp.route("/notifications")
@login_required
def notifications():
    return render_template("notifications.html", items=current_user.notifications[:100])


@bp.route("/notifications/<int:note_id>/open")
@login_required
def open_notification(note_id):
    note = db.get_or_404(Notification, note_id)
    if note.user_id != current_user.id:
        abort(404)
    note.is_read = True
    db.session.commit()
    return redirect(note.link if is_safe_url(note.link) else url_for("main.notifications"))


@bp.route("/notifications/read-all", methods=["POST"])
@login_required
def read_all_notifications():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return redirect(url_for("main.notifications"))
