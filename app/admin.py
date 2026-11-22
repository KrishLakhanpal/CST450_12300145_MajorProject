import csv
import io
from collections import Counter
from datetime import date, datetime, timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from . import validation as v
from .extensions import db
from .fields import fill_field
from .models import (INTERVIEW_MODES, INTERVIEW_RESULTS, Application, Drive, DriveQuestion, Enquiry, Interview, Option, ProfileField,
                     Stage, User)
from .notify import (notify, notify_applied_on_behalf, notify_interview, notify_interview_result, notify_new_drive,
                     notify_offer, notify_stage_change)
from .resume_matcher import match_skills
from .security import is_safe_url
from .stats import option_rows, placed_student_ids, placement_summary, stage_segments
from .utils import delete_upload

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
@login_required
def require_admin():
    if not current_user.is_admin:
        abort(403)


@bp.app_context_processor
def unread_enquiries():
    if current_user.is_authenticated and current_user.is_admin:
        return {"unread_enquiries": Enquiry.query.filter_by(is_read=False).count()}
    return {}


@bp.route("/")
def dashboard():
    today = date.today()
    segments, total = stage_segments()
    closing = (Drive.query.filter(Drive.deadline >= today, Drive.deadline <= today + timedelta(days=7))
               .order_by(Drive.deadline).all())
    return render_template(
        "admin/dashboard.html",
        stats=placement_summary(),
        segments=segments,
        total_apps=total,
        branches=option_rows("branch"),
        closing=closing,
        upcoming=Drive.query.filter(Drive.drive_date >= today).order_by(Drive.drive_date).limit(5).all(),
        recent=Application.query.order_by(Application.applied_at.desc()).limit(6).all(),
        enquiries=Enquiry.query.order_by(Enquiry.created_at.desc()).limit(3).all(),
    )


# Drives

@bp.route("/drives")
def drives():
    search = request.args.get("q", "").strip()[:100]
    query = Drive.query.order_by(Drive.drive_date.desc())
    if search:
        like = f"%{search}%"
        query = query.filter(Drive.company.ilike(like) | Drive.role.ilike(like))
    return render_template("admin/drives.html", drives=query.all(), search=search)


def read_drive(form, drive=None):
    """Validates the drive form. Returns a dict of clean values; errors go into form.errors."""
    current = drive or Drive()
    values = {
        "company": form.check("company", v.text, "Company name", 100, min_len=2),
        "role": form.check("role", v.text, "Job role", 100, min_len=2),
        "job_type": form.check("job_type", v.option, "job_type", "Job type", current.job_type),
        "location": form.check("location", v.text, "Job location", 100, required=False),
        "description": form.check("description", v.long_text, "Description", 5000),
        "package": form.check("package", v.number, "Package", 0.1, 500),
        "package_max": form.check("package_max", v.number, "Package up to", 0.1, 500, required=False),
        "min_cgpa": form.check("min_cgpa", v.number, "Minimum CGPA", 0, 10, required=False, default=0),
        "max_backlogs": form.check("max_backlogs", v.whole_number, "Maximum backlogs", 0, 50,
                                   required=False, default=0),
        "programs": form.check_list("programs", v.options, "program", "programmes", current.programs),
        "branches": form.check_list("branches", v.options, "branch", "branches", current.branches),
        "batches": form.check_list("batches", v.options, "batch", "batches", current.batches),
        "skills": form.check("skills", v.tag_list, "Required skills"),
    }
    # a new or moved deadline cannot be in the past; an existing past deadline may stay as it is
    deadline = form.check("deadline", v.a_date, "Application deadline")
    if deadline and deadline < date.today() and (drive is None or deadline != drive.deadline):
        form.error("deadline", "Application deadline cannot be in the past.")
    drive_date = form.check("drive_date", v.a_date, "Drive date")
    if deadline and drive_date and deadline > drive_date:
        form.error("deadline", "Application deadline must be on or before the drive date.")
    values.update(deadline=deadline, drive_date=drive_date)
    if values["package"] and values["package_max"] and values["package_max"] <= values["package"]:
        form.error("package_max", "The upper end must be more than the starting package.")
    return values


def drive_form(drive, form, errors=None, status=200):
    return render_template("admin/drive_form.html", drive=drive, form=form, errors=errors or {}), status


@bp.route("/drives/new", methods=["GET", "POST"])
def new_drive():
    if request.method == "POST":
        form = v.Form(request.form)
        values = read_drive(form)
        if not form.ok:
            return drive_form(None, request.form, form.errors, 400)
        drive = Drive(**values)
        db.session.add(drive)
        db.session.commit()
        count = notify_new_drive(drive)
        flash(f"Drive for {drive.company} posted and {count} eligible student(s) notified. "
              "You can add application questions below.", "success")
        return redirect(url_for("admin.questions", drive_id=drive.id))
    return drive_form(None, {})


@bp.route("/drives/<int:drive_id>/edit", methods=["GET", "POST"])
def edit_drive(drive_id):
    drive = db.get_or_404(Drive, drive_id)
    if request.method == "POST":
        form = v.Form(request.form)
        values = read_drive(form, drive)
        if not form.ok:
            return drive_form(drive, request.form, form.errors, 400)
        for key, value in values.items():
            setattr(drive, key, value)
        db.session.commit()
        flash("Drive updated.", "success")
        return redirect(url_for("admin.drives"))
    return drive_form(drive, {})


@bp.route("/drives/<int:drive_id>/delete", methods=["POST"])
def delete_drive(drive_id):
    drive = db.get_or_404(Drive, drive_id)
    db.session.delete(drive)
    db.session.commit()
    flash(f"Drive for {drive.company} deleted.", "success")
    return redirect(url_for("admin.drives"))


# Drive questions

@bp.route("/drives/<int:drive_id>/questions")
def questions(drive_id):
    return render_template("admin/questions.html", drive=db.get_or_404(Drive, drive_id))


@bp.route("/drives/<int:drive_id>/questions/new", methods=["GET", "POST"])
@bp.route("/drives/<int:drive_id>/questions/<int:question_id>", methods=["GET", "POST"])
def edit_question(drive_id, question_id=None):
    drive = db.get_or_404(Drive, drive_id)
    if question_id:
        question = db.get_or_404(DriveQuestion, question_id)
        if question.drive_id != drive.id:
            abort(404)
    else:
        question = DriveQuestion(position=len(drive.questions))
    back = url_for("admin.questions", drive_id=drive.id)
    if request.method == "POST":
        form = v.Form(request.form)
        with db.session.no_autoflush:
            saved = fill_field(question, form)
        if not saved:
            db.session.rollback()
            return render_template("setup/field_form.html", field=question, form=request.form, errors=form.errors,
                                   title=f"Question for {drive.company}", back=back), 400
        question.drive = drive
        db.session.add(question)
        db.session.commit()
        flash("Question saved.", "success")
        return redirect(back)
    return render_template("setup/field_form.html", field=question, form={},
                           title=f"Question for {drive.company}", back=back)


@bp.route("/drives/<int:drive_id>/questions/<int:question_id>/delete", methods=["POST"])
def delete_question(drive_id, question_id):
    question = db.get_or_404(DriveQuestion, question_id)
    if question.drive_id != drive_id:
        abort(404)
    db.session.delete(question)
    db.session.commit()
    flash("Question deleted.", "success")
    return redirect(url_for("admin.questions", drive_id=drive_id))


# Applicants

def filtered_applicants(drive, stage_id):
    query = Application.query.filter_by(drive_id=drive.id)
    if stage_id:
        query = query.filter_by(stage_id=stage_id)
    return query.order_by(Application.match_score.desc(), Application.applied_at).all()


@bp.route("/drives/<int:drive_id>/applicants")
def applicants(drive_id):
    drive = db.get_or_404(Drive, drive_id)
    stage_id = request.args.get("stage", type=int)
    return render_template(
        "admin/applicants.html",
        drive=drive,
        apps=filtered_applicants(drive, stage_id),
        stage_id=stage_id,
        counts=Counter(a.stage_id for a in drive.applications),
    )


@bp.route("/applications/<int:app_id>/status", methods=["POST"])
def update_status(app_id):
    application = db.get_or_404(Application, app_id)
    stage = db.session.get(Stage, request.form.get("stage", type=int) or 0)
    if not stage:
        flash("Choose a valid stage.", "error")
    elif stage != application.stage:
        application.stage = stage
        db.session.commit()
        notify_stage_change(application)
        flash(f"{application.student.name} moved to {stage.name}. The student has been notified.", "success")
        if stage.kind == "offer" and not application.has_offer_details:
            return redirect(url_for("admin.offer", app_id=application.id))
        if stage.schedule:
            return redirect(url_for("admin.interviews", app_id=application.id, moved=1))
    next_url = request.form.get("next")
    if not is_safe_url(next_url):
        next_url = url_for("admin.applicants", drive_id=application.drive_id)
    return redirect(next_url)


# Offer details

@bp.route("/applications/<int:app_id>/offer", methods=["GET", "POST"])
def offer(app_id):
    application = db.get_or_404(Application, app_id)
    if request.method == "POST":
        form = v.Form(request.form)
        values = {
            "offer_package": form.check("offer_package", v.number, "Offered package", 0.1, 500),
            "offer_designation": form.check("offer_designation", v.text, "Designation", 100, required=False),
            "offer_location": form.check("offer_location", v.text, "Job location", 100, required=False),
            "joining_date": form.check("joining_date", v.a_date, "Joining date", required=False),
            "offer_notes": form.check("offer_notes", v.long_text, "Notes", 1000),
        }
        if not form.ok:
            return render_template("admin/offer.html", application=application, form=request.form,
                                   errors=form.errors), 400
        first_time = not application.has_offer_details
        for key, value in values.items():
            setattr(application, key, value)
        db.session.commit()
        notify_offer(application)
        flash(f"Offer details {'saved' if first_time else 'updated'} and sent to {application.student.name}.",
              "success")
        return redirect(url_for("admin.applicants", drive_id=application.drive_id))
    return render_template("admin/offer.html", application=application, form={})


# Interviews

def read_interview(form, prefix="", require_future=True):
    """Validates one round of the interview form (fields named prefix + field). Returns a dict of values."""
    def name(field):
        return prefix + field

    day = form.check(name("date"), v.a_date, "Interview date", not_before=date.today() if require_future else None)
    time_text = (form.data.get(name("time")) or "").strip()
    start = None
    try:
        start = datetime.strptime(time_text, "%H:%M").time()
    except ValueError:
        form.error(name("time"), "Interview time is required." if not time_text else "Enter a valid time.")
    mode = form.check(name("mode"), v.choice, "mode", INTERVIEW_MODES)
    values = {
        "round_name": form.check(name("round_name"), v.text, "Round", 80, min_len=2),
        "duration": form.check(name("duration"), v.whole_number, "Duration", 5, 480, required=False, default=30),
        "mode": mode,
        "venue": form.check(name("venue"), v.text, "Venue", 200, required=mode == "In person"),
        "meeting_link": form.check(name("meeting_link"), v.url, "Meeting link", required=mode == "Online"),
        "instructions": form.check(name("instructions"), v.long_text, "Instructions", 1000),
    }
    if day and start:
        values["scheduled_at"] = datetime.combine(day, start)
        if require_future and values["scheduled_at"] < datetime.now():
            form.error(name("time"), "This time has already passed.")
    return values


def render_interviews(application, form=None, errors=None, status=200, editing=None):
    return render_template("admin/interviews.html", application=application, modes=INTERVIEW_MODES,
                           results=INTERVIEW_RESULTS, form=form or {}, errors=errors or {}, editing=editing,
                           moved=request.args.get("moved") == "1"), status


@bp.route("/applications/<int:app_id>/interviews", methods=["GET", "POST"])
def interviews(app_id):
    application = db.get_or_404(Application, app_id)
    if request.method == "POST":
        form = v.Form(request.form)
        values = read_interview(form)
        if not form.ok:
            return render_interviews(application, request.form, form.errors, 400)
        interview = Interview(application=application, **values)
        db.session.add(interview)
        db.session.commit()
        notify_interview(interview)
        flash(f"{interview.round_name} scheduled and sent to {application.student.name}.", "success")
        return redirect(url_for("admin.interviews", app_id=application.id))
    return render_interviews(application)


@bp.route("/interviews/<int:interview_id>/result", methods=["POST"])
def interview_result(interview_id):
    """Records how a round went. Shared results are sent to the student."""
    interview = db.get_or_404(Interview, interview_id)
    application = interview.application
    form = v.Form(request.form)
    result = form.check("result", v.choice, "result", INTERVIEW_RESULTS)
    score = form.check("score", v.number, "Score", 0, 100, required=False)
    feedback = form.check("feedback", v.long_text, "Remarks", 1000)
    share = bool(request.form.get("share"))
    if share and result == "Pending":
        form.error("result", "Choose a result before sharing it with the student.")
    if not form.ok:
        flash(next(iter(form.errors.values())), "error")
        return redirect(url_for("admin.interviews", app_id=application.id) + f"#round-{interview.id}")
    newly_shared = share and (not interview.result_shared or interview.result != result)
    interview.result, interview.score, interview.feedback = result, score, feedback
    interview.result_shared = share
    interview.result_at = datetime.now()
    db.session.commit()
    if newly_shared:
        notify_interview_result(interview)
        flash(f"Result saved and shared with {application.student.name}.", "success")
    else:
        flash("Result saved." + ("" if share else " It is visible only to the placement cell."), "success")
    return redirect(url_for("admin.interviews", app_id=application.id) + f"#round-{interview.id}")


@bp.route("/interviews/<int:interview_id>/edit", methods=["GET", "POST"])
def edit_interview(interview_id):
    interview = db.get_or_404(Interview, interview_id)
    application = interview.application
    if request.method == "POST":
        form = v.Form(request.form)
        values = read_interview(form)
        if not form.ok:
            return render_interviews(application, request.form, form.errors, 400, editing=interview)
        for key, value in values.items():
            setattr(interview, key, value)
        db.session.commit()
        notify_interview(interview)
        flash("Interview updated. The student has been sent the new details.", "success")
        return redirect(url_for("admin.interviews", app_id=application.id))
    return render_interviews(application, editing=interview)


@bp.route("/interviews/<int:interview_id>/delete", methods=["POST"])
def delete_interview(interview_id):
    interview = db.get_or_404(Interview, interview_id)
    application = interview.application
    if interview.is_upcoming:
        notify_interview(interview, cancelled=True)
    db.session.delete(interview)
    db.session.commit()
    flash("Interview removed.", "success")
    return redirect(url_for("admin.interviews", app_id=application.id))


@bp.route("/drives/<int:drive_id>/schedule", methods=["GET", "POST"])
def bulk_schedule(drive_id):
    """Schedules the same round for several applicants, one after another in time slots."""
    drive = db.get_or_404(Drive, drive_id)
    stage_id = request.args.get("stage", type=int)
    apps = filtered_applicants(drive, stage_id)
    if request.method == "POST":
        form = v.Form(request.form)
        values = read_interview(form)
        gap = form.check("gap", v.whole_number, "Gap between students", 0, 480, required=False, default=0)
        ids = {int(i) for i in request.form.getlist("application_ids") if i.isdigit()}
        chosen = [a for a in drive.applications if a.id in ids]
        if not chosen:
            form.error("application_ids", "Select at least one student.")
        if not form.ok:
            return render_template("admin/bulk_schedule.html", drive=drive, apps=apps, stage_id=stage_id,
                                   modes=INTERVIEW_MODES, form=request.form, errors=form.errors), 400
        start = values.pop("scheduled_at")
        chosen.sort(key=lambda a: (-a.match_score, a.applied_at))
        for i, application in enumerate(chosen):
            interview = Interview(application=application, scheduled_at=start + timedelta(minutes=gap * i), **values)
            db.session.add(interview)
            db.session.flush()
            notify_interview(interview)
        db.session.commit()
        last = start + timedelta(minutes=gap * (len(chosen) - 1))
        flash(f"Scheduled {len(chosen)} interview(s) from {start:%d %b %I:%M %p} to {last:%I:%M %p}. "
              "Students have been notified.", "success")
        return redirect(url_for("admin.applicants", drive_id=drive.id))
    return render_template("admin/bulk_schedule.html", drive=drive, apps=apps, stage_id=stage_id,
                           modes=INTERVIEW_MODES, form={})


@bp.route("/drives/<int:drive_id>/export")
def export_applicants(drive_id):
    drive = db.get_or_404(Drive, drive_id)
    stage_id = request.args.get("stage", type=int)
    extra_fields = ProfileField.active_fields()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Roll No", "Name", "Email", "Phone", "Programme", "Branch", "Batch", "CGPA", "Backlogs"]
        + [f.label for f in extra_fields]
        + ["Match %", "Stage", "Applied On", "Checked In", "Next Interview", "Offered Package (LPA)",
           "Designation", "Joining Date"]
        + [q.label for q in drive.questions]
    )
    for a in filtered_applicants(drive, stage_id):
        s = a.student
        writer.writerow(
            [s.roll_no, s.name, s.email, s.phone or "", s.program or "", s.branch or "", s.batch or "",
             s.cgpa, s.backlogs]
            + [s.field_value(f) for f in extra_fields]
            + [a.match_score, a.stage.name, a.applied_at.strftime("%Y-%m-%d"), "Yes" if a.checked_in else "No",
               a.upcoming_interviews[0].scheduled_at.strftime("%Y-%m-%d %H:%M") if a.upcoming_interviews else "",
               "" if a.offer_package is None else f"{a.offer_package:g}", a.offer_designation or "",
               a.joining_date.isoformat() if a.joining_date else ""]
            + [a.answer_to(q) for q in drive.questions]
        )

    stage = db.session.get(Stage, stage_id) if stage_id else None
    filename = secure_filename(f"{drive.company}_{stage.name if stage else 'all'}_applicants.csv")
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# Students

FILTER_KINDS = ("program", "department", "branch", "batch")


def read_student_filters(args):
    """Filters from the query string. Invalid values are ignored and reported in form.errors."""
    form = v.Form(args)
    filters = {kind: form.check(kind, v.whole_number, kind.title(), 1, 10**9, required=False)
               for kind in FILTER_KINDS}
    filters["q"] = form.check("q", v.text, "Search", 100, required=False) or ""
    filters["section"] = (form.check("section", v.text, "Section", 20, required=False) or "").upper()
    filters["min_cgpa"] = form.check("min_cgpa", v.number, "Minimum CGPA", 0, 10, required=False)
    return filters, form.errors


def filter_students(filters):
    query = User.query.filter_by(role="student").order_by(User.name)
    if filters["q"]:
        like = f"%{filters['q']}%"
        query = query.filter(User.name.ilike(like) | User.email.ilike(like) | User.roll_no.ilike(like))
    for kind in FILTER_KINDS:
        if filters[kind]:
            query = query.filter(getattr(User, f"{kind}_id") == filters[kind])
    if filters["section"]:
        query = query.filter(db.func.upper(User.section_name) == filters["section"])
    if filters["min_cgpa"] is not None:
        query = query.filter(User.cgpa >= filters["min_cgpa"])
    return query.all()


def filter_lists():
    return {kind: Option.choices(kind) for kind in FILTER_KINDS}


@bp.route("/students")
def students():
    filters, errors = read_student_filters(request.args)
    return render_template("admin/students.html", students=filter_students(filters), placed=placed_student_ids(),
                           filters=filters, lists=filter_lists(), errors=errors)


@bp.route("/drives/<int:drive_id>/apply-for-students", methods=["GET", "POST"])
def bulk_apply(drive_id):
    """Lets the placement cell apply on behalf of eligible students, picked with filters."""
    drive = db.get_or_404(Drive, drive_id)
    applied = {a.student_id for a in drive.applications}

    if request.method == "POST":
        ids = {int(i) for i in request.form.getlist("student_ids") if i.isdigit()}
        chosen = [s for s in User.query.filter(User.id.in_(ids), User.role == "student")
                  if s.id not in applied and drive.is_eligible(s)]
        stage = Stage.initial()
        for student in chosen:
            score, matched = match_skills(student.resume_text, drive.skill_list)
            db.session.add(Application(student=student, drive=drive, stage=stage,
                                       match_score=score, matched_skills=", ".join(matched)))
        db.session.commit()
        if chosen:
            notify_applied_on_behalf(chosen, drive)
            flash(f"Applied for {len(chosen)} student(s). They have been notified.", "success")
        else:
            flash("Select at least one eligible student.", "error")
        return redirect(url_for("admin.applicants", drive_id=drive.id))

    filters, errors = read_student_filters(request.args)
    candidates = [s for s in filter_students(filters) if s.id not in applied and drive.is_eligible(s)]
    return render_template("admin/bulk_apply.html", drive=drive, students=candidates,
                           filters=filters, lists=filter_lists(), already=len(applied), errors=errors)


def get_student(student_id):
    student = db.get_or_404(User, student_id)
    if student.is_admin:
        abort(404)
    return student


@bp.route("/students/<int:student_id>")
def student_detail(student_id):
    return render_student(get_student(student_id))


def render_student(student, form=None, errors=None, status=200):
    apps = sorted(student.applications, key=lambda a: a.applied_at, reverse=True)
    return render_template("admin/student_detail.html", student=student, apps=apps,
                           extra_fields=ProfileField.active_fields(), form=form or {},
                           errors=errors or {}), status


@bp.route("/students/<int:student_id>/password", methods=["POST"])
def reset_student_password(student_id):
    student = get_student(student_id)
    form = v.Form(request.form)
    password = form.check("password", v.password)
    if not form.ok:
        return render_student(student, request.form, form.errors, 400)
    student.set_password(password)
    db.session.commit()
    notify([student], "Your password was reset",
           "The placement cell set a new password for your account. Change it after logging in.")
    flash(f"New password set for {student.name}. Share it with them privately.", "success")
    return redirect(url_for("admin.student_detail", student_id=student.id))


@bp.route("/students/<int:student_id>/delete", methods=["POST"])
def delete_student(student_id):
    student = get_student(student_id)
    delete_upload(student.resume)
    delete_upload(student.photo)
    db.session.delete(student)
    db.session.commit()
    flash(f"Student {student.name} removed.", "success")
    return redirect(url_for("admin.students"))


# Analytics

@bp.route("/analytics")
def analytics():
    segments, total = stage_segments()
    drive_rows = sorted(
        ({"drive": d, "apps": len(d.applications),
          "offers": sum(1 for a in d.applications if a.stage.kind == "offer")}
         for d in Drive.query.all()),
        key=lambda r: r["apps"],
        reverse=True,
    )[:8]
    return render_template(
        "admin/analytics.html",
        summary=placement_summary(),
        segments=segments,
        total_apps=total,
        groups=[("Placement by programme", option_rows("program")),
                ("Placement by branch", option_rows("branch")),
                ("Placement by batch", option_rows("batch"))],
        drive_rows=drive_rows,
        max_apps=max((r["apps"] for r in drive_rows), default=1) or 1,
    )


# Enquiries

@bp.route("/enquiries")
def enquiries():
    items = Enquiry.query.order_by(Enquiry.is_read, Enquiry.created_at.desc()).all()
    return render_template("admin/enquiries.html", enquiries=items)


@bp.route("/enquiries/<int:enquiry_id>/read", methods=["POST"])
def toggle_enquiry(enquiry_id):
    enquiry = db.get_or_404(Enquiry, enquiry_id)
    enquiry.is_read = not enquiry.is_read
    db.session.commit()
    return redirect(url_for("admin.enquiries"))


@bp.route("/enquiries/<int:enquiry_id>/delete", methods=["POST"])
def delete_enquiry(enquiry_id):
    db.session.delete(db.get_or_404(Enquiry, enquiry_id))
    db.session.commit()
    flash("Enquiry deleted.", "success")
    return redirect(url_for("admin.enquiries"))


# Profile

@bp.route("/profile", methods=["GET", "POST"])
def profile():
    if request.method == "POST":
        form = v.Form(request.form)
        name = form.check("name", v.person_name, "Name")
        email = form.check("email", v.email)
        phone = form.check("phone", v.contact_phone)
        if email and User.query.filter(User.email == email, User.id != current_user.id).first():
            form.error("email", "This email is already used by another account.")
        if not form.ok:
            return render_template("admin/profile.html", form=request.form, errors=form.errors), 400
        current_user.name, current_user.email, current_user.phone = name, email, phone
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("admin.profile"))
    return render_template("admin/profile.html", form={})
