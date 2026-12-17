import os
import secrets
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'habits.db'}")

# Signs the session cookie. On a server set SECRET_KEY in the environment;
# without it a random key is made on every start and everybody is logged out
# on restart.
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)

# How long a login lasts: two weeks, after that the browser drops the cookie.
SESSION_MAX_AGE = 14 * 24 * 60 * 60

# The "Secure" flag of the cookie: only send it over HTTPS. Off locally (the
# service runs over HTTP), on automatically on Render, and it can be forced
# with COOKIE_SECURE=1 or 0.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1" if os.getenv("RENDER") else "0") == "1"

STATIC_DIR = APP_DIR / "static"
TEMPLATES_DIR = APP_DIR / "templates"

# The first administrator is created on start from these variables, if the
# database has no administrator yet. Without ADMIN_PASSWORD nobody is created.
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "12345678")

DEFAULT_CATEGORIES = ("Health", "Learning")

# name, goal in days, category, active, demo check-ins ending yesterday
DEFAULT_HABITS = (
    ("Morning run", 30, "Health", True, 3),
    ("Read 20 pages", 60, "Learning", True, 1),
    ("Drink 2 litres of water", 21, "Health", False, 0),
)
