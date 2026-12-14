# Course "Python in Industrial Environment"

## Lab #4

**Author:** Cai Can
**Instructor:** Kiryl Atrokhau
**Topic:** Habits
**Level:** satisfactory
**Application:** https://py4-cai-habit.onrender.com
**Repository:** https://github.com/RRRingo520/py4_cai

## What is implemented

- FastAPI application split into modules: `app/main.py` (routes), `app/db.py`
  (connection), `app/models.py` (tables), `app/store.py` (queries),
  `app/services.py` (streak and progress calculation), `app/templates`,
  `app/static`
- SQLite storage with three related tables: `habits`, `check_ins` (one habit -
  many check-ins; a deleted habit takes its check-ins with it) and `categories`
  (one category - many habits; a deleted category keeps its habits and leaves
  them uncategorised)
- Categories can be created and deleted from the page and from the JSON API;
  a habit can be assigned to one category or to none
- The tables are created on startup and three demo habits with a few check-ins
  are inserted when the database is empty
- A habit has a name, a goal in days and an active flag
- Check in for today and undo the check-in of today
- The current streak counts consecutive checked days ending today or yesterday:
  when today is not checked yet the streak is measured up to yesterday, because
  the current day is not over
- The best streak and the total number of check-ins are kept and shown
- A habit that reaches its goal is marked as achieved; every habit also exposes
  `status`: `0` paused, `1` in progress, `2` completed. The status is derived
  from the stored `active` flag and the computed streak, so it never goes stale
- Active habits can be deactivated and activated again; an inactive habit cannot
  be checked in, but its history is kept
- Jinja2 pages: habit cards with inline editing, progress bar and check-in button
- JSON API with `GET`, `POST`, `PUT`, `PATCH`, `DELETE` and meaningful status
  codes (200, 201, 204, 404, 409, 422)
- A demo clock: `Next day` moves the date the application treats as today, so a
  streak can be shown without waiting for real days. `Reset` returns to the real
  date. This helper exists for the demonstration only
- The data survives a restart because it is stored in `habits.db`

## Habit rules

1. A habit can be checked in once per day and only for today.
2. The streak is the number of consecutive checked days that ends today, or
   yesterday when today is still unchecked.
3. One missed day breaks the streak, but the best streak and the total number of
   check-ins stay.
4. The goal is a number of consecutive days; `progress = streak / goal`.
5. An inactive habit cannot be checked in; its history is kept.
6. Only `active` is stored. Completion is computed from the streak, and the
   `status` field is derived as: `0` paused (not active), `1` in progress
   (active, streak below goal), `2` completed (active, streak at or above goal).
7. A habit belongs to zero or one category. A habit payload accepts
   `category_id`; the response also contains `category_name`.

## API

| Method | Path | Result |
|---|---|---|
| GET | `/api/habits` | 200, list of habits; `?status=0\|1\|2` and `?category_id=1` filter |
| GET | `/api/categories` | 200, list of categories with `habit_count` |
| POST | `/api/categories` | 201, created category |
| DELETE | `/api/categories/{id}` | 204, category deleted; its habits become uncategorised |
| GET | `/api/habits/{id}` | 200, one habit; 404 when missing |
| POST | `/api/habits` | 201, created habit |
| PUT | `/api/habits/{id}` | 200, replaced habit |
| PATCH | `/api/habits/{id}` | 200, patched habit |
| DELETE | `/api/habits/{id}` | 204, habit deleted |
| POST | `/api/habits/{id}/check-in` | 201; 409 when already checked or inactive |
| DELETE | `/api/habits/{id}/check-in` | 204; 404 when there was no check-in |
| GET | `/api/clock` | 200, the date treated as today |
| POST | `/api/clock/next-day` | 200, move the demo clock one day forward |
| POST | `/api/clock/reset` | 200, return to the real date |

Every habit in a response contains `streak`, `best_streak`, `total_check_ins`,
`checked_today`, `achieved`, `status` and `progress` next to the stored fields.

## Running on your computer

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ for the pages and http://127.0.0.1:8000/docs for the
API documentation.

The database file `habits.db` is created in the project root on the first start.
To start from an empty database, stop the application and delete `habits.db`;
the next start creates the tables and the demo data again.

## Deployment

- Hosting: Render (free plan), a Web Service connected to this GitHub repository
- Branch: `main`
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment variable: `PYTHON_VERSION=3.13.0`
- Known limitations:
  - The free instance sleeps after 15 minutes without requests; the first
    request after that takes about a minute.
  - The SQLite file lives on an ephemeral disk, so the data is reset on every
    restart or redeploy. The application creates the tables and the demo data
    again on startup.
  - The demo clock is meant for the demonstration only.
