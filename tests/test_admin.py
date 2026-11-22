from datetime import date, timedelta

from app.extensions import db
from app.models import Application, Drive, User
from tests.conftest import add_drive, login_admin, option_id, register, stage_id, upload_resume


def drive_form(app, **overrides):
    data = {
        "company": "Globex", "role": "Analyst", "package": "8", "location": "Delhi",
        "job_type": option_id(app, "job_type", "Full-time"),
        "min_cgpa": "7", "max_backlogs": "0",
        "programs": [option_id(app, "program", "MBA")],
        "branches": [option_id(app, "branch", "CSE"), option_id(app, "branch", "IT")],
        "skills": "excel, sql", "description": "Hiring analysts",
        "deadline": (date.today() + timedelta(days=5)).isoformat(),
        "drive_date": (date.today() + timedelta(days=9)).isoformat(),
    }
    data.update(overrides)
    return data


def make_application(client, app):
    drive_id = add_drive(app)
    register(client)
    upload_resume(client)
    client.post(f"/student/drives/{drive_id}/apply")
    client.post("/logout")
    login_admin(client)
    with app.app_context():
        return drive_id, Application.query.one().id


def test_pages_load(client, app):
    drive_id, _ = make_application(client, app)
    with app.app_context():
        student_id = User.query.filter_by(role="student").one().id
    branch = option_id(app, "branch", "CSE")
    for url in ["/admin/", "/admin/drives", "/admin/drives?q=acme", "/admin/drives/new",
                f"/admin/drives/{drive_id}/edit", f"/admin/drives/{drive_id}/applicants",
                f"/admin/drives/{drive_id}/applicants?stage={stage_id(app, 'Applied')}",
                f"/admin/drives/{drive_id}/questions", f"/admin/drives/{drive_id}/questions/new",
                "/admin/students", f"/admin/students?q=test&branch={branch}", f"/admin/students/{student_id}",
                "/admin/analytics", "/admin/profile", "/account/password"]:
        assert client.get(url).status_code == 200, url


def test_create_and_edit_drive(client, app):
    login_admin(client)
    response = client.post("/admin/drives/new", data=drive_form(app))
    assert response.status_code == 302 and "/questions" in response.headers["Location"]
    with app.app_context():
        drive = Drive.query.one()
        assert [b.name for b in drive.branches] == ["CSE", "IT"]
        assert [p.name for p in drive.programs] == ["MBA"]
        assert drive.job_type.name == "Full-time"
        drive_id = drive.id

    client.post(f"/admin/drives/{drive_id}/edit", data=drive_form(app, company="Globex Corp", branches=[], programs=[]))
    with app.app_context():
        drive = Drive.query.one()
        assert drive.company == "Globex Corp"
        assert drive.branches == [] and drive.open_to == "All students"


def test_drive_validation(client, app):
    login_admin(client)
    late = (date.today() + timedelta(days=30)).isoformat()
    assert client.post("/admin/drives/new", data=drive_form(app, deadline=late)).status_code == 400
    assert client.post("/admin/drives/new", data=drive_form(app, package="abc")).status_code == 400
    assert client.post("/admin/drives/new", data=drive_form(app, company="")).status_code == 400
    assert client.post("/admin/drives/new", data=drive_form(app, job_type="9999")).status_code == 400
    with app.app_context():
        assert Drive.query.count() == 0

    drive_id = add_drive(app)
    response = client.post(f"/admin/drives/{drive_id}/edit", data=drive_form(app, company="Changed", package="x"))
    assert response.status_code == 400
    with app.app_context():
        assert db.session.get(Drive, drive_id).company == "Acme"


def test_move_application_between_stages(client, app):
    _, app_id = make_application(client, app)
    client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Selected")})
    client.post(f"/admin/applications/{app_id}/status", data={"stage": "9999"})
    with app.app_context():
        assert db.session.get(Application, app_id).stage.name == "Selected"
    assert b"1 of 1 students" in client.get("/admin/analytics").data


def test_export_csv(client, app):
    drive_id, _ = make_application(client, app)
    response = client.get(f"/admin/drives/{drive_id}/export")
    assert response.mimetype == "text/csv"
    lines = response.data.decode().strip().splitlines()
    assert lines[0].startswith("Roll No,Name,Email,Phone,Programme,Branch,Batch")
    assert "10th percentage" in lines[0]
    assert "R001" in lines[1] and "B.Tech" in lines[1]
    empty = client.get(f"/admin/drives/{drive_id}/export?stage={stage_id(app, 'Selected')}")
    assert len(empty.data.decode().strip().splitlines()) == 1


def test_delete_drive_removes_applications(client, app):
    drive_id, _ = make_application(client, app)
    client.post(f"/admin/drives/{drive_id}/delete")
    with app.app_context():
        assert Drive.query.count() == 0
        assert Application.query.count() == 0


def test_delete_student(client, app):
    make_application(client, app)
    with app.app_context():
        student_id = User.query.filter_by(role="student").one().id
    client.post(f"/admin/students/{student_id}/delete")
    with app.app_context():
        assert User.query.filter_by(role="student").count() == 0
        assert Application.query.count() == 0


def test_admin_cannot_delete_admin_as_student(client, app):
    login_admin(client)
    with app.app_context():
        admin_id = User.query.filter_by(role="admin").one().id
    assert client.post(f"/admin/students/{admin_id}/delete").status_code == 404


def test_admin_profile_email_clash(client, app):
    register(client)
    client.post("/logout")
    login_admin(client)
    response = client.post("/admin/profile", data={"name": "Cell", "email": "student@test.com"})
    assert response.status_code == 400


def test_seed_command(app):
    result = app.test_cli_runner().invoke(args=["seed"])
    assert "Added 6 drives" in result.output
    with app.app_context():
        assert Application.query.count() > 0
