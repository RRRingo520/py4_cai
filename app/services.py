"""Calculations shared by the pages and the JSON API."""

from collections.abc import Iterable
from datetime import date, timedelta

from app.models import Habit

STATUS_PAUSED = 0
STATUS_ACTIVE = 1
STATUS_COMPLETED = 2


def current_streak(check_ins: Iterable[date], today: date) -> int:
    """Count consecutive days ending today or yesterday.

    Today counts when it is already checked in. When it is not, the streak is
    measured up to yesterday, because the current day is not over yet.
    """
    done = set(check_ins)
    day = today if today in done else today - timedelta(days=1)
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


def habit_status(active: bool, achieved: bool) -> int:
    """0 = paused, 1 = in progress, 2 = completed. Paused wins over completed."""
    if not active:
        return STATUS_PAUSED
    if achieved:
        return STATUS_COMPLETED
    return STATUS_ACTIVE


def habit_view(habit: Habit, check_ins: Iterable[date], today: date) -> dict:
    """Everything the templates and the JSON API need about one habit."""
    dates = set(check_ins)
    streak = current_streak(dates, today)
    achieved = streak >= habit.goal
    return {
        "habit": habit,
        "streak": streak,
        "best_streak": best_streak(dates),
        "total_check_ins": len(dates),
        "checked_today": today in dates,
        "achieved": achieved,
        "status": habit_status(habit.active, achieved),
        "progress": min(100, round(streak * 100 / habit.goal)) if habit.goal else 0,
    }
