# Course "Python in Industrial Environment"

## Lab #4

**Author:** Cai Can
**Instructor:** Kiryl Atrokhau
**Topic:** Habits
**Level:** excellent
**Application:** https://py4-cai-habit.onrender.com
**Repository:** https://github.com/RRRingo520/py4_cai

## What is implemented

- FastAPI application split into modules: `app/main.py` (application and
  middleware), `app/config.py` (settings), `app/db.py` (connection),
  `app/models.py` (tables), `app/auth.py` (passwords and login),
  `app/services.py` (queries and calculations), `app/routers/` (accounts, pages,
  JSON API), `app/templates`, `app/static`
- SQLite storage with related tables: `users`, `categories`, `habits`,
  `habit_targets`, `check_ins` and `app_clock` (a deleted habit takes its
  check-ins and target history with it; a deleted category keeps its habits and
  leaves them uncategorised)
- Accounts: register, log in and log out; passwords are stored as Argon2 hashes
- Every page needs a login; without one the browser is sent to `/login`
- Every user sees and changes only their own habits and categories; another
  user's record answers 404
- The administrator gets a default list of categories and habits for the
  demonstration; a new user gets the default categories (Health, Learning) but
  starts with an empty habit list and creates their own habits; no check-ins
  are pre-seeded, so the weekly statistics start empty ("None") for everyone
- Errors are shown on the page: username already taken, wrong username or
  password, different passwords, invalid name or goal
- A habit has a name, a **weekly target** (`goal`, 1-7 days per week), an active
  flag and zero or one category
- Check in for today and undo the check-in of today; a habit is never finished,
  it can be checked in every week
- Weekly statistics: progress ring for the current week, the seven days of the
  week, whether the target was met, extra check-ins, consecutive weeks that met
  the target (streak), best streak, bonus weeks and bonus days; the **Stats**
  button opens the last 8 weeks with done / target / result per week, starting
  at the week of the first check-in (the current week shows "In progress" until
  it is met); a habit without any check-in shows "None"
- Status: `0` paused, `1` in progress, `2` weekly goal met this week (it resets
  every Monday; there is no permanent "completed" state)
- When a week is met with extra check-ins the ring becomes fully solid and gets
  hotter with every extra day; a perfect week (target 7, all 7 days) is golden
- A streak is counted in **weeks**; the target of each past week is stored, so
  changing the goal does not rewrite earlier weeks
- Jinja2 pages: habit cards with a progress ring, week dots, check-in button,
  filters by status and category, a **New habit** dialog, an **Edit** dialog
  (name, weekly target, category), a **Stats** dialog and a **Categories**
  dialog (create and delete categories)
- JSON API with `GET`, `POST`, `PUT`, `PATCH`, `DELETE` and meaningful status
  codes (200, 201, 204, 401, 404, 409, 422)
- Automated tests: `pytest` runs 26 tests on a temporary SQLite database; the
  working `habits.db` is never touched
- A demo clock for the administrator only: `Next day` moves the date the
  application treats as today; `Reset` returns to the real date **and deletes
  every check-in except the ones of the real today, for all users** (the clock
  is shared). The buttons are hidden from regular users and the clock routes
  answer 403 for them. The clock is a helper for the demonstration only
- API documentation at `/docs` (Swagger UI), where a logged-in browser can try
  every request
- The data survives a restart because it is stored in `habits.db`

## Accounts and API authentication

Pages and API share one signed session cookie (`SessionMiddleware` in
`main.py`, key from `SECRET_KEY`).

How the cookie works:

- After `/login` or `/register` the server puts the user id into
  `request.session` and answers `303` with the cookie `session=...`. The cookie
  is **signed, not encrypted**: its content is readable, but the signature
  cannot be forged without `SECRET_KEY`, so a changed user id is rejected.
- `/logout` is a **POST** form (a GET link could be triggered by another site):
  `request.session.clear()` empties the session and the response replaces the
  cookie with an empty one.
- Cookie flags: `HttpOnly` (JavaScript cannot read it), `SameSite=Lax` (not sent
  with cross-site POSTs, which stops CSRF), `Max-Age=1209600` (two weeks),
  `Secure` when `COOKIE_SECURE=1` or on Render (HTTPS only).
- A request without a valid session: a page redirects to `/login`, a request
  to `/api/...` answers `401` with a JSON body.
- To call the API from a script or from `/docs`, first log in in the browser on
  the same host, then send the cookie (`curl -c cookies.txt -X POST .../login`
  and later `curl -b cookies.txt .../api/habits`). From `/docs` in a browser
  that is already logged in the session cookie is sent automatically.
- The user is read from the database on every request, so a deleted user is cut
  off at once.
- A forged cookie is treated as anonymous: `curl -b
  'session=eyJ1c2VyX2lkIjogMX0=.abcdef.ghijkl' http://127.0.0.1:8000/` answers
  `303` to `/login`, and the same cookie on `/api/habits` answers `401`.

## Administrator

- The administrator is created automatically on startup, only if the database
  has no administrator yet, from `ADMIN_USERNAME` (default `admin`) and
  `ADMIN_PASSWORD` (default `12345678`). The password is read only at that
  moment: changing the variable later changes nothing.
- The page `/admin/users` (only for `is_admin` users; a regular user gets 403,
  a guest is sent to `/login`) shows the users with the number of their active
  and all habits, which the database counts in one query
  (`outerjoin` + `group_by` + `func.count(...).filter(...)`), and allows adding
  a user and deleting a user with all their habits.
- An administrator cannot be deleted, so the service always keeps at least one.
- The role is the `users.is_admin` column; it is set only by the startup
  administrator creation, there is no way to become an administrator through
  the site.
- There is no self-registration for the administrator; the default account
  exists on Render too, because Render's disk resets and startup recreates it.

## Habit rules (weekly model)

1. A habit has a weekly target, `goal` from 1 to 7 (presets: once a week up to
   every day). A week is Monday to Sunday.
2. A habit can be checked in once per day and only for today. A paused habit
   cannot be checked in; a paused week counts as a missed week.
3. A week is **met** when its number of check-ins is at least the target that
   was in force during that week.
4. **Week streak**: number of consecutive met weeks. The current (unfinished)
   week does not break the streak while it is still open; when it ends without
   the target, the streak resets. `best_week_streak` keeps the longest run.
5. **Target snapshot**: the target of every week is stored in `habit_targets`.
   Changing the goal updates the current week (and the future) only; earlier
   weeks keep their own target, so the past is not rewritten.
6. **Bonus**: a week is a bonus week when it was met and had extra check-ins
   (`count > target`). A **perfect week** is target 7 with all 7 days checked;
   it also counts as a bonus week. Bonus weeks and bonus days accumulate over
   time, need not be consecutive and are never reset.
7. Status: `0` paused, `1` in progress, `2` weekly goal met this week. It is
   derived from the current week and resets on Monday.
8. Daily streaks of consecutive days are not counted: with a weekly target of
   3 they would always be 1 (Mon/Wed/Fri), so the streak is measured in weeks.
9. Categories and habits of one user are private: ids of other users answer 404.

## API

| Method | Path | Result |
|---|---|---|
| GET | `/api/habits` | 200; `?status=0\|1\|2` and `?category_id=1` filter |
| GET | `/api/habits/{id}` | 200; 404 when missing or another user's |
| POST | `/api/habits` | 201, created habit (`name`, `goal` 1-7, `active`, `category_id`) |
| PUT | `/api/habits/{id}` | 200, replaced habit |
| PATCH | `/api/habits/{id}` | 200, patched habit |
| DELETE | `/api/habits/{id}` | 204 |
| POST | `/api/habits/{id}/check-in` | 201; 409 when already checked or paused |
| DELETE | `/api/habits/{id}/check-in` | 204; 404 when there was no check-in |
| GET | `/api/categories` | 200 with `habit_count` |
| POST | `/api/categories` | 201; 409 when the name exists for this user |
| DELETE | `/api/categories/{id}` | 204 |
| GET | `/api/clock` | 200, the date treated as today |
| POST | `/api/clock/next-day` | 200; administrator only (403 otherwise) |
| POST | `/api/clock/reset` | 200; administrator only; drops every check-in except today |

A habit in a response contains the stored fields plus the computed ones:
`status`, `week_start`, `week_target`, `week_check_ins`, `week_met`,
`week_extra`, `week_perfect`, `week_days`, `progress`, `week_streak`,
`best_week_streak`, `bonus_weeks`, `bonus_days`, `total_check_ins`,
`checked_today`, `category_name`, and `weeks` (the last 8 weeks with
`week_start`, `week_end`, `count`, `target`, `met`, `extra`, `perfect`,
`current`).

Every `/api/...` request without a login answers `401`.

## Project structure

| File | What is inside |
|---|---|
| `app/main.py` | application, lifespan, session middleware, error handlers, routers |
| `app/config.py` | database URL, `SECRET_KEY`, admin, default categories and habits |
| `app/db.py` | engine, `Base`, `get_db`, `utcnow` |
| `app/models.py` | `User`, `Category`, `Habit`, `HabitTarget`, `CheckIn`, `AppClock` |
| `app/auth.py` | password hashing, session helpers, `current_user`, register |
| `app/services.py` | weekly calculations, queries, operations |
| `app/routers/accounts.py` | `/login`, `/register`, `/logout`, `/admin/users` |
| `app/routers/pages.py` | HTML pages and forms |
| `app/routers/api.py` | JSON API |
| `app/templates/` | Jinja2 templates (including `users.html`) |
| `app/static/` | stylesheet and the dialog helper script |
| `tests/` | pytest tests: `conftest.py`, `helpers.py`, `test_api.py`, `test_pages.py` |

## Tests

```bash
pip install -r requirements.txt
pytest
```

The test suite uses its own temporary SQLite database: `tests/conftest.py`
points `DATABASE_URL` at a file in a temporary folder before the app is
imported, and every test works on an empty database with the demo clock fixed
to a Monday. The working `habits.db` is never touched.

Covered: registration and login, duplicate username, wrong password, logout,
401 for the API without a login, 303 for pages without a login, create, read,
update (PUT and PATCH), delete, 404, 422, 409, another user's records answer
404, check-in and undo, weekly streak, extra check-ins and bonus weeks, a goal
change recomputing the current week, the administrator pages, the admin-only
demo clock and the categories API.

## Running on your computer

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ ; it sends you to `/login`. Register an account
(username 3-30 characters, password at least 8 characters) and you are logged in
at once. The API documentation is at http://127.0.0.1:8000/docs ; the
administrator account is `admin` / `12345678` by default (see below).

The database file `habits.db` is created in the project root on the first start.
After a change in `models.py` delete the old file; `create_all` does not change
existing tables. The weekly model added the `habit_targets` table, so an old
`habits.db` from an earlier version must be deleted once (also true on Render
after a deploy with new tables). Python 3.11 or newer is required (tested with
3.13).

Environment variables (all optional locally):

- `SECRET_KEY` - signs the session cookie; without it a random key is made on
  every start, so local restarts log everybody out
- `ADMIN_USERNAME` / `ADMIN_PASSWORD` - the administrator created on startup if
  none exists; defaults `admin` / `12345678` (change them in production)
- `COOKIE_SECURE` - `1` adds the `Secure` flag to the session cookie (HTTPS
  only); on Render it is on automatically, locally it is off because the site
  runs over HTTP
- `DATABASE_URL` - defaults to `sqlite:///habits.db`
- `PYTHON_VERSION` - used by Render

## Deployment

- Hosting: Render (free plan), a Web Service connected to this GitHub repository
- Address: https://py4-cai-habit.onrender.com/ (also `/docs` and `/api/...`)
- Branch: `main`
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment variables: `PYTHON_VERSION=3.13.0`, `SECRET_KEY` (set any long
  random string in the Render dashboard so logins survive a restart),
  `ADMIN_PASSWORD` (optional, the default `12345678` is used when unset);
  `COOKIE_SECURE` is on automatically on Render because the site is HTTPS
- Known limitations:
  - The free instance sleeps after 15 minutes without requests; the first
    request after that takes about a minute.
  - The SQLite file lives on an ephemeral disk, so the data (including
    registered users) is reset on every restart or redeploy. The application
    creates the tables again on startup.
  - The demo clock is meant for the demonstration only.
