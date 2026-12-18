# -*- coding: utf-8 -*-
"""Test fixtures.

Every test gets a clean database, so no test depends on another's leftovers.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="skillsync-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["STORAGE_DIR"] = f"{_TMP}/storage"
os.environ["DEMO_MODE"] = "true"
os.environ["LLM_API_KEY"] = ""
# The recorded answers in app/ai/cache replay only for the model that recorded
# them, so whether a test saw the model's answer or the dictionary fallback
# depended on the LLM_MODEL in someone's .env. Point the cache somewhere empty:
# the suite then describes the offline path it was written for, on every machine.
os.environ["AI_CACHE_DIR"] = f"{_TMP}/ai-cache"

import pytest  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Syllabus  # noqa: E402
from app.seed.loader import seed_all  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture()
def db(clean_database):
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def seeded(db):
    """The labelled sample dataset."""
    seed_all(db)
    return db.query(Syllabus).filter(Syllabus.is_sample.is_(True)).one()


@pytest.fixture()
def analyzed(db, seeded):
    """Sample dataset with the gap analysis already run."""
    from app.services.gaps import analyze
    analyze(db, seeded, language="ru")
    return seeded


@pytest.fixture()
def client(clean_database):
    """TestClient; the app seeds the sample dataset on startup."""
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c
