# Course "Python in Industrial Environment"

## Lab #4

**Author:** Cai Can
**Instructor:** Kiryl Atrokhau
**Topic:** Habits
**Level:** satisfactory
**Application:** https://py4-cai-habit.onrender.com
**Repository:** https://github.com/RRRingo520/py4_cai

## What is implemented

- FastAPI application split into modules: `app/main.py` (application and
  middleware), `app/config.py` (settings), `app/db.py` (connection),
  `app/models.py` (tables), `app/auth.py` (passwords and login),
  `app/services.py` (queries and calculations), `app/routers/` (accounts, pages,
  JSON API), `app/templates`, `app/static`
- SQLite storage with four related tables: `users`, `habits`, `categories` and
  `check_ins` (a deleted habit takes its check-ins with it; a deleted category
  keeps its habits and leaves them uncategorised)
- Accounts: register, log in and log out; passwords are stored as Argon2 hashes
- Every page needs a login; without one the browser is sent to `/login`
- Every user sees and changes only their own habits and categories; another
  user's record answers 404
- A new user gets a default list of categories and habits that they can change
- Errors are shown on the page: username already taken, wrong username or
  password, different passwords, invalid name or goal
- A habit has a name, a goal in days and an active flag
- Check in for today and undo the check-in of today
- The current streak counts consecutive checked days ending today or yesterday;
  the best streak and the total number of check-ins are kept and shown
- When the streak reaches the goal the habit is completed: `completed_at` is set
  and the habit is locked (no more check-ins, undo, edits or deactivation; it
  can only be deleted); status is `0` paused, `1` in progress, `2` completed
- A habit belongs to zero or one category; categories can be created and deleted
- Jinja2 pages: habit cards with inline editing, progress bar and check-in
  button, filters by status and category
- JSON API with `GET`, `POST`, `PUT`, `PATCH`, `DELETE` and meaningful status
  codes (200, 201, 204, 401, 404, 409, 422)
- A demo clock: `Next day` moves the date the application treats as today.
  `Reset` returns to the real date. This helper exists for the demonstration only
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

## Habit rules

1. A habit can be checked in once per day and only for today.
2. The streak is the number of consecutive checked days that ends today, or
   yesterday when today is still unchecked.
3. One missed day breaks the streak, but the best streak and the total number of
   check-ins stay.
4. The goal is a number of consecutive days; `progress = streak / goal`.
5. An inactive habit cannot be checked in; its history is kept.
6. Completion is stored in `habits.completed_at` (a date). It is set once the
   streak reaches the goal, both after a check-in and after the goal is lowered
   by an edit. The status is then `2` forever: it does not drop when days pass
   or when the habit is paused. A completed habit is locked: check-in, undo,
   editing (PUT/PATCH) and deactivation answer `409`, the page shows disabled
   fields and only the Delete button. Otherwise `status` is `0` paused (not
   active) or `1` in progress.
7. A habit belongs to zero or one category. The response also contains
   `category_name` and `completed_at`.
8. Categories and habits of one user are private: ids of other users answer 404.

## API

| Method | Path | Result |
|---|---|---|
| GET | `/api/habits` | 200; `?status=0\|1\|2` and `?category_id=1` filter |
| GET | `/api/habits/{id}` | 200; 404 when missing or another user's |
| POST | `/api/habits` | 201, created habit |
| PUT | `/api/habits/{id}` | 200, replaced habit |
| PATCH | `/api/habits/{id}` | 200, patched habit |
| DELETE | `/api/habits/{id}` | 204 |
| POST | `/api/habits/{id}/check-in` | 201; 409 when already checked or inactive |
| DELETE | `/api/habits/{id}/check-in` | 204; 404 when there was no check-in |
| GET | `/api/categories` | 200 with `habit_count` |
| POST | `/api/categories` | 201; 409 when the name exists for this user |
| DELETE | `/api/categories/{id}` | 204 |
| GET | `/api/clock` | 200, the date treated as today |
| POST | `/api/clock/next-day` | 200 |
| POST | `/api/clock/reset` | 200 |

Every `/api/...` request without a login answers `401`.

## Project structure

| File | What is inside |
|---|---|
| `app/main.py` | application, lifespan, session middleware, error handlers, routers |
| `app/config.py` | database URL, `SECRET_KEY`, default categories and habits |
| `app/db.py` | engine, `Base`, `get_db`, `utcnow` |
| `app/models.py` | `User`, `Category`, `Habit`, `CheckIn`, `AppClock` |
| `app/auth.py` | password hashing, session helpers, `current_user`, register |
| `app/services.py` | queries, streak and status calculations, operations |
| `app/routers/accounts.py` | `/login`, `/register`, `/logout`, `/admin/users` |
| `app/routers/pages.py` | HTML pages and forms |
| `app/routers/api.py` | JSON API |
| `app/templates/` | Jinja2 templates (including `users.html`) |
| `app/static/` | stylesheet |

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
at once.

The database file `habits.db` is created in the project root on the first start.
After a change in `models.py` delete the old file; `create_all` does not change
existing tables. This step added the `users` table and `user_id` columns, so an
old `habits.db` must be deleted once, including on Render after the new deploy.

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
