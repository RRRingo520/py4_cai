import os
import tempfile
from datetime import date
from pathlib import Path

_TMP_DIR = tempfile.mkdtemp(prefix="py4_cai_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR).as_posix()}/test_habits.db"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "12345678"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import Base, engine
from app.main import app
from app.models import AppClock

# The tests run on a fixed Monday so that a few Next day calls stay in one week.
TEST_TODAY = date(2026, 1, 5)


@pytest.fixture()
def client():
    """A fresh, empty database and a logged-out browser."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        with Session(engine) as session:
            clock = session.get(AppClock, 1)
            clock.today = TEST_TODAY
            session.commit()
        yield test_client


@pytest.fixture()
def second_client(client):
    """Another browser with its own cookie jar, on the same database."""
    with TestClient(app) as test_client:
        yield test_client
