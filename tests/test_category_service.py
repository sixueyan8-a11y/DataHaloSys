"""Tests for category service: template validation, regex generation, CRUD."""
import re

import pytest

from app.exceptions import TemplateValidationError
from app.models.category import Category
from app.services.category_service import (
    create_category,
    delete_category,
    get_all_categories,
    get_category_by_identifier,
    template_to_regex,
    toggle_category,
    validate_template,
)


# --- Template validation ---


class TestValidateTemplate:
    def test_valid_simple(self):
        validate_template("{date}_HY.md")

    def test_valid_date_only(self):
        validate_template("{date}.md")

    def test_valid_with_suffix(self):
        validate_template("{date}_REPORT.md")

    def test_reject_empty(self):
        with pytest.raises(TemplateValidationError, match="不能为空"):
            validate_template("")

    def test_reject_no_md(self):
        with pytest.raises(TemplateValidationError, match=".md"):
            validate_template("{date}_HY.txt")

    def test_reject_no_date(self):
        with pytest.raises(TemplateValidationError, match="{date}"):
            validate_template("report.md")

    def test_reject_multiple_date(self):
        with pytest.raises(TemplateValidationError, match="只能出现一次"):
            validate_template("{date}_{date}.md")

    def test_reject_wildcard_star(self):
        with pytest.raises(TemplateValidationError, match="通配符"):
            validate_template("{date}_*.md")

    def test_reject_wildcard_question(self):
        with pytest.raises(TemplateValidationError, match="通配符"):
            validate_template("{date}_?.md")

    def test_reject_path_chars(self):
        with pytest.raises(TemplateValidationError):
            validate_template("{date}/report.md")

    def test_reject_other_placeholder(self):
        with pytest.raises(TemplateValidationError, match="花括号"):
            validate_template("{date}_{type}.md")


# --- Template to regex conversion ---


class TestTemplateToRegex:
    def test_hy_pattern(self):
        regex = template_to_regex("{date}_HY.md")
        assert regex == r"^\d{12}_HY\.md$"
        assert re.fullmatch(regex, "202603121430_HY.md")
        assert not re.fullmatch(regex, "202603121430_hy.md")
        assert not re.fullmatch(regex, "202603121430_HYxmd")  # . not escaped
        assert not re.fullmatch(regex, "20260312_HY.md")  # old 8-digit rejected

    def test_kx_pattern(self):
        regex = template_to_regex("{date}.md")
        assert regex == r"^\d{12}\.md$"
        assert re.fullmatch(regex, "202603121430.md")
        assert not re.fullmatch(regex, "202603121430_kx.md")

    def test_custom_report(self):
        regex = template_to_regex("{date}_REPORT.md")
        assert regex == r"^\d{12}_REPORT\.md$"
        assert re.fullmatch(regex, "202603121430_REPORT.md")
        assert not re.fullmatch(regex, "202603121430_report.md")

    def test_special_chars_escaped(self):
        regex = template_to_regex("{date}_TEST(v1).md")
        assert r"\(v1\)" in regex
        assert re.fullmatch(regex, "202603121430_TEST(v1).md")
        assert not re.fullmatch(regex, "202603121430_TESTxv1y.md")


# --- Preset regex patterns ---


class TestPresetPatterns:
    def test_phb300_regex(self):
        """Test the preset phb300 dual-period regex."""
        regex = r"^\d{12}_list_(mor|aft)\.md$"
        # Valid
        assert re.fullmatch(regex, "202603121430_list_mor.md")
        assert re.fullmatch(regex, "202603121430_list_aft.md")
        # Invalid
        assert not re.fullmatch(regex, "202603121430_list_noon.md")
        assert not re.fullmatch(regex, "202603121430_list_mor_v2.md")
        assert not re.fullmatch(regex, "202603121430_list_.md")

    def test_hy_regex_case_sensitive(self):
        """HY must be uppercase."""
        regex = r"^\d{12}_HY\.md$"
        assert re.fullmatch(regex, "202603121430_HY.md")
        assert not re.fullmatch(regex, "202603121430_hy.md")
        assert not re.fullmatch(regex, "202603121430_Hy.md")

    def test_kx_regex(self):
        regex = r"^\d{12}\.md$"
        assert re.fullmatch(regex, "202603121430.md")
        assert not re.fullmatch(regex, "202603121430_kx.md")
        assert not re.fullmatch(regex, "2026031214.md")  # only 10 digits


# --- Category CRUD (requires DB session) ---


class TestCategoryCRUD:
    def _seed_presets(self, db):
        """Insert preset categories for testing."""
        presets = [
            Category(
                name="行业资金流",
                identifier="hy",
                naming_template="{date}_HY.md",
                filename_regex=r"^\d{12}_HY\.md$",
                is_preset=True,
                is_enabled=True,
                has_period=False,
            ),
            Category(
                name="排行榜前300",
                identifier="phb300",
                naming_template="{date}_list_{period}.md",
                filename_regex=r"^\d{12}_list_(mor|aft)\.md$",
                is_preset=True,
                is_enabled=True,
                has_period=True,
                period_values='["mor","aft"]',
            ),
            Category(
                name="24小时快讯",
                identifier="kx",
                naming_template="{date}.md",
                filename_regex=r"^\d{12}\.md$",
                is_preset=True,
                is_enabled=True,
                has_period=False,
            ),
        ]
        for p in presets:
            existing = db.query(Category).filter(Category.identifier == p.identifier).first()
            if not existing:
                db.add(p)
        db.commit()

    def test_create_custom_category(self, db_session):
        self._seed_presets(db_session)
        cat = create_category(
            db_session,
            name="内部研报",
            identifier="research",
            naming_template="{date}_REPORT.md",
            description="每日内部研究报告",
        )
        assert cat.identifier == "research"
        assert cat.is_preset is False
        assert cat.filename_regex == r"^\d{12}_REPORT\.md$"

    def test_get_category_by_identifier(self, db_session):
        self._seed_presets(db_session)
        cat = get_category_by_identifier(db_session, "hy")
        assert cat is not None
        assert cat.name == "行业资金流"

    def test_toggle_category(self, db_session):
        self._seed_presets(db_session)
        cat = get_category_by_identifier(db_session, "hy")
        toggled = toggle_category(db_session, cat.id, False)
        assert toggled.is_enabled is False
        # Re-enable
        toggle_category(db_session, cat.id, True)

    def test_cannot_delete_preset(self, db_session):
        self._seed_presets(db_session)
        cat = get_category_by_identifier(db_session, "hy")
        with pytest.raises(Exception, match="preset"):
            delete_category(db_session, cat.id)

    def test_duplicate_identifier_rejected(self, db_session):
        self._seed_presets(db_session)
        with pytest.raises(TemplateValidationError, match="已存在"):
            create_category(
                db_session,
                name="重复",
                identifier="phb300",
                naming_template="{date}_DUP.md",
            )

    def test_get_all_categories_filters_disabled(self, db_session):
        self._seed_presets(db_session)
        cat = get_category_by_identifier(db_session, "kx")
        toggle_category(db_session, cat.id, False)

        enabled = get_all_categories(db_session, include_disabled=False)
        ids = [c.identifier for c in enabled]
        assert "kx" not in ids

        all_cats = get_all_categories(db_session, include_disabled=True)
        ids_all = [c.identifier for c in all_cats]
        assert "kx" in ids_all

        # Re-enable
        toggle_category(db_session, cat.id, True)
