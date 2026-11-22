"""Help desk: students raise queries, the placement cell replies. Not a live chat, each query is a thread."""
from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import validation as v
from .extensions import db
from .models import TICKET_CATEGORIES, TICKET_STATUSES, Drive, Enquiry, Ticket, TicketMessage
from .notify import notify_admins, notify_query_reply

bp = Blueprint("helpdesk", __name__)


@bp.before_request
@login_required
def require_login():
    pass


@bp.app_context_processor
def helpdesk_counts():
    if not current_user.is_authenticated:
        return {}
    if current_user.is_admin:
        return {"open_queries": Ticket.query.filter_by(status="Open").count()}
    return {"answered_queries": Ticket.query.filter_by(student_id=current_user.id, status="Answered").count()}


def get_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)
    if not current_user.is_admin and ticket.student_id != current_user.id:
        abort(404)
    return ticket


def related_drives():
    """Drives a student can mention in a query: the ones they applied to, then the open ones."""
    applied = [a.drive for a in current_user.applications]
    others = [d for d in Drive.query.order_by(Drive.deadline.desc()).all() if d not in applied and d.is_open]
    return applied + others


# Student side

def render_help(form=None, errors=None, status=200):
    tickets = Ticket.query.filter_by(student_id=current_user.id).order_by(Ticket.updated_at.desc()).all()
    return render_template("helpdesk/student_list.html", tickets=tickets, categories=TICKET_CATEGORIES,
                           drives=related_drives(), form=form or {}, errors=errors or {}), status


@bp.route("/help", methods=["GET", "POST"])
def student_help():
    if current_user.is_admin:
        return redirect(url_for("helpdesk.inbox"))
    if request.method == "POST":
        form = v.Form(request.form)
        subject = form.check("subject", v.text, "Subject", 150, min_len=5)
        category = form.check("category", v.choice, "category", TICKET_CATEGORIES)
        message = form.check("message", v.long_text, "Message", 3000, required=True, min_len=10)
        drive = None
        drive_id = request.form.get("drive_id", "")
        if drive_id:
            drive = next((d for d in related_drives() if str(d.id) == drive_id), None)
            if not drive:
                form.error("drive_id", "Choose a valid drive.")
        if not form.ok:
            return render_help(request.form, form.errors, 400)
        ticket = Ticket(student=current_user, subject=subject, category=category, drive=drive)
        ticket.messages.append(TicketMessage(author=current_user, body=message))
        db.session.add(ticket)
        db.session.commit()
        notify_admins(f"New query: {subject}", f"{current_user.name} ({current_user.roll_no}) asked: {message[:300]}",
                      url_for("helpdesk.ticket", ticket_id=ticket.id))
        flash("Your query has been sent. You will get a notification when the placement cell replies.", "success")
        return redirect(url_for("helpdesk.ticket", ticket_id=ticket.id))
    return render_help()


# Shared thread page

def render_ticket(ticket, form=None, errors=None, status=200):
    return render_template("helpdesk/ticket.html", ticket=ticket, form=form or {}, errors=errors or {}), status


@bp.route("/help/<int:ticket_id>")
def ticket(ticket_id):
    return render_ticket(get_ticket(ticket_id))


@bp.route("/help/<int:ticket_id>/reply", methods=["POST"])
def reply(ticket_id):
    ticket = get_ticket(ticket_id)
    if ticket.status == "Closed" and not current_user.is_admin:
        flash("This query is closed. Raise a new query if you need more help.", "error")
        return redirect(url_for("helpdesk.ticket", ticket_id=ticket.id))
    form = v.Form(request.form)
    body = form.check("body", v.long_text, "Reply", 3000, required=True, min_len=2)
    if not form.ok:
        return render_ticket(ticket, request.form, form.errors, 400)
    ticket.messages.append(TicketMessage(author=current_user, body=body))
    ticket.updated_at = datetime.now()
    ticket.status = "Answered" if current_user.is_admin else "Open"
    db.session.commit()
    if current_user.is_admin:
        notify_query_reply(ticket, body)
        flash("Reply sent. The student has been notified.", "success")
    else:
        notify_admins(f"New reply: {ticket.subject}", f"{current_user.name} replied: {body[:300]}",
                      url_for("helpdesk.ticket", ticket_id=ticket.id))
        flash("Reply sent.", "success")
    return redirect(url_for("helpdesk.ticket", ticket_id=ticket.id) + "#latest")


@bp.route("/help/<int:ticket_id>/status", methods=["POST"])
def set_status(ticket_id):
    ticket = get_ticket(ticket_id)
    status = request.form.get("status")
    allowed = TICKET_STATUSES if current_user.is_admin else ["Closed"]
    if status not in allowed:
        abort(400)
    ticket.status = status
    ticket.updated_at = datetime.now()
    db.session.commit()
    flash("Query closed." if status == "Closed" else f"Query marked as {status}.", "success")
    return redirect(url_for("helpdesk.ticket", ticket_id=ticket.id))


# Admin inbox

@bp.route("/admin/inbox")
def inbox():
    if not current_user.is_admin:
        abort(403)
    status = request.args.get("status", "Open")
    query = Ticket.query.order_by(Ticket.updated_at.desc())
    if status in TICKET_STATUSES:
        query = query.filter_by(status=status)
    counts = {s: Ticket.query.filter_by(status=s).count() for s in TICKET_STATUSES}
    return render_template("helpdesk/inbox.html", tickets=query.all(), status=status, counts=counts,
                           unread_enquiries=Enquiry.query.filter_by(is_read=False).count())
