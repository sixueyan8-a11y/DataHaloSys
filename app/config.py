import os
import secrets
from pathlib import Path

from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'data' / 'datahalo.db'}"
    UPLOAD_DIR: str = str(BASE_DIR / "data" / "uploads")
    TEMP_DIR: str = str(BASE_DIR / "data" / "temp")
    SECRET_KEY: str = secrets.token_urlsafe(48)
    BCRYPT_COST: int = 12
    ADMIN_SESSION_TTL: int = 86400
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
