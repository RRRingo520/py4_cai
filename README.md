# Course "Python in Industrial Environment"

## Lab #4

**Author:** Cai Can
**Instructor:** Kiryl Atrokhau
**Topic:** Habits
**Level:** satisfactory
**Application:** to be added after deployment
**Repository:** https://github.com/RRRingo520/py4_cai

## What is implemented

- FastAPI application in `app/main.py` with Jinja2 templates in `app/templates`
- Habit list page that shows the active habits; `?show=all` also shows inactive ones
- Create a habit with `POST /habits`
- Update a habit with `POST /habits/{id}/update`
- Activate or deactivate a habit with `POST /habits/{id}/toggle`
- Delete a habit with `POST /habits/{id}/delete`
- JSON API: `GET /api/habits` and `POST /api/habits` (replaces the whole list)
- Error page for unknown records; the JSON API answers with JSON errors
- Data is kept in memory for now; the database is added in the next step

## Running on your computer

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ for the page and http://127.0.0.1:8000/docs for the API
documentation.

## Deployment

Not deployed yet.
