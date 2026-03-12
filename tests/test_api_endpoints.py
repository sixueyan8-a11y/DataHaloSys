"""Tests for API endpoints using FastAPI TestClient."""
import os
from datetime import datetime
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.dependencies import get_db_session
from app.main import app
from app.models.category import Category
from app.services.api_key_service import generate_api_key


@pytest.fixture(scope="module")
def test_db(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("apitest")
    db_path = tmp / "test.db"
    upload_dir = str(tmp / "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine)

    # Seed preset categories
    session = TestSession()
    presets = [
        Category(
            name="行业资金流", identifier="hy",
            naming_template="{date}_HY.md",
            filename_regex=r"^\d{12}_HY\.md$",
            is_preset=True, is_enabled=True, has_period=False,
        ),
        Category(
            name="排行榜前300", identifier="phb300",
            naming_template="{date}_list_{period}.md",
            filename_regex=r"^\d{12}_list_(mor|aft)\.md$",
            is_preset=True, is_enabled=True, has_period=True,
            period_values='["mor","aft"]',
        ),
        Category(
            name="24小时快讯", identifier="kx",
            naming_template="{date}.md",
            filename_regex=r"^\d{12}\.md$",
            is_preset=True, is_enabled=True, has_period=False,
        ),
    ]
    for p in presets:
        session.add(p)
    session.commit()

    # Generate API keys: one upload, one download
    upload_key, _ = generate_api_key(session, label="test_upload", key_type="upload")
    download_key, _ = generate_api_key(session, label="test_download", key_type="download")
    session.close()

    return {
        "engine": engine,
        "session_factory": TestSession,
        "upload_dir": upload_dir,
        "api_key": upload_key,
        "upload_key": upload_key,
        "download_key": download_key,
    }


@pytest.fixture(scope="module")
def client(test_db):
    def override_get_db():
        session = test_db["session_factory"]()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = override_get_db

    fake_now = datetime(2026, 3, 12, 14, 30)

    with patch("app.services.file_service.settings") as mock_settings, \
         patch("app.services.file_service.datetime") as mock_dt:
        mock_settings.UPLOAD_DIR = test_db["upload_dir"]
        mock_settings.TEMP_DIR = test_db["upload_dir"]
        mock_settings.MAX_UPLOAD_SIZE = 10 * 1024 * 1024
        mock_dt.now.return_value = fake_now
        mock_dt.strptime = datetime.strptime
        with TestClient(app) as c:
            yield c, test_db["upload_key"], test_db["download_key"]

    app.dependency_overrides.clear()


class TestUploadAPI:
    def test_upload_hy_success(self, client):
        c, upload_key, download_key = client
        resp = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": upload_key},
            data={"category": "hy"},
            files={"file": ("anything.md", b"# HY data", "text/markdown")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        # System auto-generates the filename based on mocked time
        assert data["data"]["filename"] == "202603121430_HY.md"
        assert data["data"]["category"] == "hy"
        assert "replaced" in data["data"]

    def test_upload_phb300_auto_period(self, client):
        """With mocked time 14:30 (>=12), period should be aft."""
        c, upload_key, download_key = client
        resp = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": upload_key},
            data={"category": "phb300"},
            files={"file": ("whatever.md", b"# Afternoon", "text/markdown")},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["period"] == "aft"
        assert data["filename"] == "202603121430_list_aft.md"

    def test_upload_kx_success(self, client):
        c, upload_key, download_key = client
        resp = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": upload_key},
            data={"category": "kx"},
            files={"file": ("random_name.txt", b"# News", "text/markdown")},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["filename"] == "202603121430.md"

    def test_upload_overwrite_same_minute(self, client):
        """Uploading the same category in the same minute should overwrite."""
        c, upload_key, download_key = client
        resp1 = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": upload_key},
            data={"category": "kx"},
            files={"file": ("v2.md", b"# Updated news", "text/markdown")},
        )
        assert resp1.status_code == 200
        data = resp1.json()["data"]
        assert data["replaced"] is True

    def test_upload_invalid_category(self, client):
        c, upload_key, download_key = client
        resp = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": upload_key},
            data={"category": "invalid"},
            files={"file": ("test.md", b"# Data", "text/markdown")},
        )
        assert resp.status_code == 400

    def test_upload_invalid_api_key(self, client):
        c, _, _ = client
        resp = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": "invalid_key"},
            data={"category": "hy"},
            files={"file": ("test.md", b"# Data", "text/markdown")},
        )
        assert resp.status_code == 401

    def test_upload_with_download_key_rejected(self, client):
        """Download keys should not work for upload endpoints."""
        c, upload_key, download_key = client
        resp = c.post(
            "/api/v1/upload",
            headers={"X-API-Key": download_key},
            data={"category": "hy"},
            files={"file": ("test.md", b"# Data", "text/markdown")},
        )
        assert resp.status_code == 401


class TestFilesAPI:
    def test_list_all_files(self, client):
        c, upload_key, download_key = client
        resp = c.get("/api/v1/files", headers={"X-API-Key": download_key})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert "files" in data["data"]
        assert "pagination" in data["data"]

    def test_filter_by_category(self, client):
        c, upload_key, download_key = client
        resp = c.get("/api/v1/files?category=phb300", headers={"X-API-Key": download_key})
        assert resp.status_code == 200
        files = resp.json()["data"]["files"]
        for f in files:
            assert f["category"] == "phb300"

    def test_filter_by_period(self, client):
        c, upload_key, download_key = client
        resp = c.get("/api/v1/files?category=phb300&period=aft", headers={"X-API-Key": download_key})
        assert resp.status_code == 200
        files = resp.json()["data"]["files"]
        for f in files:
            assert f["period"] == "aft"

    def test_list_files_no_key(self, client):
        c, _, _ = client
        resp = c.get("/api/v1/files")
        assert resp.status_code == 422

    def test_list_files_invalid_key(self, client):
        c, _, _ = client
        resp = c.get("/api/v1/files", headers={"X-API-Key": "invalid_key"})
        assert resp.status_code == 401

    def test_download_file_no_key(self, client):
        c, _, _ = client
        resp = c.get("/api/v1/files/1/download")
        assert resp.status_code == 422

    def test_download_file_with_key(self, client):
        c, upload_key, download_key = client
        resp = c.get("/api/v1/files/1/download", headers={"X-API-Key": download_key})
        assert resp.status_code == 200

    def test_download_with_upload_key_rejected(self, client):
        """Upload keys should not work for download endpoints."""
        c, upload_key, download_key = client
        resp = c.get("/api/v1/files", headers={"X-API-Key": upload_key})
        assert resp.status_code == 401
