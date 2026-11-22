from collections import Counter
from datetime import date

from .extensions import db
from .models import Application, Drive, Option, Stage, User


def placed_student_ids():
    rows = (db.session.query(Application.student_id).join(Stage)
            .filter(Stage.kind == "offer").distinct())
    return {r[0] for r in rows}


def placement_summary():
    students = User.query.filter_by(role="student").count()
    placed = len(placed_student_ids())
    offers = [a.final_package for a in Application.query.join(Stage).filter(Stage.kind == "offer")]
    return {
        "students": students,
        "placed": placed,
        "rate": round(placed * 100 / students) if students else 0,
        "offers": len(offers),
        "highest": max(offers) if offers else 0,
        "average": round(sum(offers) / len(offers), 2) if offers else 0,
        "companies": db.session.query(Drive.company).distinct().count(),
        "open_drives": Drive.query.filter(Drive.deadline >= date.today()).count(),
        "applications": Application.query.count(),
    }


def stage_segments(applications=None):
    """Count and start/end percentage of each stage, used by the donut chart."""
    apps = Application.query.all() if applications is None else applications
    counts = Counter(a.stage_id for a in apps)
    total = len(apps)
    segments, start = [], 0
    for stage in Stage.ordered():
        share = counts[stage.id] * 100 / total if total else 0
        segments.append({"stage": stage, "count": counts[stage.id], "start": start, "end": start + share})
        start += share
    return segments, total


def option_rows(kind):
    """Registered and placed students for each programme, branch or batch."""
    attr = f"{kind}_id"
    students = User.query.filter_by(role="student").all()
    placed = placed_student_ids()
    rows = []
    for option in Option.query.filter_by(kind=kind).order_by(Option.position, Option.name):
        members = [s for s in students if getattr(s, attr) == option.id]
        if members:
            count = sum(1 for s in members if s.id in placed)
            rows.append({"name": option.name, "total": len(members), "placed": count,
                         "rate": round(count * 100 / len(members))})
    return rows
