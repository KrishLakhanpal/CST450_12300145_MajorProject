import os
from datetime import date

from flask import Flask, render_template

from .config import INSTANCE_DIR, Config
from .extensions import db, login_manager
from .icons import ICONS
from .models import FIELD_TYPES, OPTION_KINDS, STAGE_KINDS, Option, Stage, User
from .security import check_csrf, csrf_token
from .settings import add_missing_columns, copy_old_sections, load_defaults, site, upgrade_stages
from .validation import PASSWORD_RULES

ERROR_MESSAGES = {
    400: "The request could not be processed.",
    403: "You do not have permission to open this page.",
    404: "The page you are looking for does not exist.",
    413: "The file is too large. Maximum upload size is 5 MB.",
    500: "Something went wrong on our side. Please try again.",
}


def create_app(config=Config):
    app = Flask(__name__, instance_path=INSTANCE_DIR)
    app.config.from_object(config)
    if app.config.get("BEHIND_PROXY"):
        # the hosting's proxy handles HTTPS; trust its headers so links in emails start with https://
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["FACES_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from . import admin, auth, cli, helpdesk, main, setup, student

    app.register_blueprint(main.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(student.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(setup.bp)
    app.register_blueprint(helpdesk.bp)
    cli.register(app)

    app.before_request(check_csrf)
    app.jinja_env.globals.update(
        csrf_token=csrf_token, ICONS=ICONS, OPTION_KINDS=OPTION_KINDS,
        FIELD_TYPES=FIELD_TYPES, STAGE_KINDS=STAGE_KINDS, options_for=Option.choices,
        PASSWORD_RULES=PASSWORD_RULES,
    )

    @app.context_processor
    def common():
        today = date.today()
        return {
            "site": site(),
            "errors": {},
            "all_stages": Stage.ordered(),
            "today_year": today.year,
            "today_label": today.strftime("%a, %d %b %Y"),
            "today_iso": today.isoformat(),
        }

    @app.template_filter("date")
    def format_date(value):
        return value.strftime("%d %b %Y") if value else "-"

    @app.template_filter("datetime")
    def format_datetime(value):
        return value.strftime("%d %b %Y, %I:%M %p") if value else "-"

    def error_page(error):
        code = getattr(error, "code", 500) or 500
        message = getattr(error, "description", None) if code == 400 else None
        return render_template(
            "errors.html", code=code, message=message or ERROR_MESSAGES.get(code)
        ), code

    for code in ERROR_MESSAGES:
        app.register_error_handler(code, error_page)

    with app.app_context():
        db.create_all()
        add_missing_columns()
        copy_old_sections()
        load_defaults()
        upgrade_stages()
        create_default_admin(app)

    return app


def create_default_admin(app):
    if User.query.filter_by(role="admin").first() or not app.config["ADMIN_PASSWORD"]:
        return
    admin = User(name=app.config["ADMIN_NAME"], email=app.config["ADMIN_EMAIL"], role="admin")
    admin.set_password(app.config["ADMIN_PASSWORD"])
    db.session.add(admin)
    db.session.commit()
