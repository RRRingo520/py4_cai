"""Users and login: passwords, the session, access checks, operations on users.

Login is a signed cookie. After a successful login the server puts the user id
into the session (see SessionMiddleware in main.py); the browser sends the
cookie back with every request, and `current_user` turns it into a User.
"""

from fastapi import Depends, Request
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import services
from app.db import get_db
from app.models import User

# Argon2: slow on purpose, salted automatically
hasher = PasswordHash.recommended()


class NotAuthenticated(Exception):
    """Raised when a page needs a logged-in user. See main.py."""


class UsernameTaken(Exception):
    """Raised when a user with this name already exists."""


def log_in(request: Request, user: User) -> None:
    request.session["user_id"] = user.id


def log_out(request: Request) -> None:
    request.session.clear()


def optional_user(request: Request, session: Session = Depends(get_db)) -> User | None:
    """The logged-in user or None. The user is read from the database on every
    request, so a deleted user stops working at once."""
    user_id = request.session.get("user_id")
    return session.get(User, user_id) if user_id is not None else None


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise NotAuthenticated
    return user


def check_credentials(username: str, password: str) -> str | None:
    """Return a message for the user, or None when both values are acceptable."""
    if not 3 <= len(username.strip()) <= 30:
        return "Username: 3-30 characters."
    if not 8 <= len(password) <= 100:
        return "Password: 8-100 characters."
    return None


def create_user(session: Session, username: str, password: str) -> User:
    user = User(username=username.strip().lower(), password_hash=hasher.hash(password))
    services.add_default_habits(session, user)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:  # the only unique column of users is the username
        session.rollback()
        raise UsernameTaken(username) from None
    return user


def authenticate(session: Session, username: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.username == username.strip().lower()))
    if user is not None and hasher.verify(password, user.password_hash):
        return user
    return None
