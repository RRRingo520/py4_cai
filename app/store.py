"""In-memory storage for habits, check-ins and the demo clock."""

from dataclasses import dataclass, field
from datetime import date, timedelta

DEMO_DAYS = 3


@dataclass
class Habit:
    """A habit together with the days it was completed."""

    id: int
    name: str
    goal: int
    active: bool = True
    check_ins: set[date] = field(default_factory=set)


_habits: list[Habit] = []
_next_id = 1
_demo_offset = 0


def today() -> date:
    """The date the application treats as today."""
    return date.today() + timedelta(days=_demo_offset)


def is_demo() -> bool:
    return _demo_offset != 0


def next_day() -> date:
    """Move the demo clock one day forward."""
    global _demo_offset
    _demo_offset += 1
    return today()


def reset_clock() -> date:
    """Put the demo clock back to the real date."""
    global _demo_offset
    _demo_offset = 0
    return today()


def list_habits() -> list[Habit]:
    return list(_habits)


def get_habit(habit_id: int) -> Habit | None:
    for habit in _habits:
        if habit.id == habit_id:
            return habit
    return None


def create_habit(name: str, goal: int) -> Habit:
    global _next_id

    habit = Habit(id=_next_id, name=name, goal=goal)
    _habits.append(habit)
    _next_id += 1
    return habit


def delete_habit(habit: Habit) -> None:
    _habits.remove(habit)


def check_in(habit: Habit, day: date) -> bool:
    """Mark one day as done. Returns False when it was already marked."""
    if day in habit.check_ins:
        return False
    habit.check_ins.add(day)
    return True


def remove_check_in(habit: Habit, day: date) -> bool:
    """Drop the mark of one day. Returns False when there was none."""
    if day not in habit.check_ins:
        return False
    habit.check_ins.remove(day)
    return True


def reset_demo_data() -> None:
    """Fill the store with a few habits, used at startup."""
    global _habits, _next_id, _demo_offset

    _habits = []
    _next_id = 1
    _demo_offset = 0

    current = today()
    running = create_habit("Morning run", 30)
    running.check_ins.update(
        current - timedelta(days=offset) for offset in range(1, DEMO_DAYS + 1)
    )

    reading = create_habit("Read 20 pages", 60)
    reading.check_ins.add(current - timedelta(days=1))

    water = create_habit("Drink 2 litres of water", 21)
    water.active = False
