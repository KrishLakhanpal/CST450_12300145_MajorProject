import io
from datetime import date, timedelta

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Drive, Option, Stage


@pytest.fixture
def app(tmp_path):
    class Config(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        FACES_FOLDER = str(tmp_path / "faces")

    app = create_app(Config)
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def option_id(app, kind, name):
    with app.app_context():
        return Option.query.filter_by(kind=kind, name=name).one().id


def stage_id(app, name):
    with app.app_context():
        return Stage.query.filter_by(name=name).one().id


PASSWORD = "Secret123"


def first_option(app, kind):
    with app.app_context():
        return Option.query.filter_by(kind=kind).order_by(Option.position).first().id


def register(client, email="student@test.com", roll="R001", program="B.Tech", branch="CSE",
             cgpa="8.0", backlogs="0", extra=None):
    app = client.application
    data = {
        "name": "Test Student", "roll_no": roll, "email": email, "phone": "9876543210",
        "cgpa": cgpa, "backlogs": backlogs,
        "program": option_id(app, "program", program), "branch": option_id(app, "branch", branch),
        "department": first_option(app, "department"), "section": "A",
        "batch": first_option(app, "batch"), "password": PASSWORD, "confirm_password": PASSWORD,
    }
    data.update(extra or {})
    return client.post("/register", data=data)


def login(client, email, password):
    return client.post("/login", data={"email": email, "password": password})


def login_admin(client):
    return login(client, "admin@davuniversity.in", "admin123")


def upload_resume(client, text=b"Python SQL Java data structures"):
    return client.post(
        "/student/profile/resume",
        data={"resume": (io.BytesIO(text), "resume.txt")},
        content_type="multipart/form-data",
    )


def add_drive(app, programs=(), branches=(), batches=(), **fields):
    values = dict(
        company="Acme", role="Developer", package=6.0, min_cgpa=7.0, max_backlogs=0,
        skills="python, sql, java, aws",
        deadline=date.today() + timedelta(days=10), drive_date=date.today() + timedelta(days=15),
    )
    values.update(fields)
    with app.app_context():
        drive = Drive(**values)
        drive.programs = [Option.query.filter_by(kind="program", name=n).one() for n in programs]
        drive.branches = [Option.query.filter_by(kind="branch", name=n).one() for n in branches]
        drive.batches = [Option.query.filter_by(kind="batch", name=n).one() for n in batches]
        db.session.add(drive)
        db.session.commit()
        return drive.id
