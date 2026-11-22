"""In-app notifications, also sent by email when email is set up. The text comes from app/emails.py."""
from datetime import date

from flask import url_for

from . import emails
from .extensions import db
from .mailer import send_mail
from .models import Notification, User
from .settings import site


def full_url(path):
    return url_for("main.index", _external=True).rstrip("/") + path if path else ""


def notify(users, title, message, link=""):
    """Plain notification without a template (used for messages to admins and short alerts)."""
    users = list(users)
    for user in users:
        db.session.add(Notification(user=user, title=title, message=message, link=link))
    db.session.commit()
    body = f"{message}\n\n{full_url(link)}\n\n{site()['cell_name']}, {site()['institution']}".strip()
    send_mail([u.email for u in users], title, body, html=emails.html_email(title, message, full_url(link)))
    return len(users)


def send_event(users, key, values, link=""):
    """Notifies each user with the template `key`, filled in for that user."""
    users = list(users)
    base = {"institution": site()["institution"], "cell_name": site()["cell_name"], "link": full_url(link)}
    for user in users:
        subject, body = emails.render(key, {**base, **values, "student_name": user.name})
        db.session.add(Notification(user=user, title=subject, message=body, link=link))
        send_mail([user.email], subject, body, html=emails.html_email(subject, body, base["link"]))
    db.session.commit()
    return len(users)


def drive_values(drive):
    return {
        "company": drive.company,
        "role": drive.role,
        "package": drive.package_label,
        "location": drive.location or "To be announced",
        "deadline": f"{drive.deadline:%d %b %Y}",
        "drive_date": f"{drive.drive_date:%d %b %Y}",
    }


def drive_link(drive):
    return url_for("student.drive_detail", drive_id=drive.id)


def notify_new_drive(drive):
    """Tells every eligible student about a newly posted drive. Returns how many were notified."""
    if drive.deadline < date.today():
        return 0
    students = [s for s in User.query.filter_by(role="student").all() if drive.is_eligible(s)]
    return send_event(students, "new_drive", drive_values(drive), drive_link(drive))


def notify_stage_change(application):
    stage = application.stage
    send_event([application.student], emails.stage_key(stage),
               {**drive_values(application.drive), "stage": stage.name}, drive_link(application.drive))


def notify_applied_on_behalf(students, drive):
    return send_event(students, "applied_on_behalf", drive_values(drive), drive_link(drive))


def interview_values(interview):
    return {
        **drive_values(interview.application.drive),
        "round": interview.round_name,
        "date": f"{interview.scheduled_at:%A, %d %b %Y}",
        "time": f"{interview.scheduled_at:%I:%M %p}",
        "duration": str(interview.duration),
        "mode": interview.mode,
        "venue": interview.venue,
        "meeting_link": interview.meeting_link,
        "instructions": interview.instructions,
    }


def notify_interview(interview, cancelled=False):
    application = interview.application
    send_event([application.student], "interview_cancelled" if cancelled else "interview_scheduled",
               interview_values(interview), drive_link(application.drive))


def notify_interview_result(interview):
    application = interview.application
    send_event([application.student], "interview_result", {
        **drive_values(application.drive),
        "round": interview.round_name,
        "date": f"{interview.scheduled_at:%d %b %Y}",
        "result": interview.outcome,
        "score": "" if interview.score is None else f"{interview.score:g} / 100",
        "feedback": interview.feedback or "",
    }, drive_link(application.drive))


def notify_offer(application):
    send_event([application.student], "offer", {
        **drive_values(application.drive),
        "offer_package": f"{application.offer_package:g}",
        "designation": application.offer_designation or application.drive.role,
        "offer_location": application.offer_location or "",
        "joining_date": f"{application.joining_date:%d %b %Y}" if application.joining_date else "",
        "notes": application.offer_notes or "",
    }, drive_link(application.drive))


def notify_query_reply(ticket, reply):
    send_event([ticket.student], "query_reply", {"subject": ticket.subject, "reply": reply},
               url_for("helpdesk.ticket", ticket_id=ticket.id))


def notify_admins(title, message, link=""):
    return notify(User.query.filter_by(role="admin").all(), title, message, link)
