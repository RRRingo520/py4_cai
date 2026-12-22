"""Habits, categories, check-ins and the demo clock.

The weekly model lives here: a habit has a target of 1-7 days per week, tracked
with a per-week snapshot so that changing the goal later does not rewrite the
past. Streaks are counted in weeks, extra check-ins are counted as bonus.
"""

import math
from collections.abc import Iterable
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import DEFAULT_CATEGORIES
from app.models import AppClock, Category, CheckIn, Habit, HabitTarget, User

CLOCK_ID = 1

STATUS_PAUSED = 0
STATUS_ACTIVE = 1
STATUS_GOAL_MET = 2

WEEK = timedelta(days=7)
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

RING_RADIUS = 26
RING_CIRCUMFERENCE = 2 * math.pi * RING_RADIUS

HISTORY_WEEKS = 8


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
    """Put the demo clock back to the real date and drop the demo history.

    Every check-in except the ones of the real today is removed: the other
    records were made with the demo clock. Only an administrator can call this
    (see the clock routes in routers/pages.py and routers/api.py).
    """
    real_today = date.today()
    session.execute(delete(CheckIn).where(CheckIn.date != real_today))
    clock = get_clock(session)
    clock.today = real_today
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


# --- weeks ------------------------------------------------------------------

def week_start(day: date) -> date:
    """The Monday of the week that contains the given day."""
    return day - timedelta(days=day.weekday())


def sorted_targets(habit: Habit) -> list[tuple[date, int]]:
    return sorted((target.week_start, target.target) for target in habit.targets)


def target_for_week(targets: list[tuple[date, int]], week: date, fallback: int) -> int:
    """The target that was in force during the given week."""
    target = fallback
    for start, value in targets:
        if start <= week:
            target = value
        else:
            break
    return target


def checked_per_week(dates: Iterable[date]) -> dict[date, int]:
    counts: dict[date, int] = {}
    for day in dates:
        key = week_start(day)
        counts[key] = counts.get(key, 0) + 1
    return counts


def set_week_target(session: Session, habit: Habit, target: int) -> None:
    """Store the target for the current week; earlier weeks keep their snapshot."""
    week = week_start(today(session))
    row = session.scalar(
        select(HabitTarget).where(
            HabitTarget.habit_id == habit.id, HabitTarget.week_start == week
        )
    )
    if row is None:
        session.add(HabitTarget(habit_id=habit.id, week_start=week, target=target))
    else:
        row.target = target


# --- calculations -----------------------------------------------------------

def checked_dates(session: Session, habit_id: int) -> set[date]:
    rows = session.scalars(select(CheckIn.date).where(CheckIn.habit_id == habit_id)).all()
    return set(rows)


def habit_view(habit: Habit, check_ins: Iterable[date], today_date: date) -> dict:
    """Everything the templates and the JSON API need about one habit."""
    dates = set(check_ins)
    targets = sorted_targets(habit)
    current_week = week_start(today_date)
    first_week = targets[0][0] if targets else current_week
    counts = checked_per_week(dates)

    def week_info(week: date) -> dict:
        target = target_for_week(targets, week, habit.goal)
        count = counts.get(week, 0)
        return {
            "target": target,
            "count": count,
            "met": count >= target,
            "extra": max(0, count - target),
            "perfect": target == 7 and count == 7,
        }

    weeks: list[date] = []
    week = first_week
    while week <= current_week:
        weeks.append(week)
        week += WEEK
    infos = {week: week_info(week) for week in weeks}

    best_week_streak = 0
    run = 0
    for week in weeks:
        if infos[week]["met"]:
            run += 1
            best_week_streak = max(best_week_streak, run)
        else:
            run = 0

    # the current week is not over: an unfinished week does not break the run
    start = current_week
    if not infos.get(current_week, week_info(current_week))["met"]:
        start = current_week - WEEK
    week_streak = 0
    while infos.get(start, {}).get("met"):
        week_streak += 1
        start -= WEEK

    bonus_weeks = sum(
        1
        for info in infos.values()
        if info["met"] and (info["extra"] > 0 or info["perfect"])
    )
    bonus_days = sum(info["extra"] for info in infos.values())

    current = infos.get(current_week, week_info(current_week))
    target = current["target"]
    count = current["count"]
    if target:
        fraction = min(1.0, count / target)
        progress = min(100, round(count * 100 / target))
    else:
        fraction = 0.0
        progress = 0

    if not habit.active:
        ring_class = "paused"
        status = STATUS_PAUSED
    elif current["perfect"]:
        ring_class = "perfect"
        status = STATUS_GOAL_MET
    elif current["extra"] > 0:
        ring_class = f"extra-{min(4, current['extra'])}"
        status = STATUS_GOAL_MET
    elif current["met"]:
        ring_class = "met"
        status = STATUS_GOAL_MET
    else:
        ring_class = ""
        status = STATUS_ACTIVE

    week_days = []
    for offset in range(7):
        day = current_week + timedelta(days=offset)
        week_days.append(
            {
                "label": DAY_LABELS[offset],
                "date": day,
                "done": day in dates,
                "today": day == today_date,
            }
        )

    # Weekly statistics: the last HISTORY_WEEKS weeks that contain a check-in,
    # newest first. This is the same as
    #   SELECT date FROM check_ins WHERE habit_id = ? ORDER BY date DESC
    # grouped by week; a habit without any check-in has an empty history.
    history: list[dict] = []
    first_check_week = min((week_start(day) for day in dates), default=None)
    if first_check_week is not None:
        oldest = current_week - timedelta(days=7 * (HISTORY_WEEKS - 1))
        history_start = max(first_check_week, oldest)
        for week in weeks:
            if week < history_start:
                continue
            info = infos[week]
            history.append(
                {
                    "week_start": week,
                    "week_end": week + timedelta(days=6),
                    "count": info["count"],
                    "target": info["target"],
                    "met": info["met"],
                    "extra": info["extra"],
                    "perfect": info["perfect"],
                    "current": week == current_week,
                }
            )
        history.reverse()  # newest first

    return {
        "habit": habit,
        "status": status,
        "week_start": current_week,
        "week_target": target,
        "week_check_ins": count,
        "week_met": current["met"],
        "week_extra": current["extra"],
        "week_perfect": current["perfect"],
        "progress": progress,
        "ring_offset": round(RING_CIRCUMFERENCE * (1 - fraction), 2),
        "ring_class": ring_class,
        "week_days": week_days,
        "week_streak": week_streak,
        "best_week_streak": best_week_streak,
        "bonus_weeks": bonus_weeks,
        "bonus_days": bonus_days,
        "total_check_ins": len(dates),
        "checked_today": today_date in dates,
        "history": history,
    }


# --- default data for a new user --------------------------------------------

def add_default_categories(user: User) -> None:
    """Give a new user the default categories; the habit list stays empty."""
    for name in DEFAULT_CATEGORIES:
        user.categories.append(Category(name=name))


def add_default_habits(session: Session, user: User) -> None:
    """Give the demonstration administrator the default habits and check-ins."""
    current = today(session)
    week = week_start(current)
    categories = {category.name: category for category in user.categories}

    def week_days(offset: int, day_offsets: Iterable[int]) -> list[date]:
        monday = week + timedelta(days=7 * offset)
        return [monday + timedelta(days=day) for day in day_offsets]

    def add_habit(
        name: str,
        goal: int,
        category: str,
        active: bool,
        target_weeks: Iterable[int],
        check_days: Iterable[date],
    ) -> None:
        habit = Habit(
            name=name,
            goal=goal,
            active=active,
            user=user,
            category=categories[category],
        )
        for offset in target_weeks:
            habit.targets.append(
                HabitTarget(week_start=week + timedelta(days=7 * offset), target=goal)
            )
        for day in check_days:
            habit.check_ins.append(CheckIn(date=day))
        user.habits.append(habit)

    # two completed weeks: 3 of 3 and 3 of 3 -> week streak 2
    add_habit(
        "Morning run", 3, "Health", True, [-2, -1, 0],
        week_days(-2, [0, 2, 4]) + week_days(-1, [0, 2, 4]),
    )
    # 4 of 4 last week was met, this week the previous one had one extra day
    add_habit(
        "Read 20 pages", 4, "Learning", True, [-2, -1, 0],
        week_days(-2, [0, 1, 2, 3]) + week_days(-1, [0, 1, 2, 3, 4]),
    )
    # a perfect week: 7 of 7 last week
    add_habit(
        "Meditate", 7, "Health", True, [-1, 0],
        week_days(-1, range(7)),
    )
    # paused on purpose, so the paused state is visible right away
    add_habit("Drink 2 litres of water", 7, "Health", False, [0], [])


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
    session.flush()
    set_week_target(session, habit, goal)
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
