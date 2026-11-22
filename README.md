# DAV Placement Portal

Campus placement management system for DAV University, Jalandhar.

Students register, check their eligibility for company drives, upload a resume and apply. Each
application gets a resume match score based on the skills the company asked for. The placement
cell posts drives, reviews applicants, updates their status, exports lists and tracks placement
statistics. A desktop kiosk verifies shortlisted students by face before their interview.

## Tech stack

| Part | Used |
| --- | --- |
| Backend | Python 3.12, Flask 3 |
| Database | SQLite with Flask-SQLAlchemy |
| Authentication | Flask-Login, Werkzeug password hashing |
| Frontend | Jinja2 templates, HTML, CSS, plain JavaScript |
| Resume parsing | python-docx, PyPDF2 |
| Check-in kiosk | Tkinter, OpenCV (Haar cascade + LBPH), NumPy |
| Tests | pytest |

## Project structure

```
DAV_Placement_Portal/
├── app/
│   ├── __init__.py        app factory, error pages, default admin
│   ├── config.py          settings
│   ├── extensions.py      database and login manager
│   ├── models.py          User, Drive, Application
│   ├── auth.py            login, register, logout, change password
│   ├── student.py         student dashboard, drives, applications, profile
│   ├── admin.py           admin dashboard, drives, applicants, students, analytics
│   ├── main.py            home page and protected file downloads
│   ├── resume_matcher.py  resume text extraction and skill matching
│   ├── security.py        CSRF protection, safe redirects
│   ├── utils.py           form validation and file uploads
│   ├── cli.py             seed and create-admin commands
│   ├── templates/
│   └── static/
├── kiosk/
│   ├── checkin.py         Tkinter check-in window
│   └── face.py            face registration and verification
├── tests/
├── instance/              database and uploaded files (created on first run)
├── run.py
├── run.bat
└── requirements.txt
```

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt     # includes the kiosk and test packages
```

## Run

```powershell
flask --app run seed     # optional: loads demo drives and students
python run.py
```

Open http://127.0.0.1:5000. On Windows you can also double-click `run.bat`, which sets
everything up on first use.

| Account | Email | Password |
| --- | --- | --- |
| Admin | admin@davuniversity.in | admin123 |
| Demo student (after seed) | aman@davuniversity.in | student123 |

Change the admin password from Profile > Change password after the first login.

### Settings

Set these as environment variables when needed:

| Variable | Default |
| --- | --- |
| `SECRET_KEY` | development key, change it for deployment |
| `DATABASE_URL` | `sqlite:///instance/placement.db` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | used to create the first admin |
| `HOST`, `PORT` | `127.0.0.1`, `5000` |
| `FLASK_DEBUG` | `0` |

Create more admins with `flask --app run create-admin`.

### Email (password reset and notifications)

Notifications always appear in the portal (bell icon). To also send them by email, and to make the
"Forgot password?" link work, set these environment variables before starting the portal:

| Variable | Example |
| --- | --- |
| `MAIL_SERVER` | `smtp.gmail.com` |
| `MAIL_PORT` | `587` |
| `MAIL_USERNAME` | `placementcell@gmail.com` |
| `MAIL_PASSWORD` | an app password, not the normal account password |
| `MAIL_SENDER` | `Placement Cell <placementcell@gmail.com>` |

Without `MAIL_SERVER`, the admin can still set a new password for a student from the student's page.

### Configuring the portal

Everything specific to an institution is managed by the admin under **Settings**: institution details,
an optional required email domain for students, programmes, departments, branches, sections, batches,
job types, application stages, extra profile fields and admin accounts. Each drive can also have its
own application questions.

## Interview check-in kiosk

```powershell
python -m kiosk.checkin
```

Pick a drive and a shortlisted student, then:

1. **Register face** captures 15 face samples from the webcam.
2. **Verify and check in** compares the live face with the samples using LBPH and marks the
   student as checked in. A shortlisted student is moved to Interview.

The check-in time shows on the admin's student page and in the CSV export.

## Tests

```powershell
python -m pytest
```

## Workflow

1. The admin posts a drive with package, eligibility rules (CGPA, backlogs, branches), skills
   and dates.
2. A student registers, uploads a resume and sees which drives they are eligible for.
3. The student applies. The portal blocks closed or ineligible drives and calculates the
   resume match score.
4. The admin reviews applicants sorted by match score and moves them through Shortlisted,
   Interview, Selected or Rejected.
5. On interview day, shortlisted students check in at the kiosk.
6. The analytics page shows placement rate, offers and packages, and results by branch.

## Deploying on PythonAnywhere (free)

1. Create a free account at https://www.pythonanywhere.com.
2. Open a **Bash console** and run (use your own GitHub repository address):
   ```bash
   git clone https://github.com/<you>/dav-placement-portal.git
   cd dav-placement-portal
   python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/flask --app run create-admin      # choose your admin email and password
   ```
3. On the **Web** tab: *Add a new web app* > *Manual configuration* > *Python 3.12*. Then set
   - **Virtualenv:** `/home/<you>/dav-placement-portal/.venv`
   - **Static files:** URL `/static/` > directory `/home/<you>/dav-placement-portal/app/static`
   - **WSGI configuration file:** replace its content with `deploy/pythonanywhere_wsgi.py` (put your username in).
   - **Force HTTPS:** on.
4. Click **Reload**. The portal is live at `https://<you>.pythonanywhere.com`.
5. Log in, open **Settings** and fill in your institution details and email (SMTP) settings.

To update the site later: `git pull` in the Bash console, then **Reload** on the Web tab.

Notes: the free plan only allows outgoing email through Gmail's SMTP server (`smtp.gmail.com` with an
App Password). The database, resumes and photos live in the `instance/` folder on the server, so back it up
from the Files tab now and then. Free web apps must be extended once every three months from the Web tab.
