import uuid
from datetime import date, timedelta

import click

from .extensions import db
from .models import Application, Drive, Option, ProfileField, Stage, User
from .resume_matcher import match_skills
from .utils import upload_path

# company, role, job type, package, location, min cgpa, backlogs, programmes, branches, skills, days to deadline
DEMO_DRIVES = [
    ("Infosys", "Systems Engineer", "Full-time", 4.5, "Pune", 6.5, 0, [], [],
     "java, python, sql, oop, communication", 20),
    ("TCS", "Software Engineer Trainee", "Full-time", 4.0, "Chandigarh", 6.0, 1, ["B.Tech", "MCA"],
     ["CSE", "CSE (AI & ML)", "IT", "ECE"], "java, python, sql, data structures, algorithms", 12),
    ("Wipro", "Project Engineer", "Full-time", 3.8, "Bengaluru", 6.0, 2, [], [],
     "c++, java, sql, testing, linux", 6),
    ("Amazon", "SDE Intern", "Internship + PPO", 18.0, "Hyderabad", 8.0, 0, ["B.Tech"],
     ["CSE", "CSE (AI & ML)", "IT"], "data structures, algorithms, java, system design, aws", 25),
    ("Deloitte", "Business Analyst", "Full-time", 7.0, "Gurugram", 6.5, 0, ["MBA", "BBA", "B.Com"], [],
     "excel, sql, communication, presentation, analytics", 30),
    ("Maruti Suzuki", "Graduate Engineer Trainee", "Full-time", 6.0, "Gurugram", 6.5, 0, ["B.Tech"],
     ["ME", "EE", "ECE"], "autocad, manufacturing, quality control, communication", -5),
]

# name, roll no, programme, branch, cgpa, backlogs, skills
DEMO_STUDENTS = [
    ("Aman Sharma", "12200101", "B.Tech", "CSE", 8.6, 0, "Python, Java, SQL, data structures, algorithms, Git, AWS"),
    ("Priya Verma", "12200102", "B.Tech", "CSE (AI & ML)", 9.1, 0, "Python, machine learning, SQL, Django, Git"),
    ("Rohit Kumar", "12200103", "MCA", "IT", 7.2, 1, "Java, C++, SQL, Linux, testing, communication"),
    ("Simran Kaur", "12200104", "B.Tech", "ECE", 7.8, 0, "C++, Python, embedded systems, communication, SQL"),
    ("Karan Mehta", "12200105", "B.Tech", "ME", 6.9, 0, "AutoCAD, manufacturing, quality control, communication"),
    ("Neha Gupta", "12200106", "MBA", "Management", 7.4, 0, "Excel, SQL, communication, presentation, analytics"),
]


def option(kind, name):
    found = Option.query.filter_by(kind=kind, name=name).first()
    if not found:
        found = Option(kind=kind, name=name, position=Option.query.filter_by(kind=kind).count())
        db.session.add(found)
    return found


def register(app):
    @app.cli.command("seed")
    def seed():
        """Load demo drives, students and applications."""
        if Drive.query.first() or User.query.filter_by(role="student").first():
            click.echo("Database already has data. Skipping seed.")
            return

        today = date.today()
        batch = option("batch", str(today.year + 1))
        drives = []
        for (company, role, job, pkg, loc, cgpa, backlogs, programs, branches, skills, days) in DEMO_DRIVES:
            drives.append(Drive(
                company=company, role=role, job_type=option("job_type", job), package=pkg, location=loc,
                min_cgpa=cgpa, max_backlogs=backlogs, skills=skills,
                programs=[option("program", p) for p in programs],
                branches=[option("branch", b) for b in branches],
                description=f"{company} is hiring for the role of {role} through campus recruitment.",
                deadline=today + timedelta(days=days),
                drive_date=today + timedelta(days=days + 7),
            ))
        db.session.add_all(drives)

        students = []
        fields = ProfileField.active_fields()
        for name, roll, program, branch, cgpa, backlogs, skills in DEMO_STUDENTS:
            first = name.split()[0].lower()
            student = User(name=name, roll_no=roll, email=f"{first}@davuniversity.in", cgpa=cgpa,
                           backlogs=backlogs, program=option("program", program),
                           branch=option("branch", branch), batch=batch)
            student.set_password("student123")
            student.resume_text = f"{name}\n{program} {branch}\nSkills: {skills}"
            student.resume = f"{uuid.uuid4().hex}.txt"
            student.resume_name = f"{first}_resume.txt"
            with open(upload_path(student.resume), "w", encoding="utf-8") as f:
                f.write(student.resume_text)
            for i, field in enumerate(fields):
                if field.field_type == "number":
                    student.set_field_value(field, str(round(70 + cgpa * 2 + i, 1)))
            students.append(student)
        db.session.add_all(students)

        stages = Stage.ordered()
        count = 0
        for i, student in enumerate(students):
            for j, drive in enumerate(drives):
                # leave a few open drives unapplied so students have something to apply to
                if drive.is_eligible(student) and (i + j) % 3 != 2:
                    score, matched = match_skills(student.resume_text, drive.skill_list)
                    db.session.add(Application(
                        student=student, drive=drive, match_score=score,
                        matched_skills=", ".join(matched), stage=stages[(i + count) % len(stages)],
                    ))
                    count += 1
        db.session.commit()
        click.echo(f"Added {len(drives)} drives, {len(students)} students and {count} applications.")
        click.echo("Student login: aman@davuniversity.in / student123")

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin(name, email, password):
        """Create an additional admin account."""
        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            click.echo("A user with this email already exists.")
            return
        admin = User(name=name, email=email, role="admin")
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Admin {email} created.")
