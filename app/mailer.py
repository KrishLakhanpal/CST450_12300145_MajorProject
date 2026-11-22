"""Sends email through SMTP.

The SMTP details are entered by the admin under Settings > Email and saved in the database. Environment
variables (MAIL_SERVER and friends) are used only when nothing is saved there. Without a server, messages
are printed in the server console so everything can still be tested locally.
"""
import smtplib
import threading
from email.message import EmailMessage
from email.utils import parseaddr

from flask import current_app

from .extensions import db
from .models import Setting

MAIL_KEYS = ["mail_server", "mail_port", "mail_use_tls", "mail_username", "mail_password", "mail_sender"]


def mail_settings():
    """Current SMTP settings: saved in the portal first, environment variables as a fallback."""
    saved = {s.key: s.value for s in Setting.query.filter(Setting.key.in_(MAIL_KEYS))}
    config = current_app.config
    if saved.get("mail_server"):
        return {
            "server": saved["mail_server"],
            "port": int(saved.get("mail_port") or 587),
            "use_tls": saved.get("mail_use_tls", "1") == "1",
            "username": saved.get("mail_username", ""),
            "password": saved.get("mail_password", ""),
            "sender": saved.get("mail_sender", ""),
        }
    return {
        "server": config.get("MAIL_SERVER", ""),
        "port": config.get("MAIL_PORT", 587),
        "use_tls": config.get("MAIL_USE_TLS", True),
        "username": config.get("MAIL_USERNAME", ""),
        "password": config.get("MAIL_PASSWORD", ""),
        "sender": config.get("MAIL_SENDER", ""),
    }


def save_mail_settings(values):
    for key in MAIL_KEYS:
        if key in values:
            row = db.session.get(Setting, key) or Setting(key=key)
            row.value = str(values[key])
            db.session.add(row)
    db.session.commit()


def mail_enabled():
    return bool(mail_settings()["server"])


def _send(settings, messages):
    """Sends the messages. Returns None on success or the error text."""
    try:
        with smtplib.SMTP(settings["server"], settings["port"], timeout=20) as smtp:
            if settings["use_tls"]:
                smtp.starttls()
            if settings["username"]:
                smtp.login(settings["username"], settings["password"])
            for message in messages:
                smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as e:
        print(f"[mail] could not send {len(messages)} message(s): {e}", flush=True)
        return str(e) or e.__class__.__name__
    return None


def send_mail(recipients, subject, body, wait=False, html=None):
    """recipients: list of email addresses. body is the plain text version, html the designed version.
    Sends in a background thread unless wait=True; with wait=True returns None on success or the error text."""
    recipients = [r for r in recipients if r]
    if not recipients or current_app.config.get("TESTING"):
        return None
    settings = mail_settings()
    if not settings["server"]:
        print(f"\n[email not configured] To: {', '.join(recipients)}\nSubject: {subject}\n{body}\n", flush=True)
        return "Email is not configured."
    sender = settings["sender"] or settings["username"]
    messages = []
    for address in recipients:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = address
        message.set_content(body)
        if html:
            message.add_alternative(html, subtype="html")
        messages.append(message)
    if wait:
        return _send(settings, messages)
    threading.Thread(target=_send, args=(settings, messages), daemon=True).start()
    return None


def sender_address(value):
    """Validates 'Name <email>' or a plain email for the From field."""
    from . import validation as v

    value = " ".join((value or "").split())
    if not value:
        raise ValueError("Sender is required.")
    name, address = parseaddr(value)
    v.email(address)
    if len(value) > 150:
        raise ValueError("Sender must be at most 150 characters.")
    return f"{name} <{address.lower()}>" if name else address.lower()
