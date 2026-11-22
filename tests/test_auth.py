import re

from app.models import User
from tests.conftest import login, login_admin, register


def test_home_page_loads(client):
    assert client.get("/").status_code == 200


def test_register_and_login(client, app):
    assert register(client, program="MBA", branch="Management").status_code == 302
    with app.app_context():
        user = User.query.filter_by(email="student@test.com").first()
        assert user.roll_no == "R001"
        assert user.program.name == "MBA" and user.branch.name == "Management"

    client.post("/logout")
    assert login(client, "student@test.com", "Secret123").headers["Location"].endswith("/student/")


def test_register_validation(client):
    assert register(client, cgpa="11").status_code == 400
    assert register(client, cgpa="abc").status_code == 400
    assert register(client, extra={"branch": "9999"}).status_code == 400
    assert register(client, extra={"program": ""}).status_code == 400
    register(client)
    client.post("/logout")
    assert register(client).status_code == 400
    assert register(client, email="other@test.com").status_code == 400


def test_wrong_password(client):
    response = login(client, "admin@davuniversity.in", "wrong")
    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


def test_login_ignores_external_next(client):
    response = client.post("/login?next=https://evil.com", data={
        "email": "admin@davuniversity.in", "password": "admin123"})
    assert response.headers["Location"].endswith("/admin/")


def test_role_protection(client):
    assert client.get("/student/").status_code == 302
    register(client)
    assert client.get("/admin/").status_code == 403
    assert client.get("/admin/settings/").status_code == 403
    client.post("/logout")
    login_admin(client)
    assert client.get("/student/").status_code == 403


def test_change_password(client):
    register(client)
    data = {"current_password": "wrong", "new_password": "Newpass123", "confirm_password": "Newpass123"}
    assert client.post("/account/password", data=data).status_code == 400
    data["current_password"] = "Secret123"
    assert client.post("/account/password", data=data).status_code == 302
    client.post("/logout")
    assert login(client, "student@test.com", "Newpass123").status_code == 302


def test_csrf_is_enforced(app):
    app.config["CSRF_ENABLED"] = True
    client = app.test_client()
    response = client.post("/login", data={"email": "admin@davuniversity.in", "password": "admin123"})
    assert response.status_code == 400


def test_csrf_token_accepted(app):
    app.config["CSRF_ENABLED"] = True
    client = app.test_client()
    page = client.get("/login").data.decode()
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    response = client.post("/login", data={
        "email": "admin@davuniversity.in", "password": "admin123", "csrf_token": token})
    assert response.status_code == 302


def test_unknown_page(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert b"does not exist" in response.data
