import re
from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from app.exceptions import (
    CategoryNotFoundError,
    PresetCategoryError,
    TemplateValidationError,
)
from app.models.category import Category

# Characters forbidden in naming templates
_FORBIDDEN_CHARS = set('/\\:*?"<>|')
_WILDCARD_CHARS = {"*", "?"}


def validate_template(template: str) -> None:
    """Validate a naming template before creating a custom category."""
    if not template:
        raise TemplateValidationError("命名模板不能为空")

    if not template.endswith(".md"):
        raise TemplateValidationError("命名模板必须以 .md 结尾")

    count = template.count("{date}")
    if count == 0:
        raise TemplateValidationError("命名模板必须包含 {date} 占位符")
    if count > 1:
        raise TemplateValidationError("命名模板中 {date} 只能出现一次")

    for ch in _WILDCARD_CHARS:
        if ch in template.replace("{date}", ""):
            raise TemplateValidationError(f"禁止通配符 {ch}")

    for ch in _FORBIDDEN_CHARS:
        if ch in template.replace("{date}", ""):
            raise TemplateValidationError(f"命名模板不允许包含字符: {ch}")

    # Check no other {xxx} placeholders
    remaining = template.replace("{date}", "")
    if re.search(r"\{[^}]*\}", remaining):
        raise TemplateValidationError(
            "当前仅支持 {date} 占位符，不允许其他花括号占位符"
        )


def template_to_regex(template: str) -> str:
    """Convert a naming template to a strict regex pattern.

    Example: "{date}_HY.md" → r"^\\d{12}_HY\\.md$"
    """
    # Split on {date}
    parts = template.split("{date}")
    # parts[0] = prefix, parts[1] = suffix
    escaped_prefix = re.escape(parts[0])
    escaped_suffix = re.escape(parts[1])
    return f"^{escaped_prefix}\\d{{12}}{escaped_suffix}$"


def get_all_categories(db: Session, include_disabled: bool = False) -> List[Category]:
    query = db.query(Category)
    if not include_disabled:
        query = query.filter(Category.is_enabled.is_(True))
    return query.order_by(Category.is_preset.desc(), Category.id).all()


def get_category_by_identifier(db: Session, identifier: str) -> Optional[Category]:
    return db.query(Category).filter(Category.identifier == identifier).first()


def get_category_by_id(db: Session, category_id: int) -> Optional[Category]:
    return db.query(Category).filter(Category.id == category_id).first()


def create_category(
    db: Session,
    name: str,
    identifier: str,
    naming_template: str,
    description: Optional[str] = None,
) -> Category:
    """Create a new custom category."""
    # Validate identifier format
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9_]{2,19}$", identifier):
        raise TemplateValidationError(
            "分类标识必须以字母开头，只含字母/数字/下划线，3-20字符"
        )

    # Check uniqueness
    existing = get_category_by_identifier(db, identifier)
    if existing:
        raise TemplateValidationError(f"分类标识 '{identifier}' 已存在")

    # Validate and convert template
    validate_template(naming_template)
    regex = template_to_regex(naming_template)

    # Validate the generated regex is safe (no catastrophic backtracking)
    try:
        re.compile(regex)
    except re.error as e:
        raise TemplateValidationError(f"生成的正则表达式无效: {e}")

    category = Category(
        name=name,
        identifier=identifier,
        naming_template=naming_template,
        filename_regex=regex,
        description=description,
        is_preset=False,
        is_enabled=True,
        has_period=False,
        period_values=None,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def update_category(
    db: Session,
    category_id: int,
    name: Optional[str] = None,
    description: Optional[str] = None,
) -> Category:
    """Update a category (only name and description can be changed for enabled categories)."""
    cat = get_category_by_id(db, category_id)
    if not cat:
        raise CategoryNotFoundError(str(category_id))

    if name is not None:
        cat.name = name
    if description is not None:
        cat.description = description
    cat.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(cat)
    return cat


def toggle_category(db: Session, category_id: int, enabled: bool) -> Category:
    """Enable or disable a category."""
    cat = get_category_by_id(db, category_id)
    if not cat:
        raise CategoryNotFoundError(str(category_id))
    cat.is_enabled = enabled
    cat.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(cat)
    return cat


def delete_category(db: Session, category_id: int) -> None:
    """Delete a custom category (preset categories cannot be deleted)."""
    cat = get_category_by_id(db, category_id)
    if not cat:
        raise CategoryNotFoundError(str(category_id))
    if cat.is_preset:
        raise PresetCategoryError("delete")
    db.delete(cat)
    db.commit()
