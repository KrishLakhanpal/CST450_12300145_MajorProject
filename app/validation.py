"""Validation used by every form.

Each check takes the submitted value and returns the cleaned value or raises ValueError with a message
for the user. Form collects these errors per field so the page can show all of them next to the inputs.
"""
import math
import re
from datetime import date, datetime
from urllib.parse import urlparse

PASSWORD_RULES = "At least 8 characters with an uppercase letter, a lowercase letter and a number."
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
NAME_PATTERN = re.compile(r"[^\W\d_]+([ .'-]+[^\W\d_]+)*\.?")
DOMAIN_PATTERN = re.compile(r"([A-Za-z0-9-]+\.)+[A-Za-z]{2,}")


class Form:
    def __init__(self, data):
        self.data = data
        self.errors = {}

    def check(self, name, check, *args, **kwargs):
        """Runs check on the submitted value of `name`; on failure records the error and returns None."""
        try:
            return check(self.data.get(name), *args, **kwargs)
        except ValueError as e:
            self.errors.setdefault(name, str(e))
            return None

    def check_list(self, name, check, *args):
        try:
            return check(self.data.getlist(name), *args)
        except ValueError as e:
            self.errors.setdefault(name, str(e))
            return []

    def error(self, name, message):
        self.errors.setdefault(name, message)

    @property
    def ok(self):
        return not self.errors


# Text

def text(value, label, max_len=100, required=True, min_len=1):
    value = " ".join((value or "").split())
    if not value:
        if required:
            raise ValueError(f"{label} is required.")
        return ""
    if len(value) < min_len:
        raise ValueError(f"{label} must be at least {min_len} characters.")
    if len(value) > max_len:
        raise ValueError(f"{label} must be at most {max_len} characters.")
    return value


def long_text(value, label, max_len=2000, required=False, min_len=1):
    """Like text, but keeps line breaks."""
    value = (value or "").strip()
    if not value:
        if required:
            raise ValueError(f"{label} is required.")
        return ""
    if len(value) < min_len:
        raise ValueError(f"{label} must be at least {min_len} characters.")
    if len(value) > max_len:
        raise ValueError(f"{label} must be at most {max_len} characters.")
    return value


def person_name(value, label="Full name"):
    value = text(value, label, max_len=100, min_len=2)
    if not NAME_PATTERN.fullmatch(value):
        raise ValueError(f"{label} can contain only letters, spaces, dots, hyphens and apostrophes.")
    return value


def roll_number(value):
    value = text(value, "Roll number", max_len=30, min_len=3).upper()
    if not re.fullmatch(r"[A-Z0-9/-]+", value):
        raise ValueError("Roll number can contain only letters, numbers, / and -.")
    return value


def section_name(value):
    value = text(value, "Section", 20).upper()
    if not re.fullmatch(r"[A-Z0-9]+([ -][A-Z0-9]+)*", value):
        raise ValueError("Section can contain only letters, numbers, spaces and hyphens, for example A, B2 or CSE-1.")
    return value


def email(value, domain=""):
    value = (value or "").strip().lower()
    if not value:
        raise ValueError("Email is required.")
    if len(value) > 120 or not EMAIL_PATTERN.fullmatch(value) or ".." in value:
        raise ValueError("Enter a valid email address, for example name@example.com.")
    domain = (domain or "").strip().lower().lstrip("@")
    if domain and not value.endswith("@" + domain):
        raise ValueError(f"Use your official email address ending in @{domain}.")
    return value


def password(value):
    value = value or ""
    if not value:
        raise ValueError("Password is required.")
    if len(value) > 128:
        raise ValueError("Password must be at most 128 characters.")
    if (len(value) < 8 or not re.search(r"[A-Z]", value)
            or not re.search(r"[a-z]", value) or not re.search(r"\d", value)):
        raise ValueError("Password must have " + PASSWORD_RULES[0].lower() + PASSWORD_RULES[1:])
    return value


def matches(value, other, message="Passwords do not match."):
    if not value:
        raise ValueError("Please confirm the password.")
    if value != other:
        raise ValueError(message)
    return value


def mobile(value, required=True):
    """Indian mobile number: 10 digits, optionally written with +91, spaces or dashes."""
    raw = (value or "").strip()
    if not raw:
        if required:
            raise ValueError("Mobile number is required.")
        return ""
    digits = re.sub(r"[\s-]", "", raw)
    if digits.startswith("+91"):
        digits = digits[3:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Enter a valid 10 digit mobile number.")
    return digits


def contact_phone(value, label="Phone"):
    """Optional office or mobile number: 7 to 15 digits, with +, spaces, dashes or brackets."""
    value = (value or "").strip()
    if not value:
        return ""
    if not re.fullmatch(r"\+?[\d\s()-]+", value) or not 7 <= len(re.sub(r"\D", "", value)) <= 15:
        raise ValueError(f"Enter a valid {label.lower()}.")
    return value


def url(value, label, site=None, required=False):
    value = (value or "").strip()
    if not value:
        if required:
            raise ValueError(f"{label} is required.")
        return ""
    if len(value) > 200:
        raise ValueError(f"{label} must be at most 200 characters.")
    parts = urlparse(value)
    if parts.scheme not in ("http", "https") or not DOMAIN_PATTERN.fullmatch(parts.hostname or ""):
        raise ValueError(f"Enter a full link for {label}, starting with https://")
    host = parts.hostname.lower()
    if site and not (host == site or host.endswith("." + site)):
        raise ValueError(f"{label} must be a {site} link.")
    return value


def domain_name(value, label="Domain"):
    value = (value or "").strip().lower().lstrip("@")
    if value and (len(value) > 100 or not DOMAIN_PATTERN.fullmatch(value)):
        raise ValueError(f"Enter a valid {label.lower()}, for example davuniversity.in.")
    return value


def hex_color(value):
    value = (value or "").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Choose a valid colour.")
    return value.lower()


# Numbers and dates

def number(value, label, low, high, required=True, default=None):
    raw = (value or "").strip() if isinstance(value, str) else value
    if raw in ("", None):
        if required:
            raise ValueError(f"{label} is required.")
        return default
    try:
        result = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.")
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f"{label} must be between {low:g} and {high:g}.")
    return result


def whole_number(value, label, low, high, required=True, default=None):
    raw = (value or "").strip() if isinstance(value, str) else value
    if raw in ("", None):
        if required:
            raise ValueError(f"{label} is required.")
        return default
    try:
        result = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a whole number.")
    if not low <= result <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return result


def a_date(value, label, required=True, not_before=None):
    raw = (value or "").strip()
    if not raw:
        if required:
            raise ValueError(f"{label} is required.")
        return None
    try:
        result = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{label} is not a valid date.")
    if not_before and result < not_before:
        raise ValueError(f"{label} cannot be before {not_before:%d %b %Y}.")
    if result.year > date.today().year + 10:
        raise ValueError(f"{label} is too far in the future.")
    return result


def choice(value, label, choices):
    if value not in choices:
        raise ValueError(f"Choose a valid {label.lower()}.")
    return value


def tag_list(value, label, max_items=30, max_len=50):
    """Comma separated values such as skills, cleaned and without duplicates."""
    items = []
    for item in (value or "").split(","):
        item = " ".join(item.split())
        if item and item.lower() not in (i.lower() for i in items):
            if len(item) > max_len:
                raise ValueError(f"Each entry in {label} must be at most {max_len} characters.")
            items.append(item)
    if len(items) > max_items:
        raise ValueError(f"{label} can have at most {max_items} entries.")
    return ", ".join(items)


def line_list(value, label, max_items=50, max_len=100):
    """One value per line, used for dropdown options."""
    items = []
    for line in (value or "").splitlines():
        line = " ".join(line.split())
        if line and line not in items:
            if len(line) > max_len:
                raise ValueError(f"Each option must be at most {max_len} characters.")
            items.append(line)
    if len(items) > max_items:
        raise ValueError(f"{label} can have at most {max_items} options.")
    return items


# Managed lists

def option(value, kind, label, current=None):
    """An Option of the given list, chosen by id. Required whenever the list has entries."""
    from .models import Option

    choices = Option.choices(kind, current)
    if not choices:
        return None
    if not value:
        raise ValueError(f"{label} is required.")
    chosen = next((o for o in choices if str(o.id) == str(value)), None)
    if not chosen:
        raise ValueError(f"Choose a valid {label.lower()}.")
    return chosen


def options(values, kind, label, current=()):
    """Several options of one list. Empty means no restriction."""
    from .models import Option

    allowed = {o.id: o for o in Option.choices(kind)}
    allowed.update({o.id: o for o in current})
    chosen = []
    for v in values:
        if not str(v).isdigit() or int(v) not in allowed:
            raise ValueError(f"Choose valid {label.lower()}.")
        chosen.append(allowed[int(v)])
    return chosen
