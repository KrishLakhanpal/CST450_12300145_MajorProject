from datetime import date, datetime

from flask import current_app
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, login_manager

OPTION_KINDS = {
    "program": ("Programmes", "Programme"),
    "department": ("Departments", "Department"),
    "branch": ("Branches", "Branch"),
    "batch": ("Batches", "Batch"),
    "job_type": ("Job types", "Job type"),
}

FIELD_TYPES = {
    "text": "Short text",
    "textarea": "Long text",
    "number": "Number",
    "date": "Date",
    "select": "Dropdown",
    "yesno": "Yes / No",
    "url": "Link",
}

INTERVIEW_MODES = ["In person", "Online", "Phone"]
INTERVIEW_RESULTS = ["Pending", "Cleared", "Not cleared", "On hold", "Absent"]
TICKET_CATEGORIES = ["General", "Drive or application", "Interview", "Profile or documents", "Technical problem",
                     "Other"]
TICKET_STATUSES = ["Open", "Answered", "Closed"]

STAGE_KINDS = {
    "open": "In progress",
    "offer": "Offer (student counts as placed)",
    "rejected": "Rejected",
}


# A branch can belong to departments. A branch without links is offered with every department.
PARENT_KIND = {"branch": "department"}

option_links = db.Table(
    "option_link",
    db.Column("child_id", db.Integer, db.ForeignKey("option.id"), primary_key=True),
    db.Column("parent_id", db.Integer, db.ForeignKey("option.id"), primary_key=True),
)


class Option(db.Model):
    """One entry of an admin managed list, such as a programme or a branch."""
    __table_args__ = (db.UniqueConstraint("kind", "name"),)

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    position = db.Column(db.Integer, default=0)
    active = db.Column(db.Boolean, default=True)

    parents = db.relationship(
        "Option", secondary=option_links,
        primaryjoin=lambda: Option.id == option_links.c.child_id,
        secondaryjoin=lambda: Option.id == option_links.c.parent_id,
        order_by="Option.position", backref="children",
    )

    def __str__(self):
        return self.name

    @property
    def parent_ids(self):
        return ",".join(str(p.id) for p in self.parents)

    def fits(self, parent):
        """True when this entry may be used together with the chosen parent (e.g. a branch with a department)."""
        return not self.parents or (parent is not None and parent in self.parents)

    @staticmethod
    def choices(kind, current=None):
        options = (Option.query.filter_by(kind=kind)
                   .order_by(Option.position, Option.name).all())
        return [o for o in options if o.active or (current and o.id == current.id)]


def _link_table(name):
    return db.Table(
        name,
        db.Column("drive_id", db.Integer, db.ForeignKey("drive.id"), primary_key=True),
        db.Column("option_id", db.Integer, db.ForeignKey("option.id"), primary_key=True),
    )


drive_programs = _link_table("drive_program")
drive_branches = _link_table("drive_branch")
drive_batches = _link_table("drive_batch")


class Stage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(40), unique=True, nullable=False)
    color = db.Column(db.String(7), default="#3b74c4")
    position = db.Column(db.Integer, default=0)
    kind = db.Column(db.String(10), default="open")
    checkin = db.Column(db.Boolean, default=False)
    schedule = db.Column(db.Boolean, default=False)  # ask to schedule interviews when a student is moved here

    applications = db.relationship("Application", back_populates="stage")

    @staticmethod
    def ordered():
        return Stage.query.order_by(Stage.position, Stage.id).all()

    @staticmethod
    def initial():
        return Stage.query.filter_by(kind="open").order_by(Stage.position, Stage.id).first()


class FieldMixin:
    """Shared columns for admin defined form fields."""
    label = db.Column(db.String(120), nullable=False)
    field_type = db.Column(db.String(20), nullable=False, default="text")
    options = db.Column(db.Text, default="")
    required = db.Column(db.Boolean, default=False)
    position = db.Column(db.Integer, default=0)

    @property
    def option_list(self):
        return [o.strip() for o in (self.options or "").splitlines() if o.strip()]

    @property
    def type_label(self):
        return FIELD_TYPES.get(self.field_type, self.field_type)


class ProfileField(FieldMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    active = db.Column(db.Boolean, default=True)
    values = db.relationship("ProfileValue", back_populates="field", cascade="all, delete-orphan")

    @staticmethod
    def active_fields():
        return ProfileField.query.filter_by(active=True).order_by(ProfileField.position, ProfileField.id).all()


class ProfileValue(db.Model):
    __table_args__ = (db.UniqueConstraint("field_id", "user_id"),)

    id = db.Column(db.Integer, primary_key=True)
    field_id = db.Column(db.Integer, db.ForeignKey("profile_field.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    value = db.Column(db.Text, default="")

    field = db.relationship("ProfileField", back_populates="values")
    user = db.relationship("User", back_populates="field_values")


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="student")

    roll_no = db.Column(db.String(30), unique=True)
    program_id = db.Column(db.Integer, db.ForeignKey("option.id"))
    department_id = db.Column(db.Integer, db.ForeignKey("option.id"))
    branch_id = db.Column(db.Integer, db.ForeignKey("option.id"))
    section_name = db.Column(db.String(20))  # typed by the student, e.g. A, B2, CSE-1
    section_id = db.Column(db.Integer, db.ForeignKey("option.id"))  # old dropdown value, kept only for upgrades
    batch_id = db.Column(db.Integer, db.ForeignKey("option.id"))
    cgpa = db.Column(db.Float, default=0)
    backlogs = db.Column(db.Integer, default=0)
    phone = db.Column(db.String(20))
    linkedin = db.Column(db.String(200))
    github = db.Column(db.String(200))
    bio = db.Column(db.Text)
    photo = db.Column(db.String(100))
    resume = db.Column(db.String(100))
    resume_name = db.Column(db.String(200))
    resume_text = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)

    program = db.relationship("Option", foreign_keys=[program_id])
    department = db.relationship("Option", foreign_keys=[department_id])
    branch = db.relationship("Option", foreign_keys=[branch_id])
    batch = db.relationship("Option", foreign_keys=[batch_id])
    applications = db.relationship("Application", back_populates="student", cascade="all, delete-orphan")
    field_values = db.relationship("ProfileValue", back_populates="user", cascade="all, delete-orphan")
    notifications = db.relationship("Notification", back_populates="user", cascade="all, delete-orphan",
                                    order_by="Notification.created_at.desc()")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method=current_app.config["PASSWORD_HASH_METHOD"])

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def initials(self):
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper()

    @property
    def course(self):
        """Short academic line such as 'B.Tech CSE (A), 2026'."""
        text = " ".join(p.name for p in (self.program, self.branch) if p)
        if self.section_name:
            text = f"{text} ({self.section_name})"
        if self.batch:
            text = f"{text}, {self.batch.name}" if text else self.batch.name
        return text.strip() or "-"

    @property
    def unread_count(self):
        return sum(1 for n in self.notifications if not n.is_read)

    def field_value(self, field):
        for v in self.field_values:
            if v.field_id == field.id:
                return v.value
        return ""

    def set_field_value(self, field, value):
        for v in self.field_values:
            if v.field_id == field.id:
                v.value = value
                return
        self.field_values.append(ProfileValue(field_id=field.id, value=value))

    @property
    def missing_profile_items(self):
        items = [label for field, label in [
            ("resume", "Upload your resume"),
            ("photo", "Add a profile photo"),
            ("phone", "Add your phone number"),
            ("department", "Choose your department"),
            ("section_name", "Add your section"),
            ("linkedin", "Add your LinkedIn profile"),
            ("bio", "Write a short bio"),
        ] if not getattr(self, field)]
        items += [f"Fill in {f.label}" for f in ProfileField.active_fields() if not self.field_value(f)]
        return items

    @property
    def missing_required_fields(self):
        return [f for f in ProfileField.active_fields() if f.required and not self.field_value(f)]

    @property
    def profile_completion(self):
        total = 7 + len(ProfileField.active_fields())
        return round((total - len(self.missing_profile_items)) * 100 / total)


class Drive(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(100), nullable=False)
    job_type_id = db.Column(db.Integer, db.ForeignKey("option.id"))
    description = db.Column(db.Text, default="")
    location = db.Column(db.String(100), default="")
    package = db.Column(db.Float, nullable=False)  # LPA; the lower end when a range is given
    package_max = db.Column(db.Float)  # upper end of the range, empty for a fixed package
    min_cgpa = db.Column(db.Float, default=0)
    max_backlogs = db.Column(db.Integer, default=0)
    skills = db.Column(db.Text, default="")
    drive_date = db.Column(db.Date, nullable=False)
    deadline = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    job_type = db.relationship("Option", foreign_keys=[job_type_id])
    programs = db.relationship("Option", secondary=drive_programs, order_by="Option.position")
    branches = db.relationship("Option", secondary=drive_branches, order_by="Option.position")
    batches = db.relationship("Option", secondary=drive_batches, order_by="Option.position")
    applications = db.relationship("Application", back_populates="drive", cascade="all, delete-orphan")
    questions = db.relationship("DriveQuestion", back_populates="drive", cascade="all, delete-orphan",
                                order_by="DriveQuestion.position")

    @property
    def skill_list(self):
        return [s.strip() for s in (self.skills or "").split(",") if s.strip()]

    @property
    def package_label(self):
        """'4.5' for a fixed package or '5 - 8' for a range (in LPA)."""
        if self.package_max and self.package_max > self.package:
            return f"{self.package:g} - {self.package_max:g}"
        return f"{self.package:g}"

    @property
    def top_package(self):
        return self.package_max or self.package

    @property
    def is_open(self):
        return self.deadline >= date.today()

    @property
    def days_left(self):
        return (self.deadline - date.today()).days

    @property
    def eligibility_rules(self):
        """(label, allowed names) for every list the drive is restricted to."""
        rules = []
        for label, options in (("Programmes", self.programs), ("Branches", self.branches), ("Batches", self.batches)):
            if options:
                rules.append((label, [o.name for o in options]))
        return rules

    @property
    def open_to(self):
        rules = self.eligibility_rules
        return " | ".join(", ".join(names) for _, names in rules) if rules else "All students"

    def eligibility_checks(self, student):
        """List of (rule, student's value, passed) shown on the drive page."""
        checks = [
            (f"Minimum CGPA {self.min_cgpa:g}", f"{student.cgpa or 0:g}", (student.cgpa or 0) >= self.min_cgpa),
            (f"At most {self.max_backlogs} active backlog(s)", str(student.backlogs or 0),
             (student.backlogs or 0) <= self.max_backlogs),
        ]
        for label, allowed, mine in (("Programme", self.programs, student.program),
                                     ("Branch", self.branches, student.branch),
                                     ("Batch", self.batches, student.batch)):
            if allowed:
                checks.append((f"{label}: {', '.join(o.name for o in allowed)}",
                               mine.name if mine else "not set", mine in allowed))
        return checks

    def eligibility_issues(self, student):
        return [rule for rule, _, passed in self.eligibility_checks(student) if not passed]

    def is_eligible(self, student):
        return not self.eligibility_issues(student)


class DriveQuestion(FieldMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(db.Integer, db.ForeignKey("drive.id"), nullable=False)

    drive = db.relationship("Drive", back_populates="questions")
    answers = db.relationship("Answer", back_populates="question", cascade="all, delete-orphan")


class Application(db.Model):
    __table_args__ = (db.UniqueConstraint("student_id", "drive_id"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    drive_id = db.Column(db.Integer, db.ForeignKey("drive.id"), nullable=False)
    stage_id = db.Column(db.Integer, db.ForeignKey("stage.id"), nullable=False)
    match_score = db.Column(db.Float, default=0)
    matched_skills = db.Column(db.Text, default="")
    applied_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    checked_in = db.Column(db.Boolean, default=False)
    checked_in_at = db.Column(db.DateTime)

    # offer details, filled in by the placement cell when the student is selected
    offer_package = db.Column(db.Float)
    offer_designation = db.Column(db.String(100))
    offer_location = db.Column(db.String(100))
    joining_date = db.Column(db.Date)
    offer_notes = db.Column(db.Text)

    student = db.relationship("User", back_populates="applications")
    drive = db.relationship("Drive", back_populates="applications")
    stage = db.relationship("Stage", back_populates="applications")
    answers = db.relationship("Answer", back_populates="application", cascade="all, delete-orphan")
    interviews = db.relationship("Interview", back_populates="application", cascade="all, delete-orphan",
                                 order_by="Interview.scheduled_at")

    @property
    def has_offer_details(self):
        return self.offer_package is not None

    @property
    def final_package(self):
        """The offered package when known, otherwise the drive's package."""
        return self.offer_package if self.offer_package is not None else self.drive.package

    @property
    def upcoming_interviews(self):
        return [i for i in self.interviews if i.scheduled_at >= datetime.now()]

    @property
    def matched_list(self):
        return [s for s in (self.matched_skills or "").split(", ") if s]

    def answer_to(self, question):
        for a in self.answers:
            if a.question_id == question.id:
                return a.value
        return ""


class Answer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("drive_question.id"), nullable=False)
    application_id = db.Column(db.Integer, db.ForeignKey("application.id"), nullable=False)
    value = db.Column(db.Text, default="")

    question = db.relationship("DriveQuestion", back_populates="answers")
    application = db.relationship("Application", back_populates="answers")


class Interview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey("application.id"), nullable=False, index=True)
    round_name = db.Column(db.String(80), nullable=False)
    scheduled_at = db.Column(db.DateTime, nullable=False)
    duration = db.Column(db.Integer, default=30)  # minutes
    mode = db.Column(db.String(20), nullable=False, default="In person")
    venue = db.Column(db.String(200), default="")
    meeting_link = db.Column(db.String(200), default="")
    instructions = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.now)

    # outcome of the round, recorded by the placement cell afterwards
    result = db.Column(db.String(20), default="Pending")
    score = db.Column(db.Float)
    feedback = db.Column(db.Text, default="")
    result_shared = db.Column(db.Boolean, default=False)
    result_at = db.Column(db.DateTime)

    application = db.relationship("Application", back_populates="interviews")

    @property
    def outcome(self):
        return self.result or "Pending"

    @property
    def is_upcoming(self):
        return self.scheduled_at >= datetime.now()

    @property
    def where(self):
        if self.mode == "Online":
            return self.meeting_link or "Online"
        return self.venue or self.mode


class EmailTemplate(db.Model):
    """Text of an email the placement cell has customised. Events without a row use the default text."""
    key = db.Column(db.String(40), primary_key=True)
    subject = db.Column(db.String(150), nullable=False)
    body = db.Column(db.Text, nullable=False)


class Ticket(db.Model):
    """A help desk query raised by a student."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    drive_id = db.Column(db.Integer, db.ForeignKey("drive.id"))
    subject = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Open")  # Open, Answered, Closed
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now)

    student = db.relationship("User", backref=db.backref("tickets", cascade="all, delete-orphan"))
    drive = db.relationship("Drive")
    messages = db.relationship("TicketMessage", back_populates="ticket", cascade="all, delete-orphan",
                               order_by="TicketMessage.created_at")


class TicketMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("ticket.id"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    ticket = db.relationship("Ticket", back_populates="messages")
    author = db.relationship("User")


class Enquiry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    organisation = db.Column(db.String(150), default="")
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, default="")
    link = db.Column(db.String(200), default="")
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship("User", back_populates="notifications")


class Setting(db.Model):
    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.Text, default="")


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))
