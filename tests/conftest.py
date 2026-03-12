import os
import sys
import tempfile

import pytest

# Ensure app modules are importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base


@pytest.fixture(scope="session")
def tmp_dir():
    """Create a temporary directory for test uploads."""
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture(scope="session")
def db_engine(tmp_dir):
    """Create a test database engine."""
    db_path = os.path.join(tmp_dir, "test.db")
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    return engine


@pytest.fixture
def db_session(db_engine):
    """Create a fresh database session for each test."""
    Session = sessionmaker(bind=db_engine)
    session = Session()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def upload_dir(tmp_dir):
    """Create a temporary upload directory."""
    upload = os.path.join(tmp_dir, "uploads")
    os.makedirs(upload, exist_ok=True)
    return upload
