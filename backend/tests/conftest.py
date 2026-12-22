import os

# Must be set BEFORE the app is imported, because the DB engine is built at import time.
os.environ["DATABASE_URL"] = "sqlite:///./test_twiggy.db"
if os.path.exists("test_twiggy.db"):
    os.remove("test_twiggy.db")

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # the `with` runs startup: create tables + seed
        yield c