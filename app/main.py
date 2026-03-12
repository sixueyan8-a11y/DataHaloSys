import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import inspect, text

from app.config import settings
from app.database import Base, engine, SessionLocal
from app.models import Category  # noqa: F401
from app.models import ApiKey, FileRecord, AdminUser, AdminSession  # noqa: F401
from app.security import hash_password

PRESET_CATEGORIES = [
    {
        "name": "行业资金流",
        "identifier": "hy",
        "naming_template": "{date}_HY.md",
        "filename_regex": r"^\d{12}_HY\.md$",
        "is_preset": True,
        "is_enabled": True,
        "has_period": False,
    },
    {
        "name": "排行榜前300",
        "identifier": "phb300",
        "naming_template": "{date}_list_{period}.md",
        "filename_regex": r"^\d{12}_list_(mor|aft)\.md$",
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
        "is_preset": True,
        "is_enabled": True,
        "has_period": False,
    },
]


def _run_migrations(conn):
    """Run SQLite-compatible column migrations for schema changes."""
    inspector = inspect(conn)

    # Migration: api_keys.key_type column
    if "api_keys" in inspector.get_table_names():
        columns = {c["name"] for c in inspector.get_columns("api_keys")}
        if "key_type" not in columns:
            conn.execute(
                text("ALTER TABLE api_keys ADD COLUMN key_type VARCHAR(16) NOT NULL DEFAULT 'upload'")
            )
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_api_keys_key_type ON api_keys(key_type)"))

    # Migration: admin_users columns
    if "admin_users" in inspector.get_table_names():
        columns = {c["name"] for c in inspector.get_columns("admin_users")}
        if "admin_key_hash" not in columns:
            conn.execute(
                text("ALTER TABLE admin_users ADD COLUMN admin_key_hash VARCHAR(128)")
            )
        if "admin_key_prefix" not in columns:
            conn.execute(
                text("ALTER TABLE admin_users ADD COLUMN admin_key_prefix VARCHAR(20)")
            )

    conn.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    Base.metadata.create_all(bind=engine)

    # Run migrations for existing databases
    with engine.connect() as conn:
        _run_migrations(conn)

    # Ensure upload directories exist
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.TEMP_DIR, exist_ok=True)

    # Insert preset categories if missing
    db = SessionLocal()
    try:
        for cat_data in PRESET_CATEGORIES:
            existing = (
                db.query(Category)
                .filter(Category.identifier == cat_data["identifier"])
                .first()
            )
            if not existing:
                db.add(Category(**cat_data))
        db.commit()

        # Auto-create default admin if none exists
        existing_admin = db.query(AdminUser).first()
        if not existing_admin:
            admin = AdminUser(
                username="HaloMan",
                password_hash=hash_password("88888888"),
            )
            db.add(admin)
            db.commit()

    finally:
        db.close()

    yield
    # Shutdown — nothing to clean up


app = FastAPI(
    title="DataHalo",
    description="金融数据 Markdown 文件智能管理平台",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY)

# Mount static files
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Import and include routers
from app.routers import api_upload, api_files, web_upload, web_download, web_admin  # noqa: E402

app.include_router(api_upload.router)
app.include_router(api_files.router)
app.include_router(web_upload.router)
app.include_router(web_download.router)
app.include_router(web_admin.router)
app.include_router(web_admin.router_root)

# Register exception handlers
from app.exceptions import register_exception_handlers  # noqa: E402

register_exception_handlers(app)
