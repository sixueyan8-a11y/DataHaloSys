from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class FileRecord(Base):
    __tablename__ = "file_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(128), nullable=False)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id"), nullable=False, index=True
    )
    file_date: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    period: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True, index=True
    )
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    md5_hash: Mapped[str] = mapped_column(String(32), nullable=False)
    uploaded_by_key_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("api_keys.id"), nullable=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("category_id", "filename", name="uq_category_filename"),
    )
