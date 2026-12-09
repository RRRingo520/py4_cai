# Course "Python in Industrial Environment"

## Lab #4

**Author:** Cai Can
**Instructor:** Kiryl Atrokhau
**Topic:** Habits
**Level:** satisfactory
**Application:** to be added after deployment
**Repository:** https://github.com/RRRingo520/py4_cai

## What is implemented

- FastAPI application in `app/main.py`
- `GET /api/habits` returns the current habit list as JSON
- `POST /api/habits` replaces the whole habit list with the one sent by the browser
- Single page `app/static/index.html` with plain JavaScript (`app/static/app.js`):
  load the habits, add a row, remove a row and save the whole list
- Stylesheet in `app/static/style.css`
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
