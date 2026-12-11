from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import services, store
from app.store import Habit

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Fill the in-memory store when the application starts."""
    store.reset_demo_data()
    yield


app = FastAPI(title="Habit tracker", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


class HabitCreate(BaseModel):
    """Fields required to create a habit."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(default=30, ge=1, le=365)
    active: bool = True


class HabitReplace(BaseModel):
    """Every editable field, used by PUT."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(ge=1, le=365)
    active: bool = True


class HabitPatch(BaseModel):
    """Only the fields that should change, used by PATCH."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    goal: int | None = Field(default=None, ge=1, le=365)
    active: bool | None = None


class HabitRead(BaseModel):
    """A habit together with the values computed from its check-ins."""

    id: int
    name: str
    goal: int
    active: bool
    streak: int
    best_streak: int
    total_check_ins: int
    checked_today: bool
    achieved: bool
    progress: int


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
        streak=view["streak"],
        best_streak=view["best_streak"],
        total_check_ins=view["total_check_ins"],
        checked_today=view["checked_today"],
        achieved=view["achieved"],
        progress=view["progress"],
    )


def clock_read() -> ClockRead:
    return ClockRead(
        today=store.today(),
        real_today=date.today(),
        is_demo=store.is_demo(),
    )


def get_habit_or_404(habit_id: int) -> Habit:
    habit = store.get_habit(habit_id)
    if habit is None:
        raise HTTPException(status_code=404, detail="Habit not found")
    return habit


def parse_habit_form(name: str, goal: str) -> tuple[str, int] | None:
    clean_name = name.strip()
    try:
        days = int(goal)
    except (TypeError, ValueError):
        return None
    if not clean_name or not 1 <= days <= 365:
        return None
    return clean_name, days


def render_list(
    request: Request,
    show_all: bool,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    today_date = store.today()
    habits = [habit for habit in store.list_habits() if show_all or habit.active]
    views = [services.habit_view(habit, today_date) for habit in habits]
    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "views": views,
            "show_all": show_all,
            "error": error,
            "today": today_date,
            "real_today": date.today(),
            "active_count": sum(1 for habit in store.list_habits() if habit.active),
            "total_count": len(store.list_habits()),
            "checked_today": sum(1 for view in views if view["checked_today"]),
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
    parsed = parse_habit_form(name, goal)
    if parsed is None:
        error = "The name must not be empty and the goal must be 1 to 365 days."
        return render_list(request, show_all=False, error=error, status_code=422)
    clean_name, days = parsed
    store.create_habit(clean_name, days)
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/update", response_class=HTMLResponse)
def update_habit(
    request: Request,
    habit_id: int,
    name: str = Form(""),
    goal: str = Form("30"),
) -> HTMLResponse:
    habit = get_habit_or_404(habit_id)
    parsed = parse_habit_form(name, goal)
    if parsed is None:
        error = "The name must not be empty and the goal must be 1 to 365 days."
        return render_list(request, show_all=True, error=error, status_code=422)
    habit.name, habit.goal = parsed
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/toggle")
def toggle_habit(habit_id: int) -> RedirectResponse:
    habit = get_habit_or_404(habit_id)
    habit.active = not habit.active
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/delete")
def delete_habit(habit_id: int) -> RedirectResponse:
    habit = get_habit_or_404(habit_id)
    store.delete_habit(habit)
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/check-in")
def check_in_habit(habit_id: int) -> RedirectResponse:
    habit = get_habit_or_404(habit_id)
    if habit.active:
        store.check_in(habit, store.today())
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/uncheck")
def uncheck_habit(habit_id: int) -> RedirectResponse:
    habit = get_habit_or_404(habit_id)
    store.remove_check_in(habit, store.today())
    return RedirectResponse("/", status_code=303)


@app.post("/clock/next-day")
def page_next_day() -> RedirectResponse:
    store.next_day()
    return RedirectResponse("/", status_code=303)


@app.post("/clock/reset")
def page_reset_clock() -> RedirectResponse:
    store.reset_clock()
    return RedirectResponse("/", status_code=303)


@app.get("/api/habits", response_model=list[HabitRead])
def api_list_habits() -> list[HabitRead]:
    today_date = store.today()
    return [
        to_read(services.habit_view(habit, today_date))
        for habit in store.list_habits()
    ]


@app.get("/api/habits/{habit_id}", response_model=HabitRead)
def api_get_habit(habit_id: int) -> HabitRead:
    habit = get_habit_or_404(habit_id)
    return to_read(services.habit_view(habit, store.today()))


@app.post("/api/habits", response_model=HabitRead, status_code=201)
def api_create_habit(payload: HabitCreate, response: Response) -> HabitRead:
    habit = store.create_habit(payload.name.strip(), payload.goal)
    habit.active = payload.active
    response.headers["Location"] = f"/api/habits/{habit.id}"
    return to_read(services.habit_view(habit, store.today()))


@app.put("/api/habits/{habit_id}", response_model=HabitRead)
def api_replace_habit(habit_id: int, payload: HabitReplace) -> HabitRead:
    habit = get_habit_or_404(habit_id)
    habit.name = payload.name.strip()
    habit.goal = payload.goal
    habit.active = payload.active
    return to_read(services.habit_view(habit, store.today()))


@app.patch("/api/habits/{habit_id}", response_model=HabitRead)
def api_patch_habit(habit_id: int, payload: HabitPatch) -> HabitRead:
    habit = get_habit_or_404(habit_id)
    if payload.name is not None:
        habit.name = payload.name.strip()
    if payload.goal is not None:
        habit.goal = payload.goal
    if payload.active is not None:
        habit.active = payload.active
    return to_read(services.habit_view(habit, store.today()))


@app.delete("/api/habits/{habit_id}", status_code=204)
def api_delete_habit(habit_id: int) -> Response:
    habit = get_habit_or_404(habit_id)
    store.delete_habit(habit)
    return Response(status_code=204)


@app.post("/api/habits/{habit_id}/check-in", response_model=HabitRead, status_code=201)
def api_check_in(habit_id: int) -> HabitRead:
    habit = get_habit_or_404(habit_id)
    if not habit.active:
        raise HTTPException(status_code=409, detail="Habit is not active")
    if not store.check_in(habit, store.today()):
        raise HTTPException(status_code=409, detail="Habit is already checked in today")
    return to_read(services.habit_view(habit, store.today()))


@app.delete("/api/habits/{habit_id}/check-in", status_code=204)
def api_remove_check_in(habit_id: int) -> Response:
    habit = get_habit_or_404(habit_id)
    if not store.remove_check_in(habit, store.today()):
        raise HTTPException(status_code=404, detail="No check-in for today")
    return Response(status_code=204)


@app.get("/api/clock", response_model=ClockRead)
def api_get_clock() -> ClockRead:
    return clock_read()


@app.post("/api/clock/next-day", response_model=ClockRead)
def api_next_day() -> ClockRead:
    store.next_day()
    return clock_read()


@app.post("/api/clock/reset", response_model=ClockRead)
def api_reset_clock() -> ClockRead:
    store.reset_clock()
    return clock_read()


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
