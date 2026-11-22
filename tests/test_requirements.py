from datetime import date, timedelta

from app.auth import reset_token
from app.extensions import db
from app.models import Application, Notification, User
from tests.conftest import (PASSWORD, add_drive, first_option, login, login_admin, option_id, register,
                            stage_id, upload_resume)


def student(app, email="student@test.com"):
    return User.query.filter_by(email=email).one()


# Validation

def test_password_rules(client):
    for weak in ["Short1", "alllowercase1", "NOLOWER123", "NoDigitsHere"]:
        response = register(client, extra={"password": weak, "confirm_password": weak})
        assert response.status_code == 400 and b"uppercase letter" in response.data
    assert register(client).status_code == 302


def test_email_and_phone_rules(client, app):
    for email in ["plainaddress", "a@b", "a..b@test.com", "user@test.c"]:
        assert register(client, email=email).status_code == 400, email
    assert register(client, extra={"phone": "12345"}).status_code == 400
    assert register(client, extra={"phone": "5876543210"}).status_code == 400
    assert register(client, extra={"phone": "+91 98765-43210"}).status_code == 302
    with app.app_context():
        assert student(app).phone == "9876543210"


def test_email_domain_setting(client, app):
    login_admin(client)
    client.post("/admin/settings/", data={"institution": "DAV University", "short_name": "DAV",
                                         "cell_name": "Placement Cell", "email_domain": "davuniversity.in"})
    client.post("/logout")
    response = register(client, email="someone@gmail.com")
    assert response.status_code == 400 and b"@davuniversity.in" in response.data
    assert register(client, email="someone@davuniversity.in").status_code == 302


# Student details

def test_registration_stores_department_section_phone(client, app):
    register(client)
    with app.app_context():
        user = student(app)
        assert user.department_id == first_option(app, "department")
        assert user.section_name == "A"
        assert "(A)" in user.course
    client.post("/logout")
    assert register(client, email="x@test.com", roll="R009", extra={"department": ""}).status_code == 400
    assert register(client, email="x@test.com", roll="R009", extra={"section": ""}).status_code == 400


def test_admin_sees_student_details(client, app):
    register(client)
    client.post("/logout")
    login_admin(client)
    with app.app_context():
        user_id = student(app).id
    page = client.get(f"/admin/students/{user_id}").data.decode()
    assert "9876543210" in page and "Computer Science &amp; Engineering" in page
    assert b"Test Student" in client.get("/admin/students?section=a").data
    assert b"Test Student" not in client.get("/admin/students?section=B").data


# Forgot password

def test_forgot_and_reset_password(client, app):
    register(client)
    client.post("/logout")
    response = client.post("/forgot-password", data={"email": "student@test.com"}, follow_redirects=True)
    assert b"If an account exists" in response.data
    unknown = client.post("/forgot-password", data={"email": "nobody@test.com"}, follow_redirects=True)
    assert b"If an account exists" in unknown.data

    with app.app_context():
        token = reset_token(student(app))
    assert client.get(f"/reset-password/{token}").status_code == 200
    assert client.post(f"/reset-password/{token}", data={"password": "weak", "confirm_password": "weak"}).status_code == 400
    client.post(f"/reset-password/{token}", data={"password": "Brandnew123", "confirm_password": "Brandnew123"})
    assert login(client, "student@test.com", "Brandnew123").status_code == 302
    client.post("/logout")

    used = client.get(f"/reset-password/{token}")
    assert used.status_code == 302 and "forgot-password" in used.headers["Location"]
    assert client.get("/reset-password/not-a-token").status_code == 302


def test_login_page_has_forgot_link(client):
    assert b"Forgot password?" in client.get("/login").data


def test_admin_sets_student_password(client, app):
    register(client)
    client.post("/logout")
    login_admin(client)
    with app.app_context():
        user_id = student(app).id
    client.post(f"/admin/students/{user_id}/password", data={"password": "weak"})
    client.post(f"/admin/students/{user_id}/password", data={"password": "Temp12345"})
    client.post("/logout")
    assert login(client, "student@test.com", "Temp12345").status_code == 302


# Notifications

def test_new_drive_notifies_only_eligible_students(client, app):
    register(client, cgpa="8.5")
    client.post("/logout")
    register(client, email="low@test.com", roll="R002", cgpa="5.0")
    client.post("/logout")
    login_admin(client)
    client.post("/admin/drives/new", data={
        "company": "Globex", "role": "Analyst", "package": "8", "min_cgpa": "7", "max_backlogs": "0",
        "job_type": option_id(app, "job_type", "Full-time"),
        "deadline": (date.today() + timedelta(days=5)).isoformat(),
        "drive_date": (date.today() + timedelta(days=9)).isoformat(),
    })
    with app.app_context():
        high = student(app)
        low = student(app, "low@test.com")
        assert [n.title for n in high.notifications] == ["New drive: Globex is hiring for Analyst"]
        assert low.notifications == []
        note_id = high.notifications[0].id

    client.post("/logout")
    login(client, "student@test.com", PASSWORD)
    assert b'class="bell-count">1<' in client.get("/student/").data
    response = client.get(f"/notifications/{note_id}/open")
    assert "/student/drives/" in response.headers["Location"]
    with app.app_context():
        assert db.session.get(Notification, note_id).is_read
    client.post("/logout")
    login(client, "low@test.com", PASSWORD)
    assert client.get(f"/notifications/{note_id}/open").status_code == 404


def test_stage_change_notifies_student(client, app):
    drive_id = add_drive(app)
    register(client)
    upload_resume(client)
    client.post(f"/student/drives/{drive_id}/apply")
    client.post("/logout")
    login_admin(client)
    with app.app_context():
        app_id = Application.query.one().id
    client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Shortlisted")})
    with app.app_context():
        assert student(app).notifications[0].title == "Acme: Shortlisted"
    client.post("/logout")
    login(client, "student@test.com", PASSWORD)
    assert b"Acme: Shortlisted" in client.get("/notifications").data
    client.post("/notifications/read-all")
    with app.app_context():
        assert student(app).unread_count == 0


# Admin applies on behalf of students

def test_admin_applies_for_filtered_students(client, app):
    drive_id = add_drive(app, min_cgpa=6.0, max_backlogs=0)
    register(client, email="a@test.com", roll="R001", cgpa="8.0")
    client.post("/logout")
    register(client, email="b@test.com", roll="R002", cgpa="6.5")
    client.post("/logout")
    register(client, email="c@test.com", roll="R003", cgpa="9.0", backlogs="2")
    client.post("/logout")
    login_admin(client)

    page = client.get(f"/admin/drives/{drive_id}/apply-for-students?min_cgpa=7").data.decode()
    assert "a@test.com" in page and "b@test.com" not in page and "c@test.com" not in page

    with app.app_context():
        ids = [student(app, e).id for e in ("a@test.com", "b@test.com", "c@test.com")]
    client.post(f"/admin/drives/{drive_id}/apply-for-students", data={"student_ids": [str(i) for i in ids]})
    client.post(f"/admin/drives/{drive_id}/apply-for-students", data={"student_ids": [str(ids[0])]})
    with app.app_context():
        applied = sorted(a.student.email for a in Application.query.all())
        assert applied == ["a@test.com", "b@test.com"]
        assert student(app, "a@test.com").notifications[0].title == "You have been applied to Acme"
    page = client.get(f"/admin/drives/{drive_id}/apply-for-students").data.decode()
    assert "a@test.com" not in page


def test_students_cannot_use_bulk_apply(client, app):
    drive_id = add_drive(app)
    register(client)
    assert client.get(f"/admin/drives/{drive_id}/apply-for-students").status_code == 403
