import io
from datetime import date, timedelta

from app.extensions import db
from app.models import Application, Stage, User
from tests.conftest import add_drive, first_option, option_id, register, upload_resume


def test_pages_load(client, app):
    drive_id = add_drive(app)
    register(client)
    for url in ["/student/", "/student/drives", "/student/drives?view=eligible",
                "/student/drives?view=all&q=acme", f"/student/drives/{drive_id}",
                "/student/applications", "/student/profile"]:
        assert client.get(url).status_code == 200, url


def test_apply_requires_resume(client, app):
    drive_id = add_drive(app)
    register(client)
    client.post(f"/student/drives/{drive_id}/apply")
    with app.app_context():
        assert Application.query.count() == 0


def test_apply_with_match_score(client, app):
    drive_id = add_drive(app)
    register(client)
    upload_resume(client)
    response = client.post(f"/student/drives/{drive_id}/apply", follow_redirects=True)
    assert b"Resume match: 75%" in response.data
    with app.app_context():
        application = Application.query.one()
        assert application.stage == Stage.initial()
        assert application.matched_skills == "python, sql, java"

    client.post(f"/student/drives/{drive_id}/apply")
    with app.app_context():
        assert Application.query.count() == 1


def test_ineligible_and_closed_drives_blocked(client, app):
    blocked = [
        add_drive(app, min_cgpa=9.5, max_backlogs=5),
        add_drive(app, branches=["ECE", "ME"], max_backlogs=5),
        add_drive(app, programs=["MBA"], max_backlogs=5),
        add_drive(app, max_backlogs=0),
        add_drive(app, max_backlogs=5, deadline=date.today() - timedelta(days=1)),
    ]
    allowed = add_drive(app, max_backlogs=5, programs=["B.Tech", "MCA"], branches=["CSE", "IT"])
    register(client, cgpa="8.0", backlogs="1")
    upload_resume(client)
    for drive_id in blocked + [allowed]:
        client.post(f"/student/drives/{drive_id}/apply")
    with app.app_context():
        assert [a.drive_id for a in Application.query.all()] == [allowed]


def test_eligibility_checklist_on_drive_page(client, app):
    drive_id = add_drive(app, programs=["MBA"])
    register(client)
    page = client.get(f"/student/drives/{drive_id}").data.decode()
    assert "Programme: MBA" in page and "yours: B.Tech" in page


def test_withdraw_only_in_first_stage(client, app):
    drive_id = add_drive(app)
    register(client)
    upload_resume(client)
    client.post(f"/student/drives/{drive_id}/apply")
    with app.app_context():
        application = Application.query.one()
        app_id = application.id
        application.stage = Stage.query.filter_by(name="Shortlisted").one()
        db.session.commit()
    client.post(f"/student/applications/{app_id}/withdraw")
    with app.app_context():
        assert Application.query.count() == 1
        application = db.session.get(Application, app_id)
        application.stage = Stage.initial()
        db.session.commit()
    client.post(f"/student/applications/{app_id}/withdraw")
    with app.app_context():
        assert Application.query.count() == 0


def test_profile_update(client, app):
    register(client)
    response = client.post("/student/profile", data={
        "name": "New Name", "program": option_id(app, "program", "MCA"),
        "branch": option_id(app, "branch", "IT"), "batch": option_id(app, "batch", str(date.today().year)),
        "department": first_option(app, "department"), "section": "A",
        "cgpa": "7.5", "backlogs": "1", "linkedin": "https://linkedin.com/in/test", "github": "",
        "phone": "+91 98765 43210", "bio": "Hi",
    })
    assert response.status_code == 302
    with app.app_context():
        user = User.query.filter_by(email="student@test.com").one()
        assert user.program.name == "MCA" and user.branch.name == "IT"
        assert user.phone == "9876543210"

    bad = client.post("/student/profile", data={
        "name": "X", "program": option_id(app, "program", "MCA"), "branch": option_id(app, "branch", "IT"),
        "batch": option_id(app, "batch", str(date.today().year)), "cgpa": "7", "linkedin": "notaurl",
        "phone": "9876543210", "department": first_option(app, "department"), "section": "A"})
    assert bad.status_code == 400
    no_phone = client.post("/student/profile", data={
        "name": "X", "program": option_id(app, "program", "MCA"), "branch": option_id(app, "branch", "IT"),
        "batch": option_id(app, "batch", str(date.today().year)), "cgpa": "7", "phone": "123",
        "department": first_option(app, "department"), "section": "A"})
    assert no_phone.status_code == 400


def test_resume_upload_and_access(client, app):
    register(client)
    assert upload_resume(client).status_code == 302
    bad = client.post("/student/profile/resume", data={"resume": (io.BytesIO(b"x"), "cv.exe")},
                      content_type="multipart/form-data", follow_redirects=True)
    assert b"Resume must be a DOCX, PDF, TXT file." in bad.data
    fake = client.post("/student/profile/resume", data={"resume": (io.BytesIO(b"not really a pdf"), "cv.pdf")},
                       content_type="multipart/form-data", follow_redirects=True)
    assert b"does not look like a real PDF file" in fake.data

    with app.app_context():
        user = User.query.filter_by(email="student@test.com").one()
        assert "Python" in user.resume_text
        user_id = user.id
    assert client.get(f"/files/resume/{user_id}").status_code == 200

    client.post("/logout")
    register(client, email="other@test.com", roll="R002")
    assert client.get(f"/files/resume/{user_id}").status_code == 403
