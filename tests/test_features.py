from datetime import date, datetime, timedelta

from app.extensions import db
from app.mailer import mail_settings
from app.models import Application, Drive, Interview, Option, Ticket, User
from app.stats import placement_summary
from tests.conftest import (PASSWORD, add_drive, login, login_admin, option_id, register, stage_id,
                            upload_resume)
from tests.test_validation import errors_of


def future(days):
    return (date.today() + timedelta(days=days)).isoformat()


def student(app, email="student@test.com"):
    return User.query.filter_by(email=email).one()


def applied(client, app, **drive_fields):
    """Registers a student, applies to a new drive and logs in as admin. Returns (drive_id, application_id)."""
    drive_id = add_drive(app, **drive_fields)
    register(client)
    upload_resume(client)
    client.post(f"/student/drives/{drive_id}/apply")
    client.post("/logout")
    login_admin(client)
    with app.app_context():
        return drive_id, Application.query.one().id


# Email settings inside the portal

def test_email_settings(client, app):
    login_admin(client)
    assert client.get("/admin/settings/email").status_code == 200
    bad = client.post("/admin/settings/email", data={"server": "not a server", "port": "99999",
                                                     "username": "me", "sender": "bad"})
    assert set(errors_of(bad)) == {"server", "port", "sender", "password"}

    client.post("/admin/settings/email", data={"server": "smtp-relay.brevo.com", "port": "587", "use_tls": "1",
                                               "username": "abc@smtp-brevo.com", "password": "secret-key",
                                               "sender": "Placement Cell <cell@test.com>"})
    with app.app_context():
        settings = mail_settings()
        assert settings["server"] == "smtp-relay.brevo.com" and settings["password"] == "secret-key"
        assert settings["sender"] == "Placement Cell <cell@test.com>"

    client.post("/admin/settings/email", data={"server": "smtp.gmail.com", "port": "587", "username": "abc",
                                               "password": "", "sender": "cell@test.com"})
    with app.app_context():
        assert mail_settings()["password"] == "secret-key"
        assert mail_settings()["use_tls"] is False

    client.post("/admin/settings/email/disable")
    with app.app_context():
        assert mail_settings()["server"] == ""


def test_students_cannot_change_email_settings(client):
    register(client)
    assert client.get("/admin/settings/email").status_code == 403


# Sections and branches linked to their parents

def test_section_is_typed_by_the_student(client, app):
    for bad in ["", "A@", "-A", "x" * 21]:
        response = register(client, extra={"section": bad})
        assert "section" in errors_of(response), bad
    assert register(client, extra={"section": " cse-1 "}).status_code == 302
    with app.app_context():
        user = student(app)
        assert user.section_name == "CSE-1" and "(CSE-1)" in user.course
    page = client.get("/student/profile").data.decode()
    assert 'name="section" value="CSE-1"' in page


def test_old_dropdown_sections_are_copied(app):
    from app.settings import copy_old_sections
    with app.app_context():
        old = Option(kind="legacy_section", name="b")
        db.session.add(old)
        db.session.flush()
        user = User(name="Old Student", email="old@test.com", password_hash="x", section_id=old.id)
        db.session.add(user)
        db.session.commit()
        copy_old_sections()
        assert db.session.get(User, user.id).section_name == "B"


def test_branch_follows_the_department(client, app):
    login_admin(client)
    cse = option_id(app, "branch", "CSE")
    management = option_id(app, "department", "Management")
    computer = option_id(app, "department", "Computer Science & Engineering")
    client.post(f"/admin/settings/lists/option/{cse}/links", data={"parents": [str(computer)]})
    with app.app_context():
        assert [p.name for p in db.session.get(Option, cse).parents] == ["Computer Science & Engineering"]
    assert b"Computer Science &amp; Engineering" in client.get("/admin/settings/lists/branch").data
    client.post("/logout")
    response = register(client, branch="CSE", extra={"department": str(management)})
    assert "CSE is not a branch of Management" in errors_of(response)["branch"]
    assert register(client, branch="CSE", extra={"department": str(computer)}).status_code == 302


# Package ranges and offers

def test_package_range(client, app):
    login_admin(client)
    data = {"company": "Globex", "role": "Analyst", "package": "5", "package_max": "8",
            "job_type": option_id(app, "job_type", "Full-time"), "deadline": future(5), "drive_date": future(9)}
    bad = client.post("/admin/drives/new", data={**data, "package_max": "4"})
    assert "package_max" in errors_of(bad)
    client.post("/admin/drives/new", data=data)
    with app.app_context():
        drive = Drive.query.one()
        assert drive.package_label == "5 - 8" and drive.top_package == 8
    client.post("/logout")
    assert b"5 - 8" in client.get("/drives").data


def test_offer_details(client, app):
    _, app_id = applied(client, app, package=5.0, package_max=8.0)
    response = client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Selected")})
    assert response.headers["Location"].endswith(f"/admin/applications/{app_id}/offer")
    assert client.get(f"/admin/applications/{app_id}/offer").status_code == 200

    bad = client.post(f"/admin/applications/{app_id}/offer", data={"offer_package": "0", "joining_date": "soon"})
    assert set(errors_of(bad)) == {"offer_package", "joining_date"}
    client.post(f"/admin/applications/{app_id}/offer", data={
        "offer_package": "7.2", "offer_designation": "Associate Engineer", "offer_location": "Pune",
        "joining_date": future(200), "offer_notes": "Bring your documents."})
    with app.app_context():
        application = db.session.get(Application, app_id)
        assert application.offer_package == 7.2 and application.final_package == 7.2
        titles = [n.title for n in application.student.notifications]
        assert "Congratulations! Your offer from Acme" in titles
        assert placement_summary()["highest"] == 7.2
    csv_text = client.get(f"/admin/drives/{application.drive_id}/export").data.decode()
    assert "Offered Package (LPA)" in csv_text and "Associate Engineer" in csv_text

    client.post("/logout")
    login(client, "student@test.com", PASSWORD)
    page = client.get(f"/student/drives/{application.drive_id}").data.decode()
    assert "Your offer" in page and "7.2 LPA" in page


# Interviews

def interview_data(**changes):
    data = {"round_name": "Technical round", "mode": "In person", "date": future(3), "time": "10:30",
            "duration": "30", "venue": "Seminar Hall", "meeting_link": "", "instructions": "Carry your ID card."}
    data.update(changes)
    return data


def test_schedule_interview(client, app):
    drive_id, app_id = applied(client, app)
    bad = client.post(f"/admin/applications/{app_id}/interviews", data=interview_data(
        date=(date.today() - timedelta(days=1)).isoformat(), time="25:00", venue="", round_name="X"))
    assert set(errors_of(bad)) == {"date", "time", "venue", "round_name"}
    online = client.post(f"/admin/applications/{app_id}/interviews", data=interview_data(mode="Online", venue=""))
    assert "meeting_link" in errors_of(online)

    client.post(f"/admin/applications/{app_id}/interviews", data=interview_data())
    with app.app_context():
        interview = Interview.query.one()
        assert interview.scheduled_at.strftime("%H:%M") == "10:30"
        note = student(app).notifications[0]
        assert note.title.startswith("Acme: Technical round on") and "Seminar Hall" in note.message
        interview_id = interview.id

    client.post(f"/admin/interviews/{interview_id}/edit", data=interview_data(time="14:00", mode="Online", venue="",
                                                                             meeting_link="https://meet.google.com/x"))
    with app.app_context():
        assert db.session.get(Interview, interview_id).meeting_link == "https://meet.google.com/x"

    client.post("/logout")
    login(client, "student@test.com", PASSWORD)
    assert b"Technical round" in client.get("/student/").data
    assert b"Join meeting" in client.get(f"/student/drives/{drive_id}").data
    client.post("/logout")

    login_admin(client)
    client.post(f"/admin/interviews/{interview_id}/delete")
    with app.app_context():
        assert Interview.query.count() == 0
        assert "cancelled" in student(app).notifications[0].title


def test_bulk_schedule_gives_time_slots(client, app):
    drive_id = add_drive(app, min_cgpa=0, max_backlogs=5)
    for i, cgpa in enumerate(["8", "7", "9"]):
        register(client, email=f"s{i}@test.com", roll=f"R00{i}", cgpa=cgpa)
        upload_resume(client)
        client.post(f"/student/drives/{drive_id}/apply")
        client.post("/logout")
    login_admin(client)
    assert client.get(f"/admin/drives/{drive_id}/schedule").status_code == 200
    with app.app_context():
        ids = [str(a.id) for a in Application.query.all()]
    none = client.post(f"/admin/drives/{drive_id}/schedule", data=interview_data(gap="20"))
    assert "application_ids" in errors_of(none)
    client.post(f"/admin/drives/{drive_id}/schedule", data={**interview_data(gap="20"), "application_ids": ids})
    with app.app_context():
        times = sorted(i.scheduled_at for i in Interview.query.all())
        assert len(times) == 3
        assert times[1] - times[0] == timedelta(minutes=20) and times[2] - times[1] == timedelta(minutes=20)
        assert times[0] == datetime.combine(date.today() + timedelta(days=3), datetime.strptime("10:30", "%H:%M").time())


# Help desk

def test_help_desk_flow(client, app):
    register(client)
    assert client.get("/help").status_code == 200
    bad = client.post("/help", data={"subject": "Hi", "category": "Unknown", "message": "short"})
    assert set(errors_of(bad)) == {"subject", "category", "message"}
    client.post("/help", data={"subject": "Resume upload problem", "category": "Technical problem",
                               "message": "My PDF resume does not upload."})
    with app.app_context():
        ticket = Ticket.query.one()
        assert ticket.status == "Open" and len(ticket.messages) == 1
        admin = User.query.filter_by(role="admin").first()
        assert admin.notifications[0].title == "New query: Resume upload problem"
        ticket_id = ticket.id
    client.post("/logout")

    login_admin(client)
    inbox = client.get("/admin/inbox").data.decode()
    assert "Resume upload problem" in inbox
    client.post(f"/help/{ticket_id}/reply", data={"body": "Please upload a PDF under 5 MB."})
    with app.app_context():
        assert db.session.get(Ticket, ticket_id).status == "Answered"
        assert student(app).notifications[0].title == "Reply to your query: Resume upload problem"
    client.post("/logout")

    login(client, "student@test.com", PASSWORD)
    assert b"Please upload a PDF under 5 MB." in client.get(f"/help/{ticket_id}").data
    client.post(f"/help/{ticket_id}/reply", data={"body": "Thanks, it works now."})
    with app.app_context():
        assert db.session.get(Ticket, ticket_id).status == "Open"
    client.post(f"/help/{ticket_id}/status", data={"status": "Closed"})
    client.post(f"/help/{ticket_id}/reply", data={"body": "One more thing"})
    with app.app_context():
        ticket = db.session.get(Ticket, ticket_id)
        assert ticket.status == "Closed" and len(ticket.messages) == 3
    assert client.post(f"/help/{ticket_id}/status", data={"status": "Open"}).status_code == 400
    assert client.get("/admin/inbox").status_code == 403
    client.post("/logout")

    register(client, email="other@test.com", roll="R0002")
    assert client.get(f"/help/{ticket_id}").status_code == 404


# Email templates

def test_stage_email_template(client, app):
    _, app_id = applied(client, app)
    with app.app_context():
        key = f"stage:{stage_id(app, 'Shortlisted')}"
    assert client.get("/admin/settings/templates").status_code == 200
    assert client.get(f"/admin/settings/templates/{key}").status_code == 200
    bad = client.post(f"/admin/settings/templates/{key}", data={"subject": "Hi {studnt}", "body": "Hello there {x}"})
    assert set(errors_of(bad)) == {"subject", "body"}
    client.post(f"/admin/settings/templates/{key}", data={
        "subject": "Good news from {company}", "body": "Dear {student_name}, you are {stage} for {role}."})
    client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Shortlisted")})
    with app.app_context():
        note = student(app).notifications[0]
        assert note.title == "Good news from Acme"
        assert note.message == "Dear Test Student, you are Shortlisted for Developer."
    client.post(f"/admin/settings/templates/{key}/reset")
    client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Applied")})
    client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Shortlisted")})
    with app.app_context():
        assert student(app).notifications[0].title == "Acme: Shortlisted"
    assert client.get("/admin/settings/templates/nope").status_code == 404


# Scheduling after a stage change, round results

def test_moving_to_interview_stage_opens_scheduling(client, app):
    _, app_id = applied(client, app)
    response = client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Interview")})
    assert response.headers["Location"].endswith(f"/admin/applications/{app_id}/interviews?moved=1")
    page = client.get(f"/admin/applications/{app_id}/interviews?moved=1").data.decode()
    assert "is now in Interview" in page and "Skip for now" in page
    shortlisted = client.post(f"/admin/applications/{app_id}/status", data={"stage": stage_id(app, "Shortlisted")})
    assert "interviews" not in shortlisted.headers["Location"]


def test_round_results(client, app):
    drive_id, app_id = applied(client, app)
    client.post(f"/admin/applications/{app_id}/interviews", data=interview_data())
    client.post(f"/admin/applications/{app_id}/interviews", data=interview_data(round_name="HR round", time="15:00"))
    with app.app_context():
        first, second = Interview.query.order_by(Interview.scheduled_at).all()
        assert first.outcome == "Pending"
        first_id, second_id = first.id, second.id
        notes_before = len(student(app).notifications)

    client.post(f"/admin/interviews/{first_id}/result", data={"result": "Pending", "share": "1"})
    client.post(f"/admin/interviews/{first_id}/result", data={"result": "Cleared", "score": "120"})
    with app.app_context():
        assert db.session.get(Interview, first_id).outcome == "Pending"

    client.post(f"/admin/interviews/{first_id}/result", data={"result": "Cleared", "score": "78",
                                                            "feedback": "Strong basics."})
    with app.app_context():
        interview = db.session.get(Interview, first_id)
        assert interview.outcome == "Cleared" and interview.score == 78 and not interview.result_shared
        assert len(student(app).notifications) == notes_before

    client.post(f"/admin/interviews/{first_id}/result", data={"result": "Cleared", "score": "78",
                                                            "feedback": "Strong basics.", "share": "1"})
    client.post(f"/admin/interviews/{second_id}/result", data={"result": "On hold"})
    with app.app_context():
        note = student(app).notifications[0]
        assert note.title == "Acme: result of your Technical round"
        assert "Cleared" in note.message and "78 / 100" in note.message
    client.post("/logout")
    login(client, "student@test.com", PASSWORD)
    page = client.get(f"/student/drives/{drive_id}").data.decode()
    assert "Strong basics." in page and "On hold" not in page


# Designed emails and previews

def test_html_email_layout(app):
    from app import emails
    with app.test_request_context():
        body = ("Hello Rahul,\n\nYour round is scheduled.\n\nDate: Monday\nTime: 10:30 AM\nVenue: Hall 1\n\n"
                "https://portal.test/x\n\nPlacement Cell")
        html = emails.html_email("Interview scheduled", body, "https://portal.test/x")
        assert "Interview scheduled" in html and 'href="https://portal.test/x"' in html
        assert "Open in portal" in html and "Hall 1" in html
        blocks = emails.html_blocks(body, "https://portal.test/x")
        assert [b["kind"] for b in blocks] == ["text", "text", "details", "text"]
        assert blocks[2]["rows"][0] == ("Date", "Monday")


def test_template_preview(client, app):
    login_admin(client)
    page = client.get("/admin/settings/templates").data.decode()
    assert 'data-preview="/admin/settings/templates/new_drive/preview"' in page
    preview = client.get("/admin/settings/templates/new_drive/preview").data.decode()
    assert "Infosys" in preview and "Rahul Verma" in preview and "Open in portal" in preview
    live = client.post("/admin/settings/templates/new_drive/preview",
                       data={"subject": "Hiring at {company}", "body": "Hi {student_name}\n\nVenue: {venue}"})
    assert "Hiring at Infosys" in live.data.decode()
    assert client.get("/admin/settings/templates/nope/preview").status_code == 404
    edit_page = client.get("/admin/settings/templates/new_drive").data.decode()
    assert 'id="live-preview"' in edit_page and "data-insert" in edit_page
