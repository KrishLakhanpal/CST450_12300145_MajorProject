from datetime import date

from flask import g

from .extensions import db
from .models import Option, ProfileField, Setting, Stage

SITE_FIELDS = [
    ("institution", "Institution name", "DAV University"),
    ("short_name", "Short name (logo)", "DAV"),
    ("city", "City", "Jalandhar"),
    ("cell_name", "Placement cell name", "Training & Placement Cell"),
    ("address", "Address", "DAV University, Jalandhar, Punjab 144012"),
    ("email", "Contact email", ""),
    ("phone", "Contact phone", ""),
    ("office_hours", "Office hours", "Monday to Friday, 9:00 AM to 5:00 PM"),
    ("email_domain", "Student email domain (optional, e.g. davuniversity.in)", ""),
    ("season", "Placement season", f"{date.today().year}-{str(date.today().year + 1)[2:]}"),
]

DEFAULT_OPTIONS = {
    "program": ["B.Tech", "M.Tech", "BCA", "MCA", "BBA", "MBA", "B.Sc", "M.Sc", "B.Com"],
    "department": ["Computer Science & Engineering", "Electronics & Communication", "Electrical Engineering",
                   "Mechanical Engineering", "Civil Engineering", "Computer Applications", "Management",
                   "Commerce", "Sciences"],
    "branch": ["CSE", "CSE (AI & ML)", "IT", "ECE", "EE", "ME", "CE", "Management", "Commerce", "Sciences"],
    "batch": [str(date.today().year + i) for i in range(0, 3)],
    "job_type": ["Full-time", "Internship", "Internship + PPO", "Contract"],
}

DEFAULT_STAGES = [
    ("Applied", "#3b74c4", "open", False),
    ("Shortlisted", "#e0a526", "open", True),
    ("Interview", "#7c52c4", "open", True),  # also asks to schedule interviews, see upgrade_stages
    ("Selected", "#1f9d63", "offer", False),
    ("Rejected", "#d4503f", "rejected", False),
]

DEFAULT_PROFILE_FIELDS = [
    ("10th percentage", "number", False),
    ("12th / Diploma percentage", "number", False),
]


def site():
    """Site details from the database, falling back to the defaults. Cached per request."""
    if "site" not in g:
        saved = {s.key: s.value for s in Setting.query.all()}
        g.site = {key: saved.get(key, default) for key, _, default in SITE_FIELDS}
    return g.site


def save_site(values):
    for key, _, _ in SITE_FIELDS:
        row = db.session.get(Setting, key) or Setting(key=key)
        row.value = values.get(key, "").strip()
        db.session.add(row)
    db.session.commit()
    g.pop("site", None)


def load_defaults():
    """Fills each list, the stages and the profile fields once. Every part is filled only the first time,
    so entries the admin deletes later do not come back."""
    for kind, names in DEFAULT_OPTIONS.items():
        flag = f"defaults_{kind}"
        if db.session.get(Setting, flag):
            continue
        if not Option.query.filter_by(kind=kind).first():
            db.session.add_all(Option(kind=kind, name=n, position=i) for i, n in enumerate(names))
        db.session.add(Setting(key=flag, value="1"))
    if not db.session.get(Setting, "defaults_loaded"):
        if not Stage.query.first():
            db.session.add_all(Stage(name=n, color=c, kind=k, checkin=ci, position=i)
                               for i, (n, c, k, ci) in enumerate(DEFAULT_STAGES))
        if not ProfileField.query.first():
            db.session.add_all(ProfileField(label=label, field_type=t, required=r, position=i)
                               for i, (label, t, r) in enumerate(DEFAULT_PROFILE_FIELDS))
        db.session.add(Setting(key="defaults_loaded", value="1"))
    db.session.commit()


def upgrade_stages():
    """Before stages had the 'schedule' setting it was empty; turn it on for the Interview stage once."""
    if db.session.get(Setting, "stage_schedule_set"):
        return
    for stage in Stage.query.all():
        stage.schedule = stage.name.lower().startswith("interview")
    db.session.add(Setting(key="stage_schedule_set", value="1"))
    db.session.commit()


def copy_old_sections():
    """Sections used to be a dropdown; copies the chosen name into the new typed field once."""
    from .models import User

    for user in User.query.filter(User.section_id.isnot(None), User.section_name.is_(None)):
        option = db.session.get(Option, user.section_id)
        user.section_name = option.name.upper() if option else None
    db.session.commit()


def add_missing_columns():
    """Adds columns introduced in newer versions to an existing SQLite database."""
    inspector = db.inspect(db.engine)
    for table in db.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing:
                kind = column.type.compile(db.engine.dialect)
                db.session.execute(db.text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}'))
    db.session.commit()
