from datetime import date, timedelta

from app.extensions import db
from app.models import Enquiry
from tests.conftest import add_drive, login_admin, register


def test_landing_page_shows_open_drives(client, app):
    add_drive(app, company="Globex")
    add_drive(app, company="Oldco", deadline=date.today() - timedelta(days=1))
    page = client.get("/").data.decode()
    assert "Globex" in page
    assert "Current placement drives" in page


def test_public_drives_page(client, app):
    add_drive(app, company="Globex", location="Pune")
    add_drive(app, company="Initech", location="Delhi")
    assert b"Globex" in client.get("/drives").data
    page = client.get("/drives?q=delhi").data
    assert b"Initech" in page and b"Globex" not in page


def test_logged_in_user_is_sent_to_dashboard(client):
    register(client)
    assert client.get("/").headers["Location"].endswith("/student/")


def test_contact_form(client, app):
    client.post("/contact", data={"name": "HR Team", "email": "hr@acme.com",
                                  "organisation": "Acme", "message": "We want to hire."})
    client.post("/contact", data={"name": "", "email": "bad", "message": ""})
    with app.app_context():
        assert Enquiry.query.count() == 1


def test_admin_enquiries(client, app):
    with app.app_context():
        db.session.add(Enquiry(name="HR", email="hr@acme.com", message="Hello"))
        db.session.commit()
        enquiry_id = Enquiry.query.one().id
    login_admin(client)
    page = client.get("/admin/enquiries").data.decode()
    assert "HR" in page and "1 unread" in page
    client.post(f"/admin/enquiries/{enquiry_id}/read")
    with app.app_context():
        assert db.session.get(Enquiry, enquiry_id).is_read
    client.post(f"/admin/enquiries/{enquiry_id}/delete")
    with app.app_context():
        assert Enquiry.query.count() == 0


def test_students_cannot_open_enquiries(client):
    register(client)
    assert client.get("/admin/enquiries").status_code == 403
