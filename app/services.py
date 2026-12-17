"""Habits, categories, check-ins and the demo clock.

Calculations (streaks, status) live here as well, so the pages and the JSON API
share one implementation.
"""

from collections.abc import Iterable
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import DEFAULT_CATEGORIES, DEFAULT_HABITS
from app.models import AppClock, Category, CheckIn, Habit, User

CLOCK_ID = 1

STATUS_PAUSED = 0
STATUS_ACTIVE = 1
STATUS_COMPLETED = 2


# --- the demo clock ---------------------------------------------------------

def get_clock(session: Session) -> AppClock:
    """Return the application clock, creating it on the first call."""
    clock = session.get(AppClock, CLOCK_ID)
    if clock is None:
        clock = AppClock(id=CLOCK_ID, today=date.today())
        session.add(clock)
        session.flush()
    return clock


def today(session: Session) -> date:
    return get_clock(session).today


def is_demo(session: Session) -> bool:
    return get_clock(session).today != date.today()


def next_day(session: Session) -> date:
    """Move the demo clock one day forward."""
    clock = get_clock(session)
    clock.today = clock.today + timedelta(days=1)
    session.commit()
    return clock.today


def reset_clock(session: Session) -> date:
    """Put the demo clock back to the real date."""
    clock = get_clock(session)
    clock.today = date.today()
    session.commit()
    return clock.today


# --- queries scoped to one user ---------------------------------------------

def habits_of(user: User):
    """A query for the habits of one user: add .where() and .order_by() as needed."""
    return select(Habit).where(Habit.user_id == user.id)


def categories_of(user: User):
    return select(Category).where(Category.user_id == user.id)


def get_habit_or_404(session: Session, user: User, habit_id: int) -> Habit:
    # another user's habit is "not found", not "forbidden": we do not reveal it exists
    habit = session.scalar(habits_of(user).where(Habit.id == habit_id))
    if habit is None:
        raise HTTPException(status_code=404, detail="Habit not found")
    return habit


def get_category_or_404(session: Session, user: User, category_id: int) -> Category:
    category = session.scalar(categories_of(user).where(Category.id == category_id))
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return category


def find_category(session: Session, user: User, category_id: int) -> Category | None:
    return session.scalar(categories_of(user).where(Category.id == category_id))


def category_habit_counts(session: Session, user: User) -> dict[int, int]:
    rows = session.execute(
        select(Habit.category_id, func.count(Habit.id))
        .where(Habit.user_id == user.id, Habit.category_id.is_not(None))
        .group_by(Habit.category_id)
    ).all()
    return {category_id: count for category_id, count in rows}


# --- default data for a new user --------------------------------------------

def add_default_habits(session: Session, user: User) -> None:
    """Give a new user their own copy of the default categories and habits."""
    current = today(session)

    categories: dict[str, Category] = {}
    for name in DEFAULT_CATEGORIES:
        category = Category(name=name)
        user.categories.append(category)
        categories[name] = category

    for name, goal, category_name, active, demo_days in DEFAULT_HABITS:
        habit = Habit(
            name=name,
            goal=goal,
            active=active,
            user=user,
            category=categories[category_name],
        )
        habit.check_ins.extend(
            CheckIn(date=current - timedelta(days=offset))
            for offset in range(1, demo_days + 1)
        )
        user.habits.append(habit)


# --- calculations -----------------------------------------------------------

def checked_dates(session: Session, habit_id: int) -> set[date]:
    rows = session.scalars(select(CheckIn.date).where(CheckIn.habit_id == habit_id)).all()
    return set(rows)


def current_streak(check_ins: Iterable[date], today_date: date) -> int:
    """Count consecutive days ending today or yesterday.

    Today counts when it is already checked in. When it is not, the streak is
    measured up to yesterday, because the current day is not over yet.
    """
    done = set(check_ins)
    day = today_date if today_date in done else today_date - timedelta(days=1)
    streak = 0
    while day in done:
        streak += 1
        day -= timedelta(days=1)
    return streak


def best_streak(check_ins: Iterable[date]) -> int:
    """The longest run of consecutive days ever recorded."""
    best = 0
    run = 0
    previous: date | None = None
    for day in sorted(check_ins):
        if previous is not None and day - previous == timedelta(days=1):
            run += 1
        else:
            run = 1
        best = max(best, run)
        previous = day
    return best


def habit_status(active: bool, achieved: bool, completed: bool) -> int:
    """0 = paused, 1 = in progress, 2 = completed.

    Completion is final: a completed habit stays completed even if it is paused
    or its old check-ins fall out of the current streak.
    """
    if completed or achieved:
        return STATUS_COMPLETED
    if not active:
        return STATUS_PAUSED
    return STATUS_ACTIVE


def habit_view(habit: Habit, check_ins: Iterable[date], today_date: date) -> dict:
    """Everything the templates and the JSON API need about one habit."""
    dates = set(check_ins)
    completed = habit.completed_at is not None
    # a completed habit is frozen at the day it was completed
    streak = current_streak(dates, habit.completed_at or today_date)
    achieved = completed or streak >= habit.goal
    if completed:
        progress = 100
    elif habit.goal:
        progress = min(100, round(streak * 100 / habit.goal))
    else:
        progress = 0
    return {
        "habit": habit,
        "streak": streak,
        "best_streak": best_streak(dates),
        "total_check_ins": len(dates),
        "checked_today": today_date in dates,
        "achieved": achieved,
        "completed": completed,
        "status": habit_status(habit.active, achieved, completed),
        "progress": progress,
    }


# --- operations -------------------------------------------------------------

def create_habit(
    session: Session,
    user: User,
    name: str,
    goal: int,
    category_id: int | None = None,
) -> Habit:
    habit = Habit(user_id=user.id, name=name, goal=goal, category_id=category_id)
    session.add(habit)
    session.commit()
    session.refresh(habit)
    return habit


def delete_habit(session: Session, habit: Habit) -> None:
    session.delete(habit)
    session.commit()


def create_category(session: Session, user: User, name: str) -> Category:
    category = Category(user_id=user.id, name=name)
    session.add(category)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="A category with this name already exists"
        ) from None
    session.refresh(category)
    return category


def delete_category(session: Session, category: Category) -> None:
    """Delete a category; its habits stay and become uncategorised."""
    session.execute(
        update(Habit).where(Habit.category_id == category.id).values(category_id=None)
    )
    session.delete(category)
    session.commit()


def complete_if_reached(session: Session, habit: Habit, day: date) -> None:
    """Set completed_at once the streak reaches the goal. Does not commit."""
    if habit.completed_at is not None:
        return
    streak = current_streak(checked_dates(session, habit.id), day)
    if streak >= habit.goal:
        habit.completed_at = day


def check_in(session: Session, habit: Habit, day: date) -> bool:
    """Mark one day as done. Returns False when it was already marked."""
    existing = session.scalar(
        select(CheckIn).where(CheckIn.habit_id == habit.id, CheckIn.date == day)
    )
    if existing is not None:
        return False
    session.add(CheckIn(habit_id=habit.id, date=day))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    complete_if_reached(session, habit, day)
    session.commit()
    return True


def remove_check_in(session: Session, habit: Habit, day: date) -> bool:
    """Drop the mark of one day. Returns False when there was none."""
    existing = session.scalar(
        select(CheckIn).where(CheckIn.habit_id == habit.id, CheckIn.date == day)
    )
    if existing is None:
        return False
    session.delete(existing)
    session.commit()
    return True
