"""The application: lifespan, session middleware, error handlers, routers."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

import app.models  # noqa: F401  registers the tables in Base.metadata
from app import auth, services
from app.auth import NotAuthenticated
from app.config import COOKIE_SECURE, SECRET_KEY, SESSION_MAX_AGE, STATIC_DIR
from app.db import Base, engine
from app.routers import accounts, api, pages
from app.routers.pages import templates


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create the tables and the demo clock when the application starts."""
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        services.today(session)
        session.commit()
        auth.ensure_admin(session)
    yield


app = FastAPI(title="Habit tracker", lifespan=lifespan)

# Keeps the login in a signed cookie: the browser cannot change it without the key.
# same_site="lax": the browser does not send the cookie with POST requests that
# come from other sites, which stops forged forms (CSRF).
# https_only: the Secure flag, on for HTTPS (Render) and off for local http.
# httponly is always on: JavaScript cannot read the cookie.
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    same_site="lax",
    https_only=COOKIE_SECURE,
    max_age=SESSION_MAX_AGE,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(NotAuthenticated)
async def not_authenticated(request: Request, exc: NotAuthenticated):
    """A page without a login goes to /login; the JSON API answers 401."""
    if request.url.path.startswith("/api"):
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
):
    if request.url.path.startswith("/api"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return templates.TemplateResponse(
        request,
        "error.html",
        {"status_code": exc.status_code, "detail": exc.detail},
        status_code=exc.status_code,
    )


app.include_router(accounts.router)
app.include_router(api.router)
app.include_router(pages.router)
