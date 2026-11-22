import io
import json
import re
from datetime import date, timedelta

import pytest

from app import validation as v
from app.extensions import db
from app.models import Drive, Enquiry, Option, ProfileField, Stage, User
from tests.conftest import PASSWORD, add_drive, first_option, login, login_admin, option_id, register, upload_resume


def errors_of(response):
    """The per-field errors the page received."""
    found = re.search(r'id="form-errors">(.*?)</script>', response.data.decode(), re.S)
    return json.loads(found.group(1)) if found else {}


def future(days):
    return (date.today() + timedelta(days=days)).isoformat()


# The checks themselves

@pytest.mark.parametrize("value", ["Aman Sharma", "A. P. J. Abdul Kalam", "D'Souza", "Anne-Marie", "José"])
def test_valid_names(value):
    assert v.person_name(value)


@pytest.mark.parametrize("value", ["", "A", "Ravi123", "<b>x</b>", "a" * 101, "Ram_Kumar"])
def test_invalid_names(value):
    with pytest.raises(ValueError):
        v.person_name(value)


def test_other_checks():
    assert v.roll_number(" 122-cse/01 ") == "122-CSE/01"
    with pytest.raises(ValueError):
        v.roll_number("12 34")
    assert v.mobile("+91 98765-43210") == "9876543210"
    for bad in ["12345", "5876543210", "98765432101"]:
        with pytest.raises(ValueError):
            v.mobile(bad)
    assert v.url("https://www.linkedin.com/in/x", "LinkedIn", "linkedin.com")
    for bad in ["linkedin.com/in/x", "javascript:alert(1)", "https://evil.com/linkedin.com"]:
        with pytest.raises(ValueError):
            v.url(bad, "LinkedIn", "linkedin.com")
    for bad in ["nan", "inf", "-1", "11", "abc"]:
        with pytest.raises(ValueError):
            v.number(bad, "CGPA", 0, 10)
    with pytest.raises(ValueError):
        v.whole_number("2.5", "Backlogs", 0, 50)
    assert v.tag_list("Python, python ,SQL,,", "Skills") == "Python, SQL"
    with pytest.raises(ValueError):
        v.tag_list(",".join(f"s{i}" for i in range(31)), "Skills")
    assert v.line_list("A\nA\n B ", "Options") == ["A", "B"]
    assert v.domain_name("@DavUniversity.in") == "davuniversity.in"
    with pytest.raises(ValueError):
        v.domain_name("not a domain")
    with pytest.raises(ValueError):
        v.a_date("2026-02-30", "Date")
    with pytest.raises(ValueError):
        v.hex_color("red")
    assert v.text("  lots   of   space ", "X") == "lots of space"


# Auth forms

def test_register_reports_every_bad_field(client):
    response = client.post("/register", data={
        "name": "R2D2", "roll_no": "!!", "email": "bad", "phone": "123", "cgpa": "12", "backlogs": "-1",
        "program": "", "department": "", "branch": "", "section": "", "batch": "",
        "password": "weak", "confirm_password": "other"})
    assert response.status_code == 400
    errors = errors_of(response)
    for field in ["name", "roll_no", "email", "phone", "cgpa", "backlogs", "program", "department",
                  "branch", "section", "batch", "password", "confirm_password"]:
        assert field in errors, field
    assert b"Please check these fields" in response.data
    assert b'value="R2D2"' in response.data


def test_register_password_confirmation(client):
    response = register(client, extra={"confirm_password": "Different123"})
    assert errors_of(response) == {"confirm_password": "Passwords do not match."}


def test_login_and_forgot_need_valid_email(client):
    assert set(errors_of(client.post("/login", data={"email": "", "password": ""}))) == {"email", "password"}
    assert "email" in errors_of(client.post("/login", data={"email": "nope", "password": "x"}))
    assert "email" in errors_of(client.post("/forgot-password", data={"email": "nope"}))


def test_change_password_rules(client):
    register(client)
    same = client.post("/account/password", data={"current_password": PASSWORD, "new_password": PASSWORD,
                                                  "confirm_password": PASSWORD})
    assert "new_password" in errors_of(same)
    wrong = client.post("/account/password", data={"current_password": "x", "new_password": "Newpass123",
                                                   "confirm_password": "Nope12345"})
    assert set(errors_of(wrong)) == {"current_password", "confirm_password"}


# Public and student forms

def test_contact_form_validation(client, app):
    response = client.post("/contact", data={"name": "HR", "email": "hr@acme.com", "message": "Hi"})
    assert response.status_code == 400
    assert "message" in errors_of(response)
    assert b'value="hr@acme.com"' in response.data
    client.post("/contact", data={"name": "HR Team", "email": "hr@acme.com", "organisation": "x" * 151,
                                  "message": "We would like to hire."})
    with app.app_context():
        assert Enquiry.query.count() == 0


def profile_data(app, **changes):
    data = {"name": "Test Student", "program": option_id(app, "program", "B.Tech"),
            "branch": option_id(app, "branch", "CSE"), "department": first_option(app, "department"),
            "section": "A", "batch": first_option(app, "batch"),
            "cgpa": "8", "backlogs": "0", "phone": "9876543210"}
    data.update(changes)
    return data


def test_profile_validation(client, app):
    register(client)
    response = client.post("/student/profile", data=profile_data(
        app, linkedin="https://facebook.com/me", github="ftp://github.com/x", bio="x" * 1001, cgpa="abc"))
    assert set(errors_of(response)) == {"linkedin", "github", "bio", "cgpa"}

    fake_photo = client.post("/student/profile", content_type="multipart/form-data",
                             data={**profile_data(app), "photo": (io.BytesIO(b"not an image"), "me.png")})
    assert "photo" in errors_of(fake_photo)
    big_photo = client.post("/student/profile", content_type="multipart/form-data",
                            data={**profile_data(app), "photo": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 3 * 1024 * 1024), "me.png")})
    assert "smaller than 2 MB" in errors_of(big_photo)["photo"]
    good_photo = client.post("/student/profile", content_type="multipart/form-data",
                             data={**profile_data(app), "photo": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 100), "me.png")})
    assert good_photo.status_code == 302


def test_custom_field_answers_are_checked(client, app):
    with app.app_context():
        db.session.add_all([ProfileField(label="Gap years", field_type="number"),
                            ProfileField(label="Joining date", field_type="date")])
        db.session.commit()
        ids = {f.label: f.id for f in ProfileField.query.all()}
    register(client)
    response = client.post("/student/profile", data=profile_data(
        app, **{f"field_{ids['Gap years']}": "two", f"field_{ids['Joining date']}": "31-12-2026"}))
    assert set(errors_of(response)) == {f"field_{ids['Gap years']}", f"field_{ids['Joining date']}"}


def test_empty_resume_and_wrong_type(client):
    register(client)
    empty = client.post("/student/profile/resume", data={"resume": (io.BytesIO(b""), "cv.txt")},
                        content_type="multipart/form-data", follow_redirects=True)
    assert b"file is empty" in empty.data
    assert upload_resume(client).status_code == 302


# Admin forms

def drive_data(app, **changes):
    data = {"company": "Globex", "role": "Analyst", "package": "8", "job_type": option_id(app, "job_type", "Full-time"),
            "min_cgpa": "6", "max_backlogs": "0", "deadline": future(5), "drive_date": future(9)}
    data.update(changes)
    return data


def test_drive_form_validation(client, app):
    login_admin(client)
    response = client.post("/admin/drives/new", data=drive_data(
        app, company="G", package="0", min_cgpa="12", max_backlogs="1.5", deadline=future(-1),
        programs=["9999"], skills=",".join(f"skill{i}" for i in range(31)), description="x" * 5001))
    assert set(errors_of(response)) == {"company", "package", "min_cgpa", "max_backlogs", "deadline",
                                        "programs", "skills", "description"}
    later = client.post("/admin/drives/new", data=drive_data(app, deadline=future(20), drive_date=future(10)))
    assert "deadline" in errors_of(later)
    with app.app_context():
        assert Drive.query.count() == 0


def test_closed_drive_can_still_be_edited(client, app):
    drive_id = add_drive(app, deadline=date.today() - timedelta(days=3), drive_date=date.today() + timedelta(days=1))
    login_admin(client)
    with app.app_context():
        old_deadline = db.session.get(Drive, drive_id).deadline.isoformat()
    response = client.post(f"/admin/drives/{drive_id}/edit", data=drive_data(
        app, company="Acme Renamed", deadline=old_deadline, drive_date=future(1)))
    assert response.status_code == 302
    moved = client.post(f"/admin/drives/{drive_id}/edit", data=drive_data(
        app, deadline=(date.today() - timedelta(days=1)).isoformat(), drive_date=future(1)))
    assert "deadline" in errors_of(moved)


def test_field_definition_validation(client, app):
    login_admin(client)
    response = client.post("/admin/settings/fields/new", data={
        "label": "X", "field_type": "select", "options": "Only one", "position": "abc"})
    assert set(errors_of(response)) == {"label", "options", "position"}
    bad_type = client.post("/admin/settings/fields/new", data={"label": "Hostel", "field_type": "colour"})
    assert "field_type" in errors_of(bad_type)


def test_question_answers_are_checked(client, app):
    drive_id = add_drive(app)
    login_admin(client)
    client.post(f"/admin/drives/{drive_id}/questions/new", data={"label": "Expected salary", "field_type": "number"})
    client.post("/logout")
    register(client)
    upload_resume(client)
    with app.app_context():
        qid = db.session.get(Drive, drive_id).questions[0].id
    response = client.post(f"/student/drives/{drive_id}/apply", data={f"q_{qid}": "a lot"})
    assert response.status_code == 400 and f"q_{qid}" in errors_of(response)


def test_general_settings_validation(client, app):
    login_admin(client)
    response = client.post("/admin/settings/", data={
        "institution": "", "short_name": "TOOLONGNAME", "cell_name": "TP", "email": "bad",
        "phone": "call me", "email_domain": "not a domain", "season": "next year"})
    assert set(errors_of(response)) == {"institution", "short_name", "cell_name", "email", "phone",
                                        "email_domain", "season"}


def test_list_and_stage_validation(client, app):
    login_admin(client)
    duplicate = client.post("/admin/settings/lists/program", data={"name": "b.tech"})
    assert "already in the list" in errors_of(duplicate)["name"]
    batch = client.post("/admin/settings/lists/batch", data={"name": "Final year"})
    assert "name" in errors_of(batch)
    client.post("/admin/settings/lists/batch", data={"name": "2022-2026"})
    with app.app_context():
        assert Option.query.filter_by(kind="batch", name="2022-2026").count() == 1

    stage = client.post("/admin/settings/stages", data={"name": "applied", "color": "blue", "kind": "maybe"})
    assert set(errors_of(stage)) == {"name", "color", "kind"}
    with app.app_context():
        assert Stage.query.count() == 5


def test_team_and_admin_forms(client, app):
    login_admin(client)
    response = client.post("/admin/settings/team", data={"name": "Agent 007", "email": "x@test",
                                                         "password": "weak", "confirm_password": "weak"})
    assert set(errors_of(response)) == {"name", "email", "password"}
    profile = client.post("/admin/profile", data={"name": "Cell", "email": "cell@test.com", "phone": "phone"})
    assert "phone" in errors_of(profile)

    register_client = app.test_client()
    register(register_client)
    with app.app_context():
        student_id = User.query.filter_by(role="student").one().id
    weak = client.post(f"/admin/students/{student_id}/password", data={"password": "weak"})
    assert weak.status_code == 400 and "password" in errors_of(weak)


def test_bad_filters_do_not_break_pages(client, app):
    drive_id = add_drive(app)
    login_admin(client)
    response = client.get("/admin/students?min_cgpa=abc&branch=xyz")
    assert response.status_code == 200 and set(errors_of(response)) == {"min_cgpa", "branch"}
    assert client.get(f"/admin/drives/{drive_id}/apply-for-students?min_cgpa=99").status_code == 200
    assert client.get("/drives?q=" + "x" * 500).status_code == 200


def test_login_still_works_after_validation(client):
    register(client)
    client.post("/logout")
    assert login(client, "STUDENT@test.com", PASSWORD).status_code == 302
