"""Settings. Everything that differs between PCs comes from environment variables that start with ERP_.

ERP_DEMO=1        made-up people, sign-in with one click, only reachable from this PC
ERP_DATA          folder for the database, videos and handed-in files (default: data/erp in the repository, never uploaded)
ERP_DATABASE_URL  postgresql://user:password@host:5432/name; without it a SQLite file in ERP_DATA is used
ERP_HOSTS         names under which the ERP is reached, separated by commas
ERP_HTTPS=1       the ERP is behind HTTPS, so cookies are only sent that way
"""

import os
import secrets
from pathlib import Path
from urllib.parse import unquote, urlsplit

BASE_DIR = Path(__file__).resolve().parent.parent
DEMO = os.environ.get("ERP_DEMO") == "1"
DEBUG = os.environ.get("ERP_DEBUG") == "1"
HTTPS = os.environ.get("ERP_HTTPS") == "1"
LOCAL = ["localhost", "127.0.0.1", "[::1]"]
DATA = Path(os.environ.get("ERP_DATA") or BASE_DIR.parent / "data" / ("erp_demo" if DEMO else "erp"))
DATA.mkdir(parents=True, exist_ok=True)


def secret_key() -> str:
    if key := os.environ.get("ERP_SECRET_KEY"):
        return key
    file = DATA / "secret_key.txt"
    try:
        with file.open("x", encoding="utf-8") as new:
            new.write(secrets.token_urlsafe(50))
        file.chmod(0o600)
    except FileExistsError:
        pass
    return file.read_text(encoding="utf-8").strip()


SECRET_KEY = secret_key()
# The demo lets anyone in as any made-up person, so it never answers to another PC.
ALLOWED_HOSTS = LOCAL if DEMO else LOCAL + [name.strip() for name in os.environ.get("ERP_HOSTS", "").split(",") if name.strip()]
CSRF_TRUSTED_ORIGINS = [f"https://{name}" for name in ALLOWED_HOSTS if HTTPS and name not in LOCAL]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "campus",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "campus.middleware.SafePages",
    "campus.middleware.SignedIn",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "campus.middleware.page_basics",
            ]
        },
    }
]


def database() -> dict:
    if url := os.environ.get("ERP_DATABASE_URL"):
        parts = urlsplit(url)
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parts.path.lstrip("/"),
            "USER": unquote(parts.username or ""),
            "PASSWORD": unquote(parts.password or ""),
            "HOST": parts.hostname or "",
            "PORT": parts.port or "",
            "CONN_MAX_AGE": 60,
        }
    return {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA / "erp.sqlite3",
        # IMMEDIATE takes the write lock at the start, so two writers wait for each other and don't fail.
        "OPTIONS": {
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }


DATABASES = {"default": database()}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "campus.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

SESSION_COOKIE_AGE = 12 * 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = HTTPS
SESSION_COOKIE_NAME = "erp_demo_session" if DEMO else "erp_session"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 30 * 86400

LANGUAGE_CODE = "en-gb"
TIME_ZONE = os.environ.get("ERP_TIME_ZONE", "Asia/Kolkata")
USE_TZ = True
USE_I18N = False
FORMAT_MODULE_PATH = "config.formats"

STATIC_URL = "static/"
STATIC_ROOT = DATA / "static"
STATIC_ROOT.mkdir(exist_ok=True)
WHITENOISE_USE_FINDERS = True
MEDIA_ROOT = DATA / "files"  # never served directly: every file goes through a page that checks who is asking
FILE_UPLOAD_PERMISSIONS = 0o600

# Rules that the research may still change
VIDEO_VOICE = "by-lesson"
VIDEO_MODELS = os.environ.get("ERP_VIDEO_MODELS", "1")  # raise it when better models should make new videos
LEASE_MINUTES = 5  # a worker that is silent for longer has stopped, and its job goes back to the queue
JOB_ATTEMPTS = 3
SEEN_IS_FULL = 0.9  # this share of a video counts as all of it
FASTEST_SPEED = 2.0
WATCH_SEEN_SHARE = 0.7  # of the watching marks: how much was seen; the rest is for keeping to the plan
LARGEST_FILE = 50 * 1024 * 1024
LARGEST_VIDEO = 2 * 1024**3
HAND_IN_TYPES = "pdf docx pptx xlsx odt txt md csv zip png jpg jpeg mp4 mp3 py ipynb java c cpp".split()
DATA_UPLOAD_MAX_NUMBER_FIELDS = 5000

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
