"""One app, local SQLite by default. Production requires explicit configuration."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PRODUCTION = os.getenv("MIDZI_ENV") == "production"
OWNER_PREVIEW = os.getenv("MIDZI_ENV") == "owner"
DEBUG = False

if PRODUCTION:
    SECRET_KEY = os.environ["MIDZI_SECRET_KEY"]
    ALLOWED_HOSTS = os.environ["MIDZI_HOSTS"].split(",")
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["PGDATABASE"],
        "USER": os.environ["PGUSER"],
        "HOST": os.environ["PGHOST"],
        "PORT": os.environ.get("PGPORT", "5432"),
        "PASSWORD": os.environ["PGPASSWORD"],
    }}
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 86400
    # The sole upstream must replace this header with the actual client protocol.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
else:
    # No implicit access to the owner's database from development commands.
    owner_path = BASE_DIR / "private-data"
    path = owner_path if OWNER_PREVIEW else BASE_DIR / ".uv-cache"
    owner_db = (owner_path / "midzi.sqlite3").resolve()
    default_db = owner_db if OWNER_PREVIEW else path / "development.sqlite3"
    database = Path(os.environ.get("MIDZI_DB", default_db)).resolve()
    if OWNER_PREVIEW:
        if database != owner_db or not database.is_file() or not (path / "development.key").is_file():
            raise RuntimeError("The verified owner database and key must already exist.")
    elif database == owner_db:
        raise RuntimeError("Owner database requires explicit owner preview mode.")
    path.mkdir(exist_ok=True, mode=0o700)
    key = path / "development.key"
    if not key.exists():
        key.write_text(secrets.token_urlsafe(64))
        key.chmod(0o600)
    SECRET_KEY = key.read_text()
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": database,
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
    }}

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "families",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "midzi.middleware.private_responses",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "midzi.urls"
WSGI_APPLICATION = "midzi.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + validator}
    for validator in ("UserAttributeSimilarityValidator", "MinimumLengthValidator",
                      "CommonPasswordValidator", "NumericPasswordValidator")
]
LOGIN_URL = "sign-in"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "sign-in"
SESSION_COOKIE_NAME = "midzi_session" if PRODUCTION or OWNER_PREVIEW else "midzi_dev_session"
CSRF_COOKIE_NAME = "midzi_csrf" if PRODUCTION or OWNER_PREVIEW else "midzi_dev_csrf"
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/assets/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets"]
WHITENOISE_USE_FINDERS = WHITENOISE_AUTOREFRESH = not PRODUCTION

# The production origin comes from deployment configuration, never an email form.
if PRODUCTION:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ["MIDZI_SMTP_HOST"]
    EMAIL_PORT = int(os.getenv("MIDZI_SMTP_PORT", "587"))
    EMAIL_USE_TLS = True
    EMAIL_HOST_USER = os.getenv("MIDZI_SMTP_USER", "")
    EMAIL_HOST_PASSWORD = os.getenv("MIDZI_SMTP_PASSWORD", "")
    EMAIL_TIMEOUT = 8
    DEFAULT_FROM_EMAIL = os.environ["MIDZI_FROM_EMAIL"]
    INVITATION_ORIGIN = "https://" + ALLOWED_HOSTS[0]
else:
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = os.environ.get("MIDZI_OUTBOX", path / "outbox")
    DEFAULT_FROM_EMAIL = "Midzi <noreply@midzi.test>"
    INVITATION_ORIGIN = None
