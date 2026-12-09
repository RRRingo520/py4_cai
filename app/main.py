from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Habit tracker")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class HabitIn(BaseModel):
    """A habit sent by the browser."""

    name: str = Field(min_length=1, max_length=100)
    goal: int = Field(ge=1, le=365, description="Target number of days")


class Habit(HabitIn):
    """A habit stored by the service."""

    id: int


habits: list[Habit] = [
    Habit(id=1, name="Morning run", goal=30),
    Habit(id=2, name="Read 20 pages", goal=60),
    Habit(id=3, name="Drink 2 litres of water", goal=21),
]


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Return the single page application."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/habits", response_model=list[Habit])
def list_habits() -> list[Habit]:
    return habits


@app.post("/api/habits", response_model=list[Habit])
def update_habits(payload: list[HabitIn]) -> list[Habit]:
    """Replace the whole habit list with the one sent by the browser."""
    updated = [
        Habit(id=number, name=item.name, goal=item.goal)
        for number, item in enumerate(payload, start=1)
    ]
    habits[:] = updated
    return habits
