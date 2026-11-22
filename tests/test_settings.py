from app.extensions import db
from app.models import Answer, Application, DriveQuestion, Option, ProfileField, Stage, User
from tests.conftest import add_drive, first_option, login, login_admin, option_id, register, stage_id, upload_resume


def test_settings_pages_load(client, app):
    login_admin(client)
    for url in ["/admin/settings/", "/admin/settings/lists/program", "/admin/settings/lists/branch",
                "/admin/settings/lists/batch", "/admin/settings/lists/job_type", "/admin/settings/stages",
                "/admin/settings/fields", "/admin/settings/fields/new", "/admin/settings/team"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/admin/settings/lists/unknown").status_code == 404


def test_general_settings_change_the_site(client, app):
    login_admin(client)
    client.post("/admin/settings/", data={"institution": "Model College", "short_name": "MC",
                                         "cell_name": "Career Cell", "email": "careers@mc.edu"})
    with app.app_context():
        from app.models import Setting
        assert db.session.get(Setting, "institution").value == "Model College"
    client.post("/logout")
    page = client.get("/").data.decode()
    assert "Model College" in page and "Career Cell" in page and "careers@mc.edu" in page


def test_manage_list_options(client, app):
    login_admin(client)
    client.post("/admin/settings/lists/program", data={"name": "B.Pharm"})
    client.post("/admin/settings/lists/program", data={"name": "B.Pharm"})
    with app.app_context():
        assert Option.query.filter_by(kind="program", name="B.Pharm").count() == 1
    new_id = option_id(app, "program", "B.Pharm")

    client.post(f"/admin/settings/lists/option/{new_id}", data={"name": "Bachelor of Pharmacy", "position": "1"})
    with app.app_context():
        assert db.session.get(Option, new_id).name == "Bachelor of Pharmacy"

    client.post(f"/admin/settings/lists/option/{new_id}/toggle")
    client.post("/logout")
    assert b"Bachelor of Pharmacy</option>" not in client.get("/register").data

    login_admin(client)
    client.post(f"/admin/settings/lists/option/{new_id}/delete")
    with app.app_context():
        assert db.session.get(Option, new_id) is None


def test_option_in_use_cannot_be_deleted(client, app):
    register(client)
    client.post("/logout")
    login_admin(client)
    cse = option_id(app, "branch", "CSE")
    client.post(f"/admin/settings/lists/option/{cse}/delete")
    with app.app_context():
        assert db.session.get(Option, cse) is not None


def test_new_list_entry_is_usable(client, app):
    login_admin(client)
    client.post("/admin/settings/lists/branch", data={"name": "Biotechnology"})
    client.post("/logout")
    assert register(client, branch="Biotechnology").status_code == 302


def test_custom_stages(client, app):
    login_admin(client)
    client.post("/admin/settings/stages", data={"name": "Aptitude test", "color": "#123456",
                                               "kind": "open", "position": "1", "checkin": "1"})
    with app.app_context():
        stage = Stage.query.filter_by(name="Aptitude test").one()
        assert stage.checkin and stage.color == "#123456"


def test_last_open_stage_is_protected(client, app):
    login_admin(client)
    for name in ("Shortlisted", "Interview"):
        client.post(f"/admin/settings/stages/{stage_id(app, name)}/delete")
    applied = stage_id(app, "Applied")
    client.post(f"/admin/settings/stages/{applied}", data={"name": "Applied", "kind": "offer", "position": "0"})
    client.post(f"/admin/settings/stages/{applied}/delete")
    with app.app_context():
        assert Stage.query.filter_by(kind="open").count() == 1
        assert db.session.get(Stage, applied).kind == "open"


def test_stage_with_applications_cannot_be_deleted(client, app):
    drive_id = add_drive(app)
    register(client)
    upload_resume(client)
    client.post(f"/student/drives/{drive_id}/apply")
    client.post("/logout")
    login_admin(client)
    client.post(f"/admin/settings/stages/{stage_id(app, 'Applied')}/delete")
    with app.app_context():
        assert Stage.query.filter_by(name="Applied").count() == 1


def test_profile_fields(client, app):
    login_admin(client)
    bad = client.post("/admin/settings/fields/new", data={"label": "Hostel", "field_type": "select", "options": ""})
    assert bad.status_code == 400
    client.post("/admin/settings/fields/new", data={"label": "Hostel", "field_type": "select",
                                                    "options": "Yes\nNo", "required": "1"})
    with app.app_context():
        field = ProfileField.query.filter_by(label="Hostel").one()
        assert field.option_list == ["Yes", "No"] and field.required
        field_id = field.id
    client.post("/logout")

    drive_id = add_drive(app)
    register(client)
    upload_resume(client)
    client.post(f"/student/drives/{drive_id}/apply")
    with app.app_context():
        assert Application.query.count() == 0

    with app.app_context():
        batch = Option.query.filter_by(kind="batch").order_by(Option.position).first().id
    profile = {"name": "Test Student", "program": option_id(app, "program", "B.Tech"),
               "branch": option_id(app, "branch", "CSE"), "batch": batch, "cgpa": "8", "backlogs": "0",
               "phone": "9876543210", "department": first_option(app, "department"),
               "section": "A"}
    assert client.post("/student/profile", data={**profile, f"field_{field_id}": "Maybe"}).status_code == 400
    client.post("/student/profile", data={**profile, f"field_{field_id}": "Yes"})
    client.post(f"/student/drives/{drive_id}/apply")
    with app.app_context():
        assert Application.query.count() == 1
        assert User.query.filter_by(role="student").one().field_value(db.session.get(ProfileField, field_id)) == "Yes"


def test_drive_questions(client, app):
    drive_id = add_drive(app)
    login_admin(client)
    client.post(f"/admin/drives/{drive_id}/questions/new",
                data={"label": "Willing to relocate?", "field_type": "yesno", "required": "1"})
    with app.app_context():
        question_id = DriveQuestion.query.one().id
    client.post("/logout")

    register(client)
    upload_resume(client)
    assert client.post(f"/student/drives/{drive_id}/apply").status_code == 400
    client.post(f"/student/drives/{drive_id}/apply", data={f"q_{question_id}": "Yes"})
    with app.app_context():
        assert Answer.query.one().value == "Yes"
    client.post("/logout")

    login_admin(client)
    csv_text = client.get(f"/admin/drives/{drive_id}/export").data.decode()
    assert "Willing to relocate?" in csv_text.splitlines()[0] and csv_text.splitlines()[1].endswith("Yes")
    client.post(f"/admin/drives/{drive_id}/questions/{question_id}/delete")
    with app.app_context():
        assert DriveQuestion.query.count() == 0 and Answer.query.count() == 0


def test_team(client, app):
    login_admin(client)
    no_confirm = client.post("/admin/settings/team", data={"name": "Officer", "email": "officer@test.com",
                                                           "password": "Secret123"})
    assert no_confirm.status_code == 400
    client.post("/admin/settings/team", data={"name": "Officer", "email": "officer@test.com",
                                             "password": "Secret123", "confirm_password": "Secret123"})
    client.post("/logout")
    assert login(client, "officer@test.com", "Secret123").headers["Location"].endswith("/admin/")
    with app.app_context():
        me = User.query.filter_by(email="officer@test.com").one().id
        other = User.query.filter_by(email="admin@davuniversity.in").one().id
    client.post(f"/admin/settings/team/{me}/delete")
    with app.app_context():
        assert db.session.get(User, me) is not None
    client.post(f"/admin/settings/team/{other}/delete")
    with app.app_context():
        assert db.session.get(User, other) is None
