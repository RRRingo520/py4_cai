"""Storage layer: habits, categories, check-ins and the demo clock in SQLite."""

from datetime import date, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AppClock, Category, CheckIn, Habit

CLOCK_ID = 1
DEMO_DAYS = 3


def get_clock(db: Session) -> AppClock:
    """Return the application clock, creating it on the first call."""
    clock = db.get(AppClock, CLOCK_ID)
    if clock is None:
        clock = AppClock(id=CLOCK_ID, today=date.today())
        db.add(clock)
        db.commit()
        db.refresh(clock)
    return clock


def today(db: Session) -> date:
    return get_clock(db).today


def is_demo(db: Session) -> bool:
    return get_clock(db).today != date.today()


def next_day(db: Session) -> date:
    """Move the demo clock one day forward."""
    clock = get_clock(db)
    clock.today = clock.today + timedelta(days=1)
    db.commit()
    return clock.today


def reset_clock(db: Session) -> date:
    """Put the demo clock back to the real date."""
    clock = get_clock(db)
    clock.today = date.today()
    db.commit()
    return clock.today


def list_categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.id)).all())


def get_category(db: Session, category_id: int) -> Category | None:
    return db.get(Category, category_id)


def create_category(db: Session, name: str) -> Category:
    category = Category(name=name)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def delete_category(db: Session, category: Category) -> None:
    """Delete a category; its habits stay and become uncategorised."""
    db.execute(update(Habit).where(Habit.category_id == category.id).values(category_id=None))
    db.delete(category)
    db.commit()


def category_habit_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(Habit.category_id, func.count(Habit.id))
        .where(Habit.category_id.is_not(None))
        .group_by(Habit.category_id)
    ).all()
    return {category_id: count for category_id, count in rows}


def list_habits(db: Session) -> list[Habit]:
    return list(db.scalars(select(Habit).order_by(Habit.id)).all())


def get_habit(db: Session, habit_id: int) -> Habit | None:
    return db.get(Habit, habit_id)


def create_habit(
    db: Session, name: str, goal: int, category_id: int | None = None
) -> Habit:
    habit = Habit(name=name, goal=goal, category_id=category_id)
    db.add(habit)
    db.commit()
    db.refresh(habit)
    return habit


def delete_habit(db: Session, habit: Habit) -> None:
    db.delete(habit)
    db.commit()


def checked_dates(db: Session, habit_id: int) -> set[date]:
    rows = db.scalars(select(CheckIn.date).where(CheckIn.habit_id == habit_id)).all()
    return set(rows)


def check_in(db: Session, habit: Habit, day: date) -> bool:
    """Mark one day as done. Returns False when it was already marked."""
    existing = db.scalar(
        select(CheckIn).where(CheckIn.habit_id == habit.id, CheckIn.date == day)
    )
    if existing is not None:
        return False
    db.add(CheckIn(habit_id=habit.id, date=day))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def remove_check_in(db: Session, habit: Habit, day: date) -> bool:
    """Drop the mark of one day. Returns False when there was none."""
    existing = db.scalar(
        select(CheckIn).where(CheckIn.habit_id == habit.id, CheckIn.date == day)
    )
    if existing is None:
        return False
    db.delete(existing)
    db.commit()
    return True


def seed_demo_data(db: Session) -> None:
    """Insert a few categories, habits and check-ins when the database is empty."""
    if db.scalar(select(Habit).limit(1)) is not None:
        return

    health = Category(name="Health")
    learning = Category(name="Learning")
    db.add_all([health, learning])
    db.flush()

    current = get_clock(db).today
    running = Habit(name="Morning run", goal=30, category_id=health.id)
    reading = Habit(name="Read 20 pages", goal=60, category_id=learning.id)
    water = Habit(
        name="Drink 2 litres of water", goal=21, active=False, category_id=health.id
    )
    db.add_all([running, reading, water])
    db.flush()
    db.add_all(
        [
            CheckIn(habit_id=running.id, date=current - timedelta(days=offset))
            for offset in range(1, DEMO_DAYS + 1)
        ]
    )
    db.add(CheckIn(habit_id=reading.id, date=current - timedelta(days=1)))
    db.commit()
