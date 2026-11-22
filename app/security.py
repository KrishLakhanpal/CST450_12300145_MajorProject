import hmac
import secrets
from urllib.parse import urlparse

from flask import abort, current_app, request, session


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def check_csrf():
    if request.method != "POST" or not current_app.config["CSRF_ENABLED"]:
        return
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, "Your form session expired. Please go back and try again.")


def is_safe_url(target):
    if not target or target.startswith("//") or "\\" in target:
        return False
    parts = urlparse(target)
    return not parts.scheme and not parts.netloc and target.startswith("/")
