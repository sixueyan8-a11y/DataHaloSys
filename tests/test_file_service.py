"""Tests for file upload auto-naming, storage, and retrieval."""
import os
import re
from datetime import datetime
from unittest.mock import patch

import pytest

from app.exceptions import (
    CategoryNotFoundError,
    FilenameValidationError,
)
from app.models.category import Category
from app.services.file_service import (
    generate_filename,
    get_category_stats,
    get_files,
    process_upload,
    validate_filename,
)


# ---------------------------------------------------------------------------
# Helper to build lightweight mock Category objects
# ---------------------------------------------------------------------------
def _make_cat(identifier, template, regex, has_period=False):
    class MockCat:
        pass
    cat = MockCat()
    cat.identifier = identifier
    cat.naming_template = template
    cat.filename_regex = regex
    cat.has_period = has_period
    return cat


# ===== generate_filename tests =============================================

class TestGenerateFilename:
    def test_hy(self):
        cat = _make_cat("hy", "{date}_HY.md", r"^\d{12}_HY\.md$")
        now = datetime(2026, 3, 12, 14, 30, 45)
        result = generate_filename(cat, now)
        assert result["filename"] == "202603121430_HY.md"
        assert result["file_date"] == datetime(2026, 3, 12, 14, 30)
        assert result["period"] is None

    def test_phb300_morning(self):
        cat = _make_cat("phb300", "{date}_list_{period}.md",
                        r"^\d{12}_list_(mor|aft)\.md$", has_period=True)
        now = datetime(2026, 3, 12, 9, 15)
        result = generate_filename(cat, now)
        assert result["filename"] == "202603120915_list_mor.md"
        assert result["period"] == "mor"

    def test_phb300_afternoon(self):
        cat = _make_cat("phb300", "{date}_list_{period}.md",
                        r"^\d{12}_list_(mor|aft)\.md$", has_period=True)
        now = datetime(2026, 3, 12, 14, 30)
        result = generate_filename(cat, now)
        assert result["filename"] == "202603121430_list_aft.md"
        assert result["period"] == "aft"

    def test_phb300_noon_boundary(self):
        """12:00 sharp should be classified as aft."""
        cat = _make_cat("phb300", "{date}_list_{period}.md",
                        r"^\d{12}_list_(mor|aft)\.md$", has_period=True)
        now = datetime(2026, 3, 12, 12, 0)
        result = generate_filename(cat, now)
        assert result["period"] == "aft"

    def test_kx(self):
        cat = _make_cat("kx", "{date}.md", r"^\d{12}\.md$")
        now = datetime(2026, 3, 12, 8, 5)
        result = generate_filename(cat, now)
        assert result["filename"] == "202603120805.md"
        assert result["period"] is None

    def test_custom_category(self):
        cat = _make_cat("report", "{date}_REPORT.md", r"^\d{12}_REPORT\.md$")
        now = datetime(2026, 6, 1, 16, 45)
        result = generate_filename(cat, now)
        assert result["filename"] == "202606011645_REPORT.md"

    def test_file_date_truncates_seconds(self):
        cat = _make_cat("kx", "{date}.md", r"^\d{12}\.md$")
        now = datetime(2026, 3, 12, 14, 30, 59, 999999)
        result = generate_filename(cat, now)
        assert result["file_date"].second == 0
        assert result["file_date"].microsecond == 0


# ===== validate_filename tests (legacy, kept for coverage) =================

class TestFilenameValidation:
    def test_hy_valid(self):
        cat = _make_cat("hy", "{date}_HY.md", r"^\d{12}_HY\.md$")
        result = validate_filename("202603121430_HY.md", cat)
        assert str(result["file_date"]) == "2026-03-12 14:30:00"
        assert result["period"] is None

    def test_hy_lowercase_rejected(self):
        cat = _make_cat("hy", "{date}_HY.md", r"^\d{12}_HY\.md$")
        with pytest.raises(FilenameValidationError):
            validate_filename("202603121430_hy.md", cat)

    def test_invalid_date_rejected(self):
        cat = _make_cat("kx", "{date}.md", r"^\d{12}\.md$")
        with pytest.raises(FilenameValidationError):
            validate_filename("999913992599.md", cat)


# ===== process_upload integration tests ====================================

class TestProcessUpload:
    def _seed_category(self, db, identifier, template, regex, has_period=False):
        existing = db.query(Category).filter(Category.identifier == identifier).first()
        if existing:
            return existing
        cat = Category(
            name=f"Test {identifier}",
            identifier=identifier,
            naming_template=template,
            filename_regex=regex,
            is_preset=True,
            is_enabled=True,
            has_period=has_period,
        )
        db.add(cat)
        db.commit()
        db.refresh(cat)
        return cat

    def test_upload_hy_success(self, db_session, upload_dir):
        self._seed_category(db_session, "hy", "{date}_HY.md", r"^\d{12}_HY\.md$")
        content = b"# Test HY data"
        fake_now = datetime(2026, 3, 12, 14, 30)

        with patch("app.services.file_service.settings") as mock_settings, \
             patch("app.services.file_service.datetime") as mock_dt:
            mock_settings.UPLOAD_DIR = upload_dir
            mock_dt.now.return_value = fake_now
            mock_dt.strptime = datetime.strptime
            record, replaced = process_upload(
                db_session, content, "hy", key_id=None
            )

        assert record.filename == "202603121430_HY.md"
        assert record.period is None
        assert record.file_size == len(content)
        assert not replaced
        assert os.path.isfile(os.path.join(upload_dir, "202603121430_HY.md"))

    def test_upload_phb300_morning(self, db_session, upload_dir):
        self._seed_category(
            db_session, "phb300", "{date}_list_{period}.md",
            r"^\d{12}_list_(mor|aft)\.md$", has_period=True
        )
        content = b"# Morning data"
        fake_now = datetime(2026, 3, 12, 9, 0)

        with patch("app.services.file_service.settings") as mock_settings, \
             patch("app.services.file_service.datetime") as mock_dt:
            mock_settings.UPLOAD_DIR = upload_dir
            mock_dt.now.return_value = fake_now
            mock_dt.strptime = datetime.strptime
            record, replaced = process_upload(
                db_session, content, "phb300", key_id=None
            )

        assert record.period == "mor"
        assert record.filename == "202603120900_list_mor.md"

    def test_upload_phb300_afternoon(self, db_session, upload_dir):
        self._seed_category(
            db_session, "phb300", "{date}_list_{period}.md",
            r"^\d{12}_list_(mor|aft)\.md$", has_period=True
        )
        content = b"# Afternoon data"
        fake_now = datetime(2026, 3, 12, 15, 30)

        with patch("app.services.file_service.settings") as mock_settings, \
             patch("app.services.file_service.datetime") as mock_dt:
            mock_settings.UPLOAD_DIR = upload_dir
            mock_dt.now.return_value = fake_now
            mock_dt.strptime = datetime.strptime
            record, replaced = process_upload(
                db_session, content, "phb300", key_id=None
            )

        assert record.period == "aft"

    def test_upload_invalid_category_rejected(self, db_session, upload_dir):
        with patch("app.services.file_service.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = upload_dir
            with pytest.raises(CategoryNotFoundError):
                process_upload(
                    db_session, b"data", "nonexistent", key_id=None
                )

    def test_upload_same_minute_overwrites(self, db_session, upload_dir):
        self._seed_category(db_session, "kx", "{date}.md", r"^\d{12}\.md$")
        fake_now = datetime(2026, 3, 1, 14, 30)

        with patch("app.services.file_service.settings") as mock_settings, \
             patch("app.services.file_service.datetime") as mock_dt:
            mock_settings.UPLOAD_DIR = upload_dir
            mock_dt.now.return_value = fake_now
            mock_dt.strptime = datetime.strptime

            record1, replaced1 = process_upload(
                db_session, b"# Version 1", "kx", key_id=None
            )
            assert not replaced1

            record2, replaced2 = process_upload(
                db_session, b"# Version 2", "kx", key_id=None
            )
            assert replaced2
            assert record2.id == record1.id  # same record updated

        # Disk file has the new content
        with open(os.path.join(upload_dir, "202603011430.md"), "rb") as f:
            assert f.read() == b"# Version 2"
