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

STATIC_DIR = APP_DIR / "static"
TEMPLATES_DIR = APP_DIR / "templates"

DEFAULT_CATEGORIES = ("Health", "Learning")

# name, goal in days, category, active, demo check-ins ending yesterday
DEFAULT_HABITS = (
    ("Morning run", 30, "Health", True, 3),
    ("Read 20 pages", 60, "Learning", True, 1),
    ("Drink 2 litres of water", 21, "Health", False, 0),
)
