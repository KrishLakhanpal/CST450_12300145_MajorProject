from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from . import validation as v
from .auth import read_student_details
from .extensions import db
from .fields import read_values
from .models import Answer, Application, Drive, ProfileField, Stage
from .resume_matcher import extract_text, match_skills
from .utils import (MAX_PHOTO_SIZE, MAX_RESUME_SIZE, PHOTO_TYPES, RESUME_TYPES, check_upload, delete_upload,
                    save_upload, upload_path)

bp = Blueprint("student", __name__, url_prefix="/student")


@bp.before_request
@login_required
def require_student():
    if current_user.is_admin:
        abort(403)


@bp.route("/")
def dashboard():
    apps = current_user.applications
    applied_ids = {a.drive_id for a in apps}
    open_drives = Drive.query.filter(Drive.deadline >= date.today()).order_by(Drive.deadline).all()
    recommended = [d for d in open_drives if d.id not in applied_ids and d.is_eligible(current_user)]
    upcoming = sorted((i for a in apps for i in a.upcoming_interviews), key=lambda i: i.scheduled_at)
    return render_template(
        "student/dashboard.html",
        total=len(apps),
        active=sum(1 for a in apps if a.stage.kind == "open"),
        offers=sum(1 for a in apps if a.stage.kind == "offer"),
        eligible_count=len(recommended),
        recommended=recommended[:3],
        deadlines=recommended[:5],
        upcoming=upcoming,
        recent=sorted(apps, key=lambda a: a.applied_at, reverse=True)[:5],
    )


@bp.route("/drives")
def drives():
    view = request.args.get("view", "open")
    search = request.args.get("q", "").strip()[:100]

    query = Drive.query.order_by(Drive.deadline)
    if view != "all":
        query = query.filter(Drive.deadline >= date.today())
    if search:
        like = f"%{search}%"
        query = query.filter(Drive.company.ilike(like) | Drive.role.ilike(like) | Drive.location.ilike(like))
    drive_list = query.all()
    if view == "eligible":
        drive_list = [d for d in drive_list if d.is_eligible(current_user)]

    applied = {a.drive_id: a for a in current_user.applications}
    return render_template("student/drives.html", drives=drive_list, applied=applied, view=view, search=search)


@bp.route("/drives/<int:drive_id>")
def drive_detail(drive_id):
    drive = db.get_or_404(Drive, drive_id)
    application = Application.query.filter_by(student_id=current_user.id, drive_id=drive.id).first()
    return render_template(
        "student/drive_detail.html",
        drive=drive,
        application=application,
        can_withdraw=bool(application and application.stage == Stage.initial() and drive.is_open),
        checks=drive.eligibility_checks(current_user),
        issues=drive.eligibility_issues(current_user),
        missing_fields=current_user.missing_required_fields,
        form=request.form,
    )


@bp.route("/drives/<int:drive_id>/apply", methods=["POST"])
def apply(drive_id):
    drive = db.get_or_404(Drive, drive_id)
    back = redirect(url_for("student.drive_detail", drive_id=drive.id))

    if Application.query.filter_by(student_id=current_user.id, drive_id=drive.id).first():
        flash("You have already applied to this drive.", "error")
        return back
    if not drive.is_open:
        flash("Applications for this drive are closed.", "error")
        return back
    if not drive.is_eligible(current_user):
        flash("You do not meet the eligibility criteria for this drive.", "error")
        return back
    if not current_user.resume:
        flash("Upload your resume from My Profile before applying.", "error")
        return back
    if current_user.missing_required_fields:
        flash("Complete the required details in My Profile before applying.", "error")
        return back
    form = v.Form(request.form)
    answers = read_values(drive.questions, form, "q_")
    if not form.ok:
        return render_template(
            "student/drive_detail.html", drive=drive, application=None, can_withdraw=False,
            checks=drive.eligibility_checks(current_user), issues=[], missing_fields=[],
            form=request.form, errors=form.errors,
        ), 400

    score, matched = match_skills(current_user.resume_text, drive.skill_list)
    application = Application(student=current_user, drive=drive, stage=Stage.initial(),
                              match_score=score, matched_skills=", ".join(matched))
    application.answers = [Answer(question=q, value=v) for q, v in answers.items() if v]
    db.session.add(application)
    db.session.commit()
    flash(f"Application submitted to {drive.company}. Resume match: {score:g}%", "success")
    return back


@bp.route("/applications/<int:app_id>/withdraw", methods=["POST"])
def withdraw(app_id):
    application = db.get_or_404(Application, app_id)
    if application.student_id != current_user.id:
        abort(403)
    if application.stage != Stage.initial() or not application.drive.is_open:
        flash("This application can no longer be withdrawn.", "error")
    else:
        db.session.delete(application)
        db.session.commit()
        flash("Application withdrawn.", "success")
    return redirect(url_for("student.applications"))


@bp.route("/applications")
def applications():
    apps = sorted(current_user.applications, key=lambda a: a.applied_at, reverse=True)
    return render_template("student/applications.html", apps=apps)


@bp.route("/profile", methods=["GET", "POST"])
def profile():
    u = current_user
    extra_fields = ProfileField.active_fields()
    if request.method == "POST":
        form = v.Form(request.form)
        details = read_student_details(form, u)
        linkedin = form.check("linkedin", v.url, "LinkedIn URL", "linkedin.com")
        github = form.check("github", v.url, "GitHub URL", "github.com")
        bio = form.check("bio", v.long_text, "About you", 1000)
        extra = read_values(extra_fields, form, "field_")
        photo = request.files.get("photo")
        if photo and photo.filename:
            try:
                check_upload(photo, PHOTO_TYPES, "Profile photo", MAX_PHOTO_SIZE)
            except ValueError as e:
                form.error("photo", str(e))
        if not form.ok:
            return render_template("student/profile.html", form=request.form, errors=form.errors,
                                   extra_fields=extra_fields), 400

        for key, value in details.items():
            setattr(u, key, value)
        u.linkedin, u.github, u.bio = linkedin, github, bio
        for field, value in extra.items():
            u.set_field_value(field, value)
        if photo and photo.filename:
            new_photo = save_upload(photo, PHOTO_TYPES, "Profile photo", MAX_PHOTO_SIZE)
            delete_upload(u.photo)
            u.photo = new_photo
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("student.profile"))

    return render_template("student/profile.html", form={}, extra_fields=extra_fields)


@bp.route("/profile/resume", methods=["POST"])
def upload_resume():
    file = request.files.get("resume")
    if not file or not file.filename:
        flash("Choose a resume file to upload.", "error")
        return redirect(url_for("student.profile") + "#resume")
    try:
        name = save_upload(file, RESUME_TYPES, "Resume", MAX_RESUME_SIZE)
    except ValueError as e:
        flash(str(e), "error")
        return redirect(url_for("student.profile") + "#resume")

    text = extract_text(upload_path(name))
    delete_upload(current_user.resume)
    current_user.resume = name
    current_user.resume_name = secure_filename(file.filename) or name
    current_user.resume_text = text
    db.session.commit()
    if text.strip():
        flash("Resume uploaded.", "success")
    else:
        flash("Resume uploaded, but no text could be read from it. Match scores may be low.", "error")
    return redirect(url_for("student.profile"))
