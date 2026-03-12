"""Initialize database and insert preset categories."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, engine, SessionLocal
from app.models import Category  # noqa: F401 — registers table
from app.models import ApiKey, FileRecord, AdminUser, AdminSession  # noqa: F401

PRESET_CATEGORIES = [
    {
        "name": "行业资金流",
        "identifier": "hy",
        "naming_template": "{date}_HY.md",
        "filename_regex": r"^\d{12}_HY\.md$",
        "description": "日期 + _HY.md 格式的行业资金流数据",
        "is_preset": True,
        "is_enabled": True,
        "has_period": False,
        "period_values": None,
    },
    {
        "name": "排行榜前300",
        "identifier": "phb300",
        "naming_template": "{date}_list_{period}.md",
        "filename_regex": r"^\d{12}_list_(mor|aft)\.md$",
        "description": "双时段排行榜：上午榜(_list_mor.md) / 下午榜(_list_aft.md)",
        "is_preset": True,
        "is_enabled": True,
        "has_period": True,
        "period_values": '["mor","aft"]',
    },
    {
        "name": "24小时快讯",
        "identifier": "kx",
        "naming_template": "{date}.md",
        "filename_regex": r"^\d{12}\.md$",
        "description": "仅日期命名的快讯数据",
        "is_preset": True,
        "is_enabled": True,
        "has_period": False,
        "period_values": None,
    },
]


def init_database():
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("Tables created successfully.")

    db = SessionLocal()
    try:
        for cat_data in PRESET_CATEGORIES:
            existing = (
                db.query(Category)
                .filter(Category.identifier == cat_data["identifier"])
                .first()
            )
            if existing:
                print(f"  Preset category '{cat_data['identifier']}' already exists, skipping.")
                continue
            category = Category(**cat_data)
            db.add(category)
            print(f"  Inserted preset category: {cat_data['name']} ({cat_data['identifier']})")
        db.commit()
        print("Preset categories initialized.")
    finally:
        db.close()


if __name__ == "__main__":
    init_database()
