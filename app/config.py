import os
import secrets

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")


def secret_key():
    """SECRET_KEY from the environment, otherwise a random key created once and kept in instance/secret_key."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(INSTANCE_DIR, "secret_key")
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


class Config:
    SECRET_KEY = secret_key()
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(INSTANCE_DIR, "placement.db")
    )
    UPLOAD_FOLDER = os.path.join(INSTANCE_DIR, "uploads")
    FACES_FOLDER = os.path.join(INSTANCE_DIR, "faces")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    CSRF_ENABLED = True

    # cookies: never readable by scripts; only sent over HTTPS when SECURE_COOKIES=1 (set this on the server)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SECURE_COOKIES") == "1"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_HTTPONLY = True
    BEHIND_PROXY = os.environ.get("BEHIND_PROXY") == "1"  # hosting that runs the app behind HTTPS proxy
    PASSWORD_HASH_METHOD = "scrypt"
    RESET_LINK_HOURS = 1

    # Email (optional). Without MAIL_SERVER, notifications stay in the portal only.
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "1") == "1"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_SENDER = os.environ.get("MAIL_SENDER", "")

    ADMIN_NAME = "Placement Cell"
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@davuniversity.in")
    # on a public server (BEHIND_PROXY=1) no default admin is made; create one with: flask --app run create-admin
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "" if os.environ.get("BEHIND_PROXY") == "1" else "admin123")


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    CSRF_ENABLED = False
    PASSWORD_HASH_METHOD = "pbkdf2:sha256:1000"  # fast hashing keeps the tests quick
