from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import services, store
from app.db import Base, SessionLocal, engine, get_db
from app.models import Category, Habit

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create the tables and the demo data when the application starts."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        store.seed_demo_data(db)
    yield


app = FastAPI(title="Habit tracker", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class CategoryRead(BaseModel):
    id: int
    name: str
    created_at: datetime
    habit_count: int


class HabitCreate(BaseModel):
    """Fields required to create a habit."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(default=30, ge=1, le=365)
    active: bool = True
    category_id: int | None = None


class HabitReplace(BaseModel):
    """Every editable field, used by PUT."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(ge=1, le=365)
    active: bool = True
    category_id: int | None = None


class HabitPatch(BaseModel):
    """Only the fields that should change, used by PATCH."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    goal: int | None = Field(default=None, ge=1, le=365)
    active: bool | None = None
    category_id: int | None = None


class HabitRead(BaseModel):
    """A habit together with the values computed from its check-ins."""

    id: int
    name: str
    goal: int
    active: bool
    created_at: datetime
    category_id: int | None
    category_name: str | None
    streak: int
    best_streak: int
    total_check_ins: int
    checked_today: bool
    achieved: bool
    status: int = Field(description="0 paused, 1 in progress, 2 completed")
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
        created_at=habit.created_at,
        category_id=habit.category_id,
        category_name=habit.category.name if habit.category else None,
        streak=view["streak"],
        best_streak=view["best_streak"],
        total_check_ins=view["total_check_ins"],
        checked_today=view["checked_today"],
        achieved=view["achieved"],
        status=view["status"],
        progress=view["progress"],
    )


def to_category_read(category: Category, habit_count: int) -> CategoryRead:
    return CategoryRead(
        id=category.id,
        name=category.name,
        created_at=category.created_at,
        habit_count=habit_count,
    )


def clock_read(db: Session) -> ClockRead:
    return ClockRead(
        today=store.today(db),
        real_today=date.today(),
        is_demo=store.is_demo(db),
    )


def get_habit_or_404(db: Session, habit_id: int) -> Habit:
    habit = store.get_habit(db, habit_id)
    if habit is None:
        raise HTTPException(status_code=404, detail="Habit not found")
    return habit


def get_category_or_404(db: Session, category_id: int) -> Category:
    category = store.get_category(db, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return category


def check_category_exists(db: Session, category_id: int | None) -> None:
    if category_id is not None and store.get_category(db, category_id) is None:
        raise HTTPException(status_code=422, detail="Category does not exist")


def parse_habit_form(name: str, goal: str, category_raw: str) -> tuple[str, int, int | None] | None:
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
    db: Session,
    show_all: bool,
    status_filter: str = "",
    category_filter: int | None = None,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    today_date = store.today(db)
    habits = store.list_habits(db)
    if not show_all and not status_filter:
        habits = [habit for habit in habits if habit.active]
    views = [
        services.habit_view(habit, store.checked_dates(db, habit.id), today_date)
        for habit in habits
    ]
    if status_filter:
        views = [view for view in views if view["status"] == int(status_filter)]
    if category_filter is not None:
        views = [view for view in views if view["habit"].category_id == category_filter]
    counts = store.category_habit_counts(db)
    categories = [
        {"category": category, "habit_count": counts.get(category.id, 0)}
        for category in store.list_categories(db)
    ]
    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "views": views,
            "show_all": show_all,
            "status_filter": status_filter,
            "category_filter": category_filter,
            "categories": categories,
            "error": error,
            "today": today_date,
            "real_today": date.today(),
            "active_count": len([habit for habit in store.list_habits(db) if habit.active]),
            "total_count": len(store.list_habits(db)),
            "checked_today": sum(1 for view in views if view["checked_today"]),
        },
        status_code=status_code,
    )


@app.get("/", response_class=HTMLResponse)
def habit_list(
    request: Request,
    show: str = "",
    status: str = "",
    category_id: str = "",
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Show the active habits, optionally filtered by status or category."""
    if status not in {"", "0", "1", "2"}:
        raise HTTPException(status_code=422, detail="status must be 0, 1 or 2")
    category_filter: int | None = None
    if category_id.strip():
        try:
            category_filter = int(category_id)
        except ValueError as error:
            raise HTTPException(status_code=422, detail="category_id must be a number") from error
    return render_list(
        request,
        db,
        show_all=show == "all",
        status_filter=status,
        category_filter=category_filter,
    )


@app.post("/categories")
def create_category_page(name: str = Form(""), db: Session = Depends(get_db)) -> RedirectResponse:
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 50:
        raise HTTPException(status_code=422, detail="The name must be 1 to 50 characters")
    store.create_category(db, clean_name)
    return RedirectResponse("/", status_code=303)


@app.post("/categories/{category_id}/delete")
def delete_category_page(category_id: int, db: Session = Depends(get_db)) -> RedirectResponse:
    category = get_category_or_404(db, category_id)
    store.delete_category(db, category)
    return RedirectResponse("/", status_code=303)


@app.post("/habits", response_class=HTMLResponse)
def create_habit(
    request: Request,
    name: str = Form(""),
    goal: str = Form("30"),
    category_id: str = Form(""),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    parsed = parse_habit_form(name, goal, category_id)
    if parsed is None or (
        parsed[2] is not None and store.get_category(db, parsed[2]) is None
    ):
        error = "The name must not be empty, the goal must be 1 to 365 days."
        return render_list(request, db, show_all=False, error=error, status_code=422)
    clean_name, days, category = parsed
    store.create_habit(db, clean_name, days, category)
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/update", response_class=HTMLResponse)
def update_habit(
    request: Request,
    habit_id: int,
    name: str = Form(""),
    goal: str = Form("30"),
    category_id: str = Form(""),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    habit = get_habit_or_404(db, habit_id)
    parsed = parse_habit_form(name, goal, category_id)
    if parsed is None or (
        parsed[2] is not None and store.get_category(db, parsed[2]) is None
    ):
        error = "The name must not be empty, the goal must be 1 to 365 days."
        return render_list(request, db, show_all=True, error=error, status_code=422)
    habit.name, habit.goal, habit.category_id = parsed
    db.commit()
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/toggle")
def toggle_habit(habit_id: int, db: Session = Depends(get_db)) -> RedirectResponse:
    habit = get_habit_or_404(db, habit_id)
    habit.active = not habit.active
    db.commit()
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/delete")
def delete_habit(habit_id: int, db: Session = Depends(get_db)) -> RedirectResponse:
    habit = get_habit_or_404(db, habit_id)
    store.delete_habit(db, habit)
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/check-in")
def check_in_habit(habit_id: int, db: Session = Depends(get_db)) -> RedirectResponse:
    habit = get_habit_or_404(db, habit_id)
    if habit.active:
        store.check_in(db, habit, store.today(db))
    return RedirectResponse("/", status_code=303)


@app.post("/habits/{habit_id}/uncheck")
def uncheck_habit(habit_id: int, db: Session = Depends(get_db)) -> RedirectResponse:
    habit = get_habit_or_404(db, habit_id)
    store.remove_check_in(db, habit, store.today(db))
    return RedirectResponse("/", status_code=303)


@app.post("/clock/next-day")
def page_next_day(db: Session = Depends(get_db)) -> RedirectResponse:
    store.next_day(db)
    return RedirectResponse("/", status_code=303)


@app.post("/clock/reset")
def page_reset_clock(db: Session = Depends(get_db)) -> RedirectResponse:
    store.reset_clock(db)
    return RedirectResponse("/", status_code=303)


@app.get("/api/categories", response_model=list[CategoryRead])
def api_list_categories(db: Session = Depends(get_db)) -> list[CategoryRead]:
    counts = store.category_habit_counts(db)
    return [
        to_category_read(category, counts.get(category.id, 0))
        for category in store.list_categories(db)
    ]


@app.post("/api/categories", response_model=CategoryRead, status_code=201)
def api_create_category(
    payload: CategoryCreate, response: Response, db: Session = Depends(get_db)
) -> CategoryRead:
    category = store.create_category(db, payload.name.strip())
    response.headers["Location"] = f"/api/categories/{category.id}"
    return to_category_read(category, 0)


@app.delete("/api/categories/{category_id}", status_code=204)
def api_delete_category(category_id: int, db: Session = Depends(get_db)) -> Response:
    category = get_category_or_404(db, category_id)
    store.delete_category(db, category)
    return Response(status_code=204)


@app.get("/api/habits", response_model=list[HabitRead])
def api_list_habits(
    status: int | None = Query(
        default=None,
        ge=0,
        le=2,
        description="0 paused, 1 in progress, 2 completed",
    ),
    category_id: int | None = Query(default=None, description="Filter by category"),
    db: Session = Depends(get_db),
) -> list[HabitRead]:
    today_date = store.today(db)
    habits = store.list_habits(db)
    if category_id is not None:
        habits = [habit for habit in habits if habit.category_id == category_id]
    views = [
        services.habit_view(habit, store.checked_dates(db, habit.id), today_date)
        for habit in habits
    ]
    if status is not None:
        views = [view for view in views if view["status"] == status]
    return [to_read(view) for view in views]


@app.get("/api/habits/{habit_id}", response_model=HabitRead)
def api_get_habit(habit_id: int, db: Session = Depends(get_db)) -> HabitRead:
    habit = get_habit_or_404(db, habit_id)
    return to_read(
        services.habit_view(habit, store.checked_dates(db, habit.id), store.today(db))
    )


@app.post("/api/habits", response_model=HabitRead, status_code=201)
def api_create_habit(
    payload: HabitCreate, response: Response, db: Session = Depends(get_db)
) -> HabitRead:
    check_category_exists(db, payload.category_id)
    habit = store.create_habit(db, payload.name.strip(), payload.goal, payload.category_id)
    if not payload.active:
        habit.active = False
        db.commit()
    response.headers["Location"] = f"/api/habits/{habit.id}"
    return to_read(services.habit_view(habit, set(), store.today(db)))


@app.put("/api/habits/{habit_id}", response_model=HabitRead)
def api_replace_habit(
    habit_id: int, payload: HabitReplace, db: Session = Depends(get_db)
) -> HabitRead:
    habit = get_habit_or_404(db, habit_id)
    check_category_exists(db, payload.category_id)
    habit.name = payload.name.strip()
    habit.goal = payload.goal
    habit.active = payload.active
    habit.category_id = payload.category_id
    db.commit()
    return to_read(
        services.habit_view(habit, store.checked_dates(db, habit.id), store.today(db))
    )


@app.patch("/api/habits/{habit_id}", response_model=HabitRead)
def api_patch_habit(
    habit_id: int, payload: HabitPatch, db: Session = Depends(get_db)
) -> HabitRead:
    habit = get_habit_or_404(db, habit_id)
    if payload.category_id is not None:
        check_category_exists(db, payload.category_id)
        habit.category_id = payload.category_id
    if payload.name is not None:
        habit.name = payload.name.strip()
    if payload.goal is not None:
        habit.goal = payload.goal
    if payload.active is not None:
        habit.active = payload.active
    db.commit()
    return to_read(
        services.habit_view(habit, store.checked_dates(db, habit.id), store.today(db))
    )


@app.delete("/api/habits/{habit_id}", status_code=204)
def api_delete_habit(habit_id: int, db: Session = Depends(get_db)) -> Response:
    habit = get_habit_or_404(db, habit_id)
    store.delete_habit(db, habit)
    return Response(status_code=204)


@app.post("/api/habits/{habit_id}/check-in", response_model=HabitRead, status_code=201)
def api_check_in(habit_id: int, db: Session = Depends(get_db)) -> HabitRead:
    habit = get_habit_or_404(db, habit_id)
    if not habit.active:
        raise HTTPException(status_code=409, detail="Habit is not active")
    today_date = store.today(db)
    if not store.check_in(db, habit, today_date):
        raise HTTPException(status_code=409, detail="Habit is already checked in today")
    return to_read(
        services.habit_view(habit, store.checked_dates(db, habit.id), today_date)
    )


@app.delete("/api/habits/{habit_id}/check-in", status_code=204)
def api_remove_check_in(habit_id: int, db: Session = Depends(get_db)) -> Response:
    habit = get_habit_or_404(db, habit_id)
    if not store.remove_check_in(db, habit, store.today(db)):
        raise HTTPException(status_code=404, detail="No check-in for today")
    return Response(status_code=204)


@app.get("/api/clock", response_model=ClockRead)
def api_get_clock(db: Session = Depends(get_db)) -> ClockRead:
    return clock_read(db)


@app.post("/api/clock/next-day", response_model=ClockRead)
def api_next_day(db: Session = Depends(get_db)) -> ClockRead:
    store.next_day(db)
    return clock_read(db)


@app.post("/api/clock/reset", response_model=ClockRead)
def api_reset_clock(db: Session = Depends(get_db)) -> ClockRead:
    store.reset_clock(db)
    return clock_read(db)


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
