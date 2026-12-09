from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"


@dataclass
class Habit:
    """A habit kept by the service."""

    id: int
    name: str
    goal: int
    active: bool = True


class HabitJson(BaseModel):
    """A habit in the JSON representation."""

    id: int
    name: str
    goal: int
    active: bool


class HabitIn(BaseModel):
    """A habit sent to the JSON API."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(ge=1, le=365, description="Target number of days")


habits: list[Habit] = [
    Habit(id=1, name="Morning run", goal=30),
    Habit(id=2, name="Read 20 pages", goal=60),
    Habit(id=3, name="Drink 2 litres of water", goal=21),
]
next_id = 4

app = FastAPI(title="Habit tracker")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def get_habit_or_404(habit_id: int) -> Habit:
    for habit in habits:
        if habit.id == habit_id:
            return habit
    raise HTTPException(status_code=404, detail="Habit not found")


def render_list(
    request: Request,
    show_all: bool,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    visible = habits if show_all else [habit for habit in habits if habit.active]
    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "habits": visible,
            "show_all": show_all,
            "error": error,
            "active_count": sum(1 for habit in habits if habit.active),
            "total_count": len(habits),
        },
        status_code=status_code,
    )


@app.get("/", response_class=HTMLResponse)
def habit_list(request: Request, show: str = "") -> HTMLResponse:
    """Show the active habits, or every habit when show=all is given."""
    return render_list(request, show_all=show == "all")


@app.post("/habits", response_class=HTMLResponse)
def create_habit(
    request: Request,
    name: str = Form(""),
    goal: str = Form("30"),
) -> HTMLResponse:
    global next_id

    clean_name = name.strip()
    clean_goal = parse_goal(goal)
    if not clean_name or clean_goal is None:
        error = "The name must not be empty and the goal must be 1 to 365 days."
        return render_list(request, show_all=False, error=error, status_code=422)
    habits.append(Habit(id=next_id, name=clean_name, goal=clean_goal))
    next_id += 1
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/update", response_class=HTMLResponse)
def update_habit(
    request: Request,
    habit_id: int,
    name: str = Form(""),
    goal: str = Form("30"),
) -> HTMLResponse:
    habit = get_habit_or_404(habit_id)
    clean_name = name.strip()
    clean_goal = parse_goal(goal)
    if not clean_name or clean_goal is None:
        error = "The name must not be empty and the goal must be 1 to 365 days."
        return render_list(request, show_all=False, error=error, status_code=422)
    habit.name = clean_name
    habit.goal = clean_goal
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/toggle")
def toggle_habit(habit_id: int) -> RedirectResponse:
    habit = get_habit_or_404(habit_id)
    habit.active = not habit.active
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/delete")
def delete_habit(habit_id: int) -> RedirectResponse:
    habit = get_habit_or_404(habit_id)
    habits.remove(habit)
    return RedirectResponse("/", status_code=303)


def parse_goal(raw: str) -> int | None:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if not 1 <= value <= 365:
        return None
    return value


@app.get("/api/habits", response_model=list[HabitJson])
def list_habits() -> list[Habit]:
    return habits


@app.post("/api/habits", response_model=list[HabitJson])
def replace_habits(payload: list[HabitIn]) -> list[Habit]:
    """Replace the whole habit list with the one sent by the client."""
    global next_id

    habits[:] = [
        Habit(id=number, name=item.name, goal=item.goal)
        for number, item in enumerate(payload, start=1)
    ]
    next_id = len(habits) + 1
    return habits


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> HTMLResponse | JSONResponse:
    if request.url.path.startswith("/api"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return templates.TemplateResponse(
        request,
        "error.html",
        {"status_code": exc.status_code, "detail": exc.detail},
        status_code=exc.status_code,
    )
