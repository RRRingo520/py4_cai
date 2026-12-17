"""HTML pages and forms with the habits."""

from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app import services
from app.auth import current_user
from app.config import TEMPLATES_DIR
from app.db import get_db
from app.models import Category, Habit, User

router = APIRouter(include_in_schema=False)  # pages are not part of the API docs
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def parse_habit_form(
    name: str, goal: str, category_raw: str
) -> tuple[str, int, int | None] | None:
    clean_name = name.strip()
    try:
        days = int(goal)
    except (TypeError, ValueError):
        return None
    if not clean_name or len(clean_name) > 100 or not 1 <= days <= 365:
        return None
    category_raw = category_raw.strip()
    if not category_raw:
        return clean_name, days, None
    try:
        category_id = int(category_raw)
    except ValueError:
        return None
    return clean_name, days, category_id


def render_list(
    request: Request,
    user: User,
    session: Session,
    show_all: bool,
    status_filter: str = "",
    category_filter: int | None = None,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    today_date = services.today(session)
    all_habits = list(
        session.scalars(services.habits_of(user).order_by(Habit.id)).all()
    )
    habits = all_habits
    if not show_all and not status_filter:
        habits = [habit for habit in habits if habit.active]
    views = [
        services.habit_view(habit, services.checked_dates(session, habit.id), today_date)
        for habit in habits
    ]
    if status_filter:
        views = [view for view in views if view["status"] == int(status_filter)]
    if category_filter is not None:
        views = [view for view in views if view["habit"].category_id == category_filter]
    counts = services.category_habit_counts(session, user)
    categories = [
        {"category": category, "habit_count": counts.get(category.id, 0)}
        for category in session.scalars(
            services.categories_of(user).order_by(Category.id)
        ).all()
    ]
    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "user": user,
            "views": views,
            "show_all": show_all,
            "status_filter": status_filter,
            "category_filter": category_filter,
            "categories": categories,
            "error": error,
            "today": today_date,
            "real_today": date.today(),
            "active_count": len([habit for habit in all_habits if habit.active]),
            "total_count": len(all_habits),
            "checked_today": sum(1 for view in views if view["checked_today"]),
        },
        status_code=status_code,
    )


@router.get("/", response_class=HTMLResponse)
def habit_list(
    request: Request,
    user: User = Depends(current_user),
    show: str = "",
    status: str = "",
    category_id: str = "",
    session: Session = Depends(get_db),
) -> HTMLResponse:
    """Show the active habits, optionally filtered by status or category."""
    if status not in {"", "0", "1", "2"}:
        raise HTTPException(status_code=422, detail="status must be 0, 1 or 2")
    category_filter: int | None = None
    if category_id.strip():
        try:
            category_filter = int(category_id)
        except ValueError as error:
            raise HTTPException(
                status_code=422, detail="category_id must be a number"
            ) from error
    return render_list(
        request,
        user,
        session,
        show_all=show == "all",
        status_filter=status,
        category_filter=category_filter,
    )


@router.post("/categories")
def create_category_page(
    name: str = Form(""),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> RedirectResponse:
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 50:
        raise HTTPException(status_code=422, detail="The name must be 1 to 50 characters")
    services.create_category(session, user, clean_name)
    return RedirectResponse("/", status_code=303)


@router.post("/categories/{category_id}/delete")
def delete_category_page(
    category_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> RedirectResponse:
    category = services.get_category_or_404(session, user, category_id)
    services.delete_category(session, category)
    return RedirectResponse("/", status_code=303)


@router.post("/habits", response_class=HTMLResponse)
def create_habit(
    request: Request,
    name: str = Form(""),
    goal: str = Form("30"),
    category_id: str = Form(""),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HTMLResponse:
    parsed = parse_habit_form(name, goal, category_id)
    if parsed is None or (
        parsed[2] is not None
        and services.find_category(session, user, parsed[2]) is None
    ):
        error = "The name must not be empty, the goal must be 1 to 365 days."
        return render_list(
            request, user, session, show_all=False, error=error, status_code=422
        )
    clean_name, days, category = parsed
    services.create_habit(session, user, clean_name, days, category)
    return RedirectResponse("/", status_code=303)


@router.post("/habits/{habit_id}/update", response_class=HTMLResponse)
def update_habit(
    request: Request,
    habit_id: int,
    name: str = Form(""),
    goal: str = Form("30"),
    category_id: str = Form(""),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HTMLResponse:
    habit = services.get_habit_or_404(session, user, habit_id)
    if habit.completed_at is not None:
        raise HTTPException(status_code=409, detail="Habit is completed and cannot be changed")
    parsed = parse_habit_form(name, goal, category_id)
    if parsed is None or (
        parsed[2] is not None
        and services.find_category(session, user, parsed[2]) is None
    ):
        error = "The name must not be empty, the goal must be 1 to 365 days."
        return render_list(
            request, user, session, show_all=True, error=error, status_code=422
        )
    habit.name, habit.goal, habit.category_id = parsed
    services.complete_if_reached(session, habit, services.today(session))
    session.commit()
    return RedirectResponse("/", status_code=303)


@router.post("/habits/{habit_id}/toggle")
def toggle_habit(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> RedirectResponse:
    habit = services.get_habit_or_404(session, user, habit_id)
    if habit.completed_at is not None:
        raise HTTPException(status_code=409, detail="Habit is completed and cannot be changed")
    habit.active = not habit.active
    session.commit()
    return RedirectResponse("/", status_code=303)


@router.post("/habits/{habit_id}/delete")
def delete_habit(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> RedirectResponse:
    habit = services.get_habit_or_404(session, user, habit_id)
    services.delete_habit(session, habit)
    return RedirectResponse("/", status_code=303)


@router.post("/habits/{habit_id}/check-in")
def check_in_habit(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> RedirectResponse:
    habit = services.get_habit_or_404(session, user, habit_id)
    if habit.completed_at is not None:
        raise HTTPException(status_code=409, detail="Habit is already completed")
    if habit.active:
        services.check_in(session, habit, services.today(session))
    return RedirectResponse("/", status_code=303)


@router.post("/habits/{habit_id}/uncheck")
def uncheck_habit(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> RedirectResponse:
    habit = services.get_habit_or_404(session, user, habit_id)
    if habit.completed_at is not None:
        raise HTTPException(status_code=409, detail="Habit is completed and cannot be changed")
    services.remove_check_in(session, habit, services.today(session))
    return RedirectResponse("/", status_code=303)


@router.post("/clock/next-day")
def page_next_day(
    user: User = Depends(current_user), session: Session = Depends(get_db)
) -> RedirectResponse:
    services.next_day(session)
    return RedirectResponse("/", status_code=303)


@router.post("/clock/reset")
def page_reset_clock(
    user: User = Depends(current_user), session: Session = Depends(get_db)
) -> RedirectResponse:
    services.reset_clock(session)
    return RedirectResponse("/", status_code=303)
