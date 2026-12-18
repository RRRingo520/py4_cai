"""JSON API for habits, categories and the demo clock.

Every request needs a logged-in user: the same session cookie that the pages
use. Without it the API answers 401 (see main.py).
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import services
from app.auth import admin_user, current_user
from app.db import get_db
from app.models import Category, Habit, User

router = APIRouter(prefix="/api")


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class CategoryRead(BaseModel):
    id: int
    name: str
    created_at: datetime
    habit_count: int


class HabitCreate(BaseModel):
    """Fields required to create a habit; goal is the weekly target (1-7)."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(default=7, ge=1, le=7)
    active: bool = True
    category_id: int | None = None


class HabitReplace(BaseModel):
    """Every editable field, used by PUT."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(ge=1, le=7)
    active: bool = True
    category_id: int | None = None


class HabitPatch(BaseModel):
    """Only the fields that should change, used by PATCH."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    goal: int | None = Field(default=None, ge=1, le=7)
    active: bool | None = None
    category_id: int | None = None


class WeekRead(BaseModel):
    week_start: date
    week_end: date
    count: int
    target: int
    met: bool
    extra: int
    perfect: bool
    current: bool


class HabitRead(BaseModel):
    """A habit together with the weekly values computed from its check-ins."""

    id: int
    name: str
    goal: int = Field(description="Weekly target, 1-7 days")
    active: bool
    created_at: datetime
    category_id: int | None
    category_name: str | None
    status: int = Field(
        description="0 paused, 1 in progress, 2 weekly goal met this week"
    )
    week_start: date
    week_target: int
    week_check_ins: int
    week_met: bool
    week_extra: int
    week_perfect: bool
    week_days: list[bool]
    progress: int
    week_streak: int
    best_week_streak: int
    bonus_weeks: int
    bonus_days: int
    total_check_ins: int
    checked_today: bool
    weeks: list[WeekRead]


class ClockRead(BaseModel):
    today: date
    real_today: date
    is_demo: bool


def to_read(view: dict) -> HabitRead:
    habit = view["habit"]
    return HabitRead(
        id=habit.id,
        name=habit.name,
        goal=habit.goal,
        active=habit.active,
        created_at=habit.created_at,
        category_id=habit.category_id,
        category_name=habit.category.name if habit.category else None,
        status=view["status"],
        week_start=view["week_start"],
        week_target=view["week_target"],
        week_check_ins=view["week_check_ins"],
        week_met=view["week_met"],
        week_extra=view["week_extra"],
        week_perfect=view["week_perfect"],
        week_days=[day["done"] for day in view["week_days"]],
        progress=view["progress"],
        week_streak=view["week_streak"],
        best_week_streak=view["best_week_streak"],
        bonus_weeks=view["bonus_weeks"],
        bonus_days=view["bonus_days"],
        total_check_ins=view["total_check_ins"],
        checked_today=view["checked_today"],
        weeks=[WeekRead(**week) for week in view["history"]],
    )


def to_category_read(category: Category, habit_count: int) -> CategoryRead:
    return CategoryRead(
        id=category.id,
        name=category.name,
        created_at=category.created_at,
        habit_count=habit_count,
    )


def clock_read(session: Session) -> ClockRead:
    return ClockRead(
        today=services.today(session),
        real_today=date.today(),
        is_demo=services.is_demo(session),
    )


def check_category_exists(
    session: Session, user: User, category_id: int | None
) -> None:
    if category_id is not None and services.find_category(session, user, category_id) is None:
        raise HTTPException(status_code=422, detail="Category does not exist")


def habit_read(session: Session, user: User, habit_id: int) -> HabitRead:
    habit = services.get_habit_or_404(session, user, habit_id)
    return to_read(
        services.habit_view(
            habit, services.checked_dates(session, habit.id), services.today(session)
        )
    )


@router.get("/categories", response_model=list[CategoryRead])
def api_list_categories(
    user: User = Depends(current_user), session: Session = Depends(get_db)
) -> list[CategoryRead]:
    counts = services.category_habit_counts(session, user)
    categories = session.scalars(services.categories_of(user).order_by(Category.id)).all()
    return [to_category_read(category, counts.get(category.id, 0)) for category in categories]


@router.post("/categories", response_model=CategoryRead, status_code=201)
def api_create_category(
    payload: CategoryCreate,
    response: Response,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> CategoryRead:
    category = services.create_category(session, user, payload.name.strip())
    response.headers["Location"] = f"/api/categories/{category.id}"
    return to_category_read(category, 0)


@router.delete("/categories/{category_id}", status_code=204)
def api_delete_category(
    category_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> Response:
    category = services.get_category_or_404(session, user, category_id)
    services.delete_category(session, category)
    return Response(status_code=204)


@router.get("/habits", response_model=list[HabitRead])
def api_list_habits(
    status: int | None = Query(
        default=None,
        ge=0,
        le=2,
        description="0 paused, 1 in progress, 2 weekly goal met this week",
    ),
    category_id: int | None = Query(default=None, description="Filter by category"),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> list[HabitRead]:
    today_date = services.today(session)
    habits = list(session.scalars(services.habits_of(user).order_by(Habit.id)).all())
    if category_id is not None:
        habits = [habit for habit in habits if habit.category_id == category_id]
    views = [
        services.habit_view(habit, services.checked_dates(session, habit.id), today_date)
        for habit in habits
    ]
    if status is not None:
        views = [view for view in views if view["status"] == status]
    return [to_read(view) for view in views]


@router.get("/habits/{habit_id}", response_model=HabitRead)
def api_get_habit(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HabitRead:
    return habit_read(session, user, habit_id)


@router.post("/habits", response_model=HabitRead, status_code=201)
def api_create_habit(
    payload: HabitCreate,
    response: Response,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HabitRead:
    check_category_exists(session, user, payload.category_id)
    habit = services.create_habit(
        session, user, payload.name.strip(), payload.goal, payload.category_id
    )
    if not payload.active:
        habit.active = False
        session.commit()
    response.headers["Location"] = f"/api/habits/{habit.id}"
    return to_read(services.habit_view(habit, set(), services.today(session)))


@router.put("/habits/{habit_id}", response_model=HabitRead)
def api_replace_habit(
    habit_id: int,
    payload: HabitReplace,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HabitRead:
    habit = services.get_habit_or_404(session, user, habit_id)
    check_category_exists(session, user, payload.category_id)
    old_goal = habit.goal
    habit.name = payload.name.strip()
    habit.goal = payload.goal
    habit.active = payload.active
    habit.category_id = payload.category_id
    if habit.goal != old_goal:
        services.set_week_target(session, habit, habit.goal)
    session.commit()
    return to_read(
        services.habit_view(
            habit, services.checked_dates(session, habit.id), services.today(session)
        )
    )


@router.patch("/habits/{habit_id}", response_model=HabitRead)
def api_patch_habit(
    habit_id: int,
    payload: HabitPatch,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HabitRead:
    habit = services.get_habit_or_404(session, user, habit_id)
    if payload.category_id is not None:
        check_category_exists(session, user, payload.category_id)
        habit.category_id = payload.category_id
    if payload.name is not None:
        habit.name = payload.name.strip()
    if payload.goal is not None and payload.goal != habit.goal:
        habit.goal = payload.goal
        services.set_week_target(session, habit, habit.goal)
    if payload.active is not None:
        habit.active = payload.active
    session.commit()
    return to_read(
        services.habit_view(
            habit, services.checked_dates(session, habit.id), services.today(session)
        )
    )


@router.delete("/habits/{habit_id}", status_code=204)
def api_delete_habit(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> Response:
    habit = services.get_habit_or_404(session, user, habit_id)
    services.delete_habit(session, habit)
    return Response(status_code=204)


@router.post("/habits/{habit_id}/check-in", response_model=HabitRead, status_code=201)
def api_check_in(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> HabitRead:
    habit = services.get_habit_or_404(session, user, habit_id)
    if not habit.active:
        raise HTTPException(status_code=409, detail="Habit is not active")
    today_date = services.today(session)
    if not services.check_in(session, habit, today_date):
        raise HTTPException(status_code=409, detail="Habit is already checked in today")
    return to_read(
        services.habit_view(
            habit, services.checked_dates(session, habit.id), today_date
        )
    )


@router.delete("/habits/{habit_id}/check-in", status_code=204)
def api_remove_check_in(
    habit_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> Response:
    habit = services.get_habit_or_404(session, user, habit_id)
    if not services.remove_check_in(session, habit, services.today(session)):
        raise HTTPException(status_code=404, detail="No check-in for today")
    return Response(status_code=204)


@router.get("/clock", response_model=ClockRead)
def api_get_clock(
    user: User = Depends(current_user), session: Session = Depends(get_db)
) -> ClockRead:
    return clock_read(session)


@router.post("/clock/next-day", response_model=ClockRead)
def api_next_day(
    admin: User = Depends(admin_user), session: Session = Depends(get_db)
) -> ClockRead:
    services.next_day(session)
    return clock_read(session)


@router.post("/clock/reset", response_model=ClockRead)
def api_reset_clock(
    admin: User = Depends(admin_user), session: Session = Depends(get_db)
) -> ClockRead:
    services.reset_clock(session)
    return clock_read(session)
