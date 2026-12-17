"""Pages about accounts: registration, login and logout.

The handlers here are plain `def`, not `async def`: hashing a password takes
tens of milliseconds of pure CPU work, and FastAPI runs a `def` handler in a
thread, so the event loop keeps serving other requests meanwhile.
"""

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import auth
from app.auth import admin_user, optional_user
from app.db import get_db
from app.models import Habit, User
from app.routers.pages import templates

router = APIRouter(include_in_schema=False)


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, user: User | None = Depends(optional_user)):
    if user is not None:  # already logged in
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html", {})


@router.post("/login")
def login(
    request: Request,
    username: str = Form(),
    password: str = Form(),
    session: Session = Depends(get_db),
):
    user = auth.authenticate(session, username, password)
    if user is None:
        # one message for both cases: do not tell which of the two was wrong
        context = {"error": "Wrong username or password.", "username": username}
        return templates.TemplateResponse(request, "login.html", context, status_code=401)
    auth.log_in(request, user)
    return RedirectResponse("/", status_code=303)


@router.post("/logout")
def logout(request: Request):
    auth.log_out(request)
    return RedirectResponse("/login", status_code=303)


@router.get("/register", response_class=HTMLResponse)
def register_form(request: Request, user: User | None = Depends(optional_user)):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "register.html", {})


@router.post("/register")
def register(
    request: Request,
    username: str = Form(),
    password: str = Form(),
    password_again: str = Form(),
    session: Session = Depends(get_db),
):
    error = auth.check_credentials(username, password)
    if error is None and password != password_again:
        error = "The two passwords are different."
    user = None
    if error is None:
        try:
            user = auth.create_user(session, username, password)  # with default habits
        except auth.UsernameTaken:
            error = "This username is already taken."
    if user is None:
        context = {"error": error, "username": username}
        return templates.TemplateResponse(request, "register.html", context, status_code=400)
    auth.log_in(request, user)  # registered users are logged in at once
    return RedirectResponse("/", status_code=303)


# --- the administrator: the list of users, adding and deleting -------------

def users_page(
    request: Request,
    admin: User,
    session: Session,
    error: str | None = None,
    username: str = "",
    status_code: int = 200,
):
    # every user with the number of their active and of all their habits:
    # one query, counted by the database
    rows = session.execute(
        select(User, func.count(Habit.id).filter(Habit.active), func.count(Habit.id))
        .outerjoin(Habit, Habit.user_id == User.id)
        .group_by(User.id)
        .order_by(User.username)
    ).all()
    context = {"user": admin, "rows": rows, "error": error, "username": username}
    return templates.TemplateResponse(request, "users.html", context, status_code=status_code)


@router.get("/admin/users", response_class=HTMLResponse)
def list_users(
    request: Request,
    admin: User = Depends(admin_user),
    session: Session = Depends(get_db),
):
    return users_page(request, admin, session)


@router.post("/admin/users")
def add_user(
    request: Request,
    username: str = Form(),
    password: str = Form(),
    admin: User = Depends(admin_user),
    session: Session = Depends(get_db),
):
    error = auth.check_credentials(username, password)
    if error is None:
        try:
            auth.create_user(session, username, password)  # with default habits
        except auth.UsernameTaken:
            error = "This username is already taken."
    if error is not None:
        return users_page(request, admin, session, error, username, status_code=400)
    return RedirectResponse("/admin/users", status_code=303)


@router.post("/admin/users/{user_id}/delete")
def delete_user(
    user_id: int,
    admin: User = Depends(admin_user),
    session: Session = Depends(get_db),
):
    target = session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target.is_admin:  # this also protects the administrator from deleting themselves
        raise HTTPException(status_code=400, detail="An administrator cannot be deleted")
    auth.delete_user(session, target)
    return RedirectResponse("/admin/users", status_code=303)
