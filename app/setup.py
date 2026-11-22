"""Admin settings: site details, managed lists, application stages, profile fields and team."""
import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import emails
from . import validation as v
from .extensions import db
from .fields import fill_field
from .mailer import mail_settings, save_mail_settings, send_mail, sender_address
from .models import (OPTION_KINDS, PARENT_KIND, STAGE_KINDS, Application, Drive, EmailTemplate, Option, ProfileField,
                     Setting, Stage, User,
                     drive_batches, drive_branches, drive_programs)
from .settings import SITE_FIELDS, save_site

bp = Blueprint("setup", __name__, url_prefix="/admin/settings")


@bp.before_request
@login_required
def require_admin():
    if not current_user.is_admin:
        abort(403)


def first_error(form):
    """Small inline forms (one table row) report their first error as a message."""
    flash(next(iter(form.errors.values())), "error")


# General

def season(value):
    value = v.text(value, "Placement season", 20, required=False)
    if value and not re.fullmatch(r"\d{4}(-\d{2}|-\d{4})?", value):
        raise ValueError("Write the season as a year or range, for example 2026-27.")
    return value


def short_name(value):
    value = v.text(value, "Short name", 6)
    if not re.fullmatch(r"[A-Za-z0-9]+", value):
        raise ValueError("Short name can contain only letters and numbers.")
    return value.upper()


SITE_CHECKS = {
    "institution": (v.text, "Institution name", 150, True, 2),
    "short_name": (short_name,),
    "city": (v.text, "City", 60, False),
    "cell_name": (v.text, "Placement cell name", 100, True, 3),
    "address": (v.long_text, "Address", 300),
    "email": None,
    "phone": (v.contact_phone, "Contact phone"),
    "office_hours": (v.text, "Office hours", 100, False),
    "email_domain": (v.domain_name, "Student email domain"),
    "season": (season,),
}


@bp.route("/", methods=["GET", "POST"])
def general():
    if request.method == "POST":
        form = v.Form(request.form)
        values = {}
        for key, rule in SITE_CHECKS.items():
            if key == "email":
                raw = request.form.get("email", "").strip()
                values[key] = form.check("email", v.email) if raw else ""
            else:
                values[key] = form.check(key, *rule)
        if not form.ok:
            return render_template("setup/general.html", fields=SITE_FIELDS, form=request.form,
                                   errors=form.errors), 400
        save_site(values)
        flash("Settings saved.", "success")
        return redirect(url_for("setup.general"))
    return render_template("setup/general.html", fields=SITE_FIELDS, form={})


# Email (SMTP)

def smtp_host(value):
    value = v.text(value, "SMTP server", 150)
    if not re.fullmatch(r"[A-Za-z0-9.-]+", value) or "." not in value:
        raise ValueError("Enter a valid SMTP server, for example smtp-relay.brevo.com.")
    return value.lower()


def render_email(form=None, errors=None, status=200):
    settings = mail_settings()
    saved = {s.key for s in Setting.query.filter(Setting.key.like("mail_%"))}
    return render_template("setup/email.html", mail=settings, saved_in_portal="mail_server" in saved,
                           form=form or {}, errors=errors or {}), status


@bp.route("/email", methods=["GET", "POST"])
def email_settings():
    if request.method == "POST":
        form = v.Form(request.form)
        current = mail_settings()
        values = {
            "mail_server": form.check("server", smtp_host),
            "mail_port": form.check("port", v.whole_number, "Port", 1, 65535),
            "mail_use_tls": "1" if request.form.get("use_tls") else "0",
            "mail_username": form.check("username", v.text, "SMTP login", 150, required=False),
            "mail_sender": form.check("sender", sender_address),
        }
        new_password = request.form.get("password", "").strip()
        if len(new_password) > 200:
            form.error("password", "SMTP key must be at most 200 characters.")
        elif new_password:
            values["mail_password"] = new_password
        elif values["mail_username"] and not current["password"]:
            form.error("password", "SMTP key or password is required.")
        if not form.ok:
            return render_email(request.form, form.errors, 400)
        save_mail_settings(values)
        flash("Email settings saved. Send a test email to check them.", "success")
        return redirect(url_for("setup.email_settings"))
    return render_email()


@bp.route("/email/test", methods=["POST"])
def test_email():
    form = v.Form(request.form)
    to = form.check("test_to", v.email)
    if not form.ok:
        return render_email(request.form, form.errors, 400)
    text = ("This is a test email from the placement portal.\n\nIf you can read this, email sending works and "
            "students will receive notifications, interview schedules and offers.")
    error = send_mail([to], "Test email from the placement portal", text, wait=True,
                      html=emails.html_email("Email is working", text, url_for("main.index", _external=True)))
    if error:
        flash(f"The test email could not be sent: {error}", "error")
    else:
        flash(f"Test email sent to {to}. Check the inbox and the spam folder.", "success")
    return redirect(url_for("setup.email_settings"))


@bp.route("/email/disable", methods=["POST"])
def disable_email():
    save_mail_settings({"mail_server": "", "mail_password": ""})
    flash("Email sending turned off. Messages will only appear inside the portal.", "success")
    return redirect(url_for("setup.email_settings"))


# Email templates

@bp.route("/templates")
def email_templates():
    customised = {t.key for t in EmailTemplate.query.all()}
    return render_template("setup/templates.html", templates=emails.all_templates(), customised=customised)


@bp.route("/templates/<key>", methods=["GET", "POST"])
def edit_template(key):
    item = emails.find_template(key)
    if not item:
        abort(404)
    _, title, help_text, placeholders, default_subject, default_body = item
    subject, body = emails.get_text(key)
    if request.method == "POST":
        form = v.Form(request.form)
        new_subject = form.check("subject", v.text, "Subject", 150, min_len=3)
        new_body = form.check("body", v.long_text, "Message", 5000, required=True, min_len=10)
        for field, text in (("subject", new_subject), ("body", new_body)):
            unknown = emails.unknown_placeholders(text or "", placeholders)
            if unknown:
                form.error(field, "Unknown placeholder: " + ", ".join("{" + u + "}" for u in unknown)
                           + ". Use only the ones listed on this page.")
        if not form.ok:
            return render_template("setup/template_form.html", key=key, title=title, help_text=help_text,
                                   placeholders=placeholders, subject=subject, body=body, form=request.form,
                                   errors=form.errors), 400
        row = db.session.get(EmailTemplate, key) or EmailTemplate(key=key)
        row.subject, row.body = new_subject, new_body
        db.session.add(row)
        db.session.commit()
        flash(f"Template \"{title}\" saved.", "success")
        return redirect(url_for("setup.email_templates"))
    return render_template("setup/template_form.html", key=key, title=title, help_text=help_text,
                           placeholders=placeholders, subject=subject, body=body, form={})


@bp.route("/templates/<key>/reset", methods=["POST"])
def reset_template(key):
    row = db.session.get(EmailTemplate, key)
    if row:
        db.session.delete(row)
        db.session.commit()
    flash("Template reset to the default text.", "success")
    return redirect(url_for("setup.email_templates"))


@bp.route("/templates/<key>/preview", methods=["GET", "POST"])
def preview_template(key):
    """The designed email filled with sample data. POST previews unsaved text from the edit form."""
    if not emails.find_template(key):
        abort(404)
    if request.method == "POST":
        subject = request.form.get("subject", "")[:150] or "(no subject)"
        body = request.form.get("body", "")[:5000]
        _, _, html = emails.preview(key, subject, body)
    else:
        _, _, html = emails.preview(key)
    return html


# Lists (programmes, departments, branches, batches, job types)

def option_usage(option):
    if option.kind == "job_type":
        return Drive.query.filter_by(job_type_id=option.id).count()
    column = {"program": User.program_id, "department": User.department_id, "branch": User.branch_id,
              "batch": User.batch_id}[option.kind]
    users = User.query.filter(column == option.id).count()
    table = {"program": drive_programs, "branch": drive_branches, "batch": drive_batches}.get(option.kind)
    drives = db.session.query(table).filter(table.c.option_id == option.id).count() if table is not None else 0
    return users + drives


def get_option(option_id):
    return db.get_or_404(Option, option_id)


def option_name(value, kind, exclude_id=None):
    label = OPTION_KINDS[kind][1]
    value = v.text(value, label, 100)
    if kind == "batch" and not re.fullmatch(r"\d{4}(-\d{4})?", value):
        raise ValueError("Batch must be a year such as 2026, or a range such as 2022-2026.")
    clash = Option.query.filter(Option.kind == kind, db.func.lower(Option.name) == value.lower())
    if exclude_id:
        clash = clash.filter(Option.id != exclude_id)
    if clash.first():
        raise ValueError(f"{value} is already in the list.")
    return value


def render_lists(kind, form=None, errors=None, status=200):
    options = Option.query.filter_by(kind=kind).order_by(Option.position, Option.name).all()
    usage = {o.id: option_usage(o) for o in options}
    parent_kind = PARENT_KIND.get(kind)
    parents = Option.choices(parent_kind) if parent_kind else []
    return render_template("setup/lists.html", kind=kind, options=options, usage=usage, parent_kind=parent_kind,
                           parents=parents, form=form or {}, errors=errors or {}), status


def read_parents(form, kind, current=()):
    """The departments of a branch. Empty means it is offered with every department."""
    parent_kind = PARENT_KIND.get(kind)
    if not parent_kind:
        return []
    return form.check_list("parents", v.options, parent_kind, OPTION_KINDS[parent_kind][0], current)


@bp.route("/lists/<kind>", methods=["GET", "POST"])
def lists(kind):
    if kind not in OPTION_KINDS:
        abort(404)
    if request.method == "POST":
        form = v.Form(request.form)
        name = form.check("name", option_name, kind)
        parents = read_parents(form, kind)
        if not form.ok:
            return render_lists(kind, request.form, form.errors, 400)
        db.session.add(Option(kind=kind, name=name, position=Option.query.filter_by(kind=kind).count(),
                              parents=parents))
        db.session.commit()
        flash(f"{name} added.", "success")
        return redirect(url_for("setup.lists", kind=kind))
    return render_lists(kind)


@bp.route("/lists/option/<int:option_id>", methods=["POST"])
def update_option(option_id):
    option = get_option(option_id)
    form = v.Form(request.form)
    name = form.check("name", option_name, option.kind, option.id)
    position = form.check("position", v.whole_number, "Order", 0, 999, required=False, default=0)
    if form.ok:
        option.name, option.position = name, position
        db.session.commit()
        flash("Saved.", "success")
    else:
        first_error(form)
    return redirect(url_for("setup.lists", kind=option.kind))


@bp.route("/lists/option/<int:option_id>/links", methods=["GET", "POST"])
def option_links(option_id):
    """Choose which departments a branch belongs to."""
    option = get_option(option_id)
    parent_kind = PARENT_KIND.get(option.kind)
    if not parent_kind:
        abort(404)
    if request.method == "POST":
        form = v.Form(request.form)
        parents = read_parents(form, option.kind, option.parents)
        if form.ok:
            option.parents = parents
            db.session.commit()
            names = ", ".join(p.name for p in parents) or "everyone"
            flash(f"{option.name} is now linked to {names}.", "success")
            return redirect(url_for("setup.lists", kind=option.kind))
        return render_template("setup/option_links.html", option=option, parent_kind=parent_kind,
                               parents=Option.choices(parent_kind), form=request.form, errors=form.errors), 400
    return render_template("setup/option_links.html", option=option, parent_kind=parent_kind,
                           parents=Option.choices(parent_kind), form={})


@bp.route("/lists/option/<int:option_id>/toggle", methods=["POST"])
def toggle_option(option_id):
    option = get_option(option_id)
    option.active = not option.active
    db.session.commit()
    flash(f"{option.name} {'shown' if option.active else 'hidden'} in forms.", "success")
    return redirect(url_for("setup.lists", kind=option.kind))


@bp.route("/lists/option/<int:option_id>/delete", methods=["POST"])
def delete_option(option_id):
    option = get_option(option_id)
    if option_usage(option):
        flash(f"{option.name} is in use. Hide it instead of deleting it.", "error")
    else:
        db.session.delete(option)
        db.session.commit()
        flash(f"{option.name} deleted.", "success")
    return redirect(url_for("setup.lists", kind=option.kind))


# Application stages

def stage_name(value, exclude_id=None):
    value = v.text(value, "Stage name", 40, min_len=2)
    clash = Stage.query.filter(db.func.lower(Stage.name) == value.lower())
    if exclude_id:
        clash = clash.filter(Stage.id != exclude_id)
    if clash.first():
        raise ValueError(f"A stage called {value} already exists.")
    return value


def read_stage(form, stage=None):
    return {
        "name": form.check("name", stage_name, stage.id if stage else None),
        "color": form.check("color", v.hex_color),
        "kind": form.check("kind", v.choice, "stage type", list(STAGE_KINDS)),
        "position": form.check("position", v.whole_number, "Order", 0, 999, required=False, default=0),
        "checkin": bool(form.data.get("checkin")),
        "schedule": bool(form.data.get("schedule")),
    }


def has_open_stage(excluding=None):
    query = Stage.query.filter_by(kind="open")
    if excluding:
        query = query.filter(Stage.id != excluding.id)
    return query.first() is not None


def render_stages(form=None, errors=None, status=200):
    usage = dict(db.session.query(Application.stage_id, db.func.count()).group_by(Application.stage_id).all())
    return render_template("setup/stages.html", stages=Stage.ordered(), usage=usage,
                           form=form or {}, errors=errors or {}), status


@bp.route("/stages", methods=["GET", "POST"])
def stages():
    if request.method == "POST":
        form = v.Form(request.form)
        values = read_stage(form)
        if not form.ok:
            return render_stages(request.form, form.errors, 400)
        db.session.add(Stage(**values))
        db.session.commit()
        flash(f"Stage {values['name']} added.", "success")
        return redirect(url_for("setup.stages"))
    return render_stages()


@bp.route("/stages/<int:stage_id>", methods=["POST"])
def update_stage(stage_id):
    stage = db.get_or_404(Stage, stage_id)
    form = v.Form(request.form)
    values = read_stage(form, stage)
    if form.ok and values["kind"] != "open" and stage.kind == "open" and not has_open_stage(excluding=stage):
        form.error("kind", "At least one stage must be 'In progress'. New applications start there.")
    if form.ok:
        for key, value in values.items():
            setattr(stage, key, value)
        db.session.commit()
        flash("Stage saved.", "success")
    else:
        first_error(form)
    return redirect(url_for("setup.stages"))


@bp.route("/stages/<int:stage_id>/delete", methods=["POST"])
def delete_stage(stage_id):
    stage = db.get_or_404(Stage, stage_id)
    if stage.applications:
        flash(f"{stage.name} has applications. Move them to another stage first.", "error")
    elif stage.kind == "open" and not has_open_stage(excluding=stage):
        flash("At least one 'In progress' stage is required.", "error")
    else:
        db.session.delete(stage)
        db.session.commit()
        flash(f"Stage {stage.name} deleted.", "success")
    return redirect(url_for("setup.stages"))


# Profile fields

@bp.route("/fields")
def fields():
    items = ProfileField.query.order_by(ProfileField.position, ProfileField.id).all()
    return render_template("setup/fields.html", fields=items)


@bp.route("/fields/new", methods=["GET", "POST"])
@bp.route("/fields/<int:field_id>", methods=["GET", "POST"])
def edit_field(field_id=None):
    field = db.get_or_404(ProfileField, field_id) if field_id else ProfileField(position=ProfileField.query.count())
    back = url_for("setup.fields")
    if request.method == "POST":
        form = v.Form(request.form)
        with db.session.no_autoflush:
            saved = fill_field(field, form)
        if not saved:
            db.session.rollback()
            return render_template("setup/field_form.html", field=field, form=request.form, errors=form.errors,
                                   title="Profile field", back=back), 400
        db.session.add(field)
        db.session.commit()
        flash(f"Field {field.label} saved.", "success")
        return redirect(back)
    return render_template("setup/field_form.html", field=field, form={}, title="Profile field", back=back)


@bp.route("/fields/<int:field_id>/toggle", methods=["POST"])
def toggle_field(field_id):
    field = db.get_or_404(ProfileField, field_id)
    field.active = not field.active
    db.session.commit()
    return redirect(url_for("setup.fields"))


@bp.route("/fields/<int:field_id>/delete", methods=["POST"])
def delete_field(field_id):
    field = db.get_or_404(ProfileField, field_id)
    db.session.delete(field)
    db.session.commit()
    flash(f"Field {field.label} and its answers deleted.", "success")
    return redirect(url_for("setup.fields"))


# Team

def render_team(form=None, errors=None, status=200):
    admins = User.query.filter_by(role="admin").order_by(User.name).all()
    return render_template("setup/team.html", admins=admins, form=form or {}, errors=errors or {}), status


@bp.route("/team", methods=["GET", "POST"])
def team():
    if request.method == "POST":
        form = v.Form(request.form)
        name = form.check("name", v.person_name, "Name")
        email = form.check("email", v.email)
        password = form.check("password", v.password)
        form.check("confirm_password", v.matches, request.form.get("password"))
        if email and User.query.filter_by(email=email).first():
            form.error("email", "An account with this email already exists.")
        if not form.ok:
            return render_team(request.form, form.errors, 400)
        member = User(name=name, email=email, role="admin")
        member.set_password(password)
        db.session.add(member)
        db.session.commit()
        flash(f"{name} can now log in as an admin.", "success")
        return redirect(url_for("setup.team"))
    return render_team()


@bp.route("/team/<int:user_id>/delete", methods=["POST"])
def remove_admin(user_id):
    member = db.get_or_404(User, user_id)
    if not member.is_admin:
        abort(404)
    if member.id == current_user.id:
        flash("You cannot remove your own account.", "error")
    else:
        db.session.delete(member)
        db.session.commit()
        flash(f"{member.name} removed from the team.", "success")
    return redirect(url_for("setup.team"))
