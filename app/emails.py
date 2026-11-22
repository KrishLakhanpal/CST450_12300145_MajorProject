"""Email and notification templates.

Every event has a default subject and body. The placement cell can change them under Settings, and the
saved text is kept in the EmailTemplate table. Placeholders such as {student_name} are filled in when the
message is sent.
"""
import re

from .extensions import db
from .models import EmailTemplate, Stage

COMMON = ["student_name", "institution", "cell_name", "link"]
DRIVE = ["company", "role", "package", "location", "deadline", "drive_date"]

EVENTS = {
    "new_drive": {
        "title": "New drive posted",
        "help": "Sent to every eligible student when a drive is posted.",
        "placeholders": COMMON + DRIVE,
        "subject": "New drive: {company} is hiring for {role}",
        "body": "Hello {student_name},\n\n{company} is hiring for {role} ({package} LPA, {location}). "
                "You are eligible for this drive.\n\nApply before {deadline}. The drive is on {drive_date}.\n\n"
                "{link}\n\n{cell_name}, {institution}",
    },
    "applied_on_behalf": {
        "title": "Applied on behalf of a student",
        "help": "Sent when the placement cell applies for a student.",
        "placeholders": COMMON + DRIVE,
        "subject": "You have been applied to {company}",
        "body": "Hello {student_name},\n\nThe placement cell has applied to {role} at {company} on your behalf.\n\n"
                "{link}\n\n{cell_name}, {institution}",
    },
    "interview_scheduled": {
        "title": "Interview scheduled",
        "help": "Sent when an interview is scheduled or rescheduled.",
        "placeholders": COMMON + DRIVE + ["round", "date", "time", "duration", "mode", "venue", "meeting_link",
                                         "instructions"],
        "subject": "{company}: {round} on {date} at {time}",
        "body": "Hello {student_name},\n\nYour {round} for {role} at {company} is scheduled.\n\n"
                "Date: {date}\nTime: {time} ({duration} minutes)\nMode: {mode}\nVenue: {venue}\n"
                "Meeting link: {meeting_link}\n\nInstructions: {instructions}\n\n"
                "Please be on time and carry your ID card and resume.\n\n{link}\n\n{cell_name}, {institution}",
    },
    "interview_cancelled": {
        "title": "Interview cancelled",
        "help": "Sent when a scheduled interview is removed.",
        "placeholders": COMMON + DRIVE + ["round", "date", "time"],
        "subject": "{company}: {round} on {date} is cancelled",
        "body": "Hello {student_name},\n\nYour {round} for {role} at {company} on {date} at {time} has been "
                "cancelled. The placement cell will share a new schedule if needed.\n\n{cell_name}, {institution}",
    },
    "interview_result": {
        "title": "Interview result",
        "help": "Sent when the placement cell shares the result of an interview round.",
        "placeholders": COMMON + DRIVE + ["round", "date", "result", "score", "feedback"],
        "subject": "{company}: result of your {round}",
        "body": "Hello {student_name},\n\nThe result of your {round} for {role} at {company} on {date} is out.\n\n"
                "Result: {result}\nScore: {score}\nRemarks: {feedback}\n\n"
                "The placement cell will share the next steps on the portal.\n\n{link}\n\n{cell_name}, {institution}",
    },
    "offer": {
        "title": "Offer details added",
        "help": "Sent when the offer details of a selected student are saved.",
        "placeholders": COMMON + DRIVE + ["offer_package", "designation", "offer_location", "joining_date",
                                         "notes"],
        "subject": "Congratulations! Your offer from {company}",
        "body": "Hello {student_name},\n\nCongratulations on your selection at {company}.\n\n"
                "Designation: {designation}\nPackage: {offer_package} LPA\nLocation: {offer_location}\n"
                "Joining date: {joining_date}\n\n{notes}\n\n{link}\n\n{cell_name}, {institution}",
    },
    "query_reply": {
        "title": "Help desk reply",
        "help": "Sent to a student when the placement cell replies to their query.",
        "placeholders": COMMON + ["subject", "reply"],
        "subject": "Reply to your query: {subject}",
        "body": "Hello {student_name},\n\nThe placement cell has replied to your query \"{subject}\":\n\n{reply}\n\n"
                "{link}\n\n{cell_name}, {institution}",
    },
}

STAGE_PLACEHOLDERS = COMMON + DRIVE + ["stage"]
STAGE_DEFAULTS = {
    "open": ("{company}: {stage}",
             "Hello {student_name},\n\nYour application for {role} at {company} has moved to {stage}.\n\n"
             "Keep an eye on the portal for the next steps.\n\n{link}\n\n{cell_name}, {institution}"),
    "offer": ("Congratulations! You are selected at {company}",
              "Hello {student_name},\n\nCongratulations! You have been selected for {role} at {company}.\n\n"
              "The placement cell will share the offer details soon.\n\n{link}\n\n{cell_name}, {institution}"),
    "rejected": ("Update on your application to {company}",
                 "Hello {student_name},\n\nThank you for applying for {role} at {company}. After careful "
                 "consideration, you have not been selected this time.\n\nDon't lose heart, more drives are "
                 "coming. Keep your profile and resume updated.\n\n{link}\n\n{cell_name}, {institution}"),
}


def stage_key(stage):
    return f"stage:{stage.id}"


def all_templates():
    """Every editable template: (key, title, help, placeholders, default subject, default body)."""
    items = []
    for stage in Stage.ordered():
        subject, body = STAGE_DEFAULTS.get(stage.kind, STAGE_DEFAULTS["open"])
        items.append((stage_key(stage), f"Stage: {stage.name}",
                      f"Sent when an application is moved to {stage.name}.", STAGE_PLACEHOLDERS, subject, body))
    for key, e in EVENTS.items():
        items.append((key, e["title"], e["help"], e["placeholders"], e["subject"], e["body"]))
    return items


def find_template(key):
    for item in all_templates():
        if item[0] == key:
            return item
    return None


def get_text(key):
    """(subject, body) for an event, the saved version if there is one."""
    saved = db.session.get(EmailTemplate, key) if key else None
    if saved:
        return saved.subject, saved.body
    item = find_template(key)
    return (item[4], item[5]) if item else ("{subject}", "{body}")


class _Values(dict):
    def __missing__(self, key):
        return ""


def fill(text, values):
    """Replaces {placeholders}; unknown ones become empty so a typo never breaks sending."""
    return re.sub(r"\{(\w+)\}", lambda m: str(_Values(values)[m.group(1)]), text)


def render(key, values):
    subject, body = get_text(key)
    # lines whose only content was an empty placeholder (e.g. "Venue: ") are removed
    lines = [line for line in fill(body, values).splitlines()
             if not re.fullmatch(r"[\w ]+:\s*", line)]
    return fill(subject, values), re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def unknown_placeholders(text, allowed):
    return sorted({p for p in re.findall(r"\{(\w+)\}", text) if p not in allowed})


SAMPLE_VALUES = {
    "student_name": "Rahul Verma", "institution": "DAV University", "cell_name": "Training & Placement Cell",
    "link": "https://portal.example.com/student/drives/1", "company": "Infosys", "role": "Systems Engineer",
    "package": "5 - 8", "location": "Pune", "deadline": "08 Dec 2026", "drive_date": "15 Dec 2026",
    "stage": "Shortlisted", "round": "Technical interview", "date": "Monday, 14 Dec 2026", "time": "10:30 AM",
    "duration": "30", "mode": "In person", "venue": "Seminar Hall, Block C", "meeting_link": "",
    "instructions": "Carry two copies of your resume and your college ID card.", "offer_package": "6.5",
    "designation": "Systems Engineer", "offer_location": "Pune", "joining_date": "01 Jul 2027",
    "notes": "Submit your documents to the placement cell by 20 Dec.", "subject": "Resume upload problem",
    "reply": "Please upload a PDF under 5 MB. Scanned images cannot be read.", "result": "Cleared",
    "score": "78 / 100", "feedback": "Good problem solving. Work on explaining your approach.",
}

DETAIL_LINE = re.compile(r"([A-Za-z][\w ]{0,30}):\s+(.+)")


def html_blocks(body, link=""):
    """Turns the plain text into paragraphs and 'Label: value' tables for the HTML email."""
    blocks = []
    for chunk in re.split(r"\n\s*\n", body.strip()):
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if not lines or (link and lines == [link]):
            continue  # the link is shown as a button instead
        pairs = [DETAIL_LINE.fullmatch(line) for line in lines]
        if len(lines) > 1 and all(pairs) or (len(lines) == 1 and pairs[0] and len(pairs[0].group(1)) < 16):
            blocks.append({"kind": "details", "rows": [(m.group(1), m.group(2)) for m in pairs]})
        else:
            blocks.append({"kind": "text", "lines": lines})
    return blocks


def html_email(subject, body, link="", button="Open in portal"):
    from flask import render_template

    from .settings import site

    blocks = html_blocks(body, link)
    # the footer already shows the placement cell, so a closing signature line is not repeated
    signature = f"{site()['cell_name']}, {site()['institution']}"
    if blocks and blocks[-1]["kind"] == "text" and blocks[-1]["lines"] == [signature]:
        blocks.pop()
    first_text = next((" ".join(b["lines"]) for b in blocks if b["kind"] == "text"), "")
    return render_template("email/message.html", subject=subject, blocks=blocks, link=link, button=button,
                           site=site(), preheader=first_text[:140])


def preview(key, subject=None, body=None):
    """(subject, plain text, html) of a template filled with sample data. subject/body override the saved text."""
    item = find_template(key)
    allowed = item[3] if item else []
    values = {k: SAMPLE_VALUES.get(k, "") for k in allowed}
    if subject is None:
        subject, body = get_text(key)
    filled_subject = fill(subject, values)
    lines = [line for line in fill(body, values).splitlines() if not re.fullmatch(r"[\w ]+:\s*", line)]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return filled_subject, text, html_email(filled_subject, text, values.get("link", ""))
