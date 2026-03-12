import hashlib
import io
import os
import re
import zipfile
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import (
    CategoryNotFoundError,
    FilenameValidationError,
)
from app.models.category import Category
from app.models.file_record import FileRecord


def generate_filename(category: Category, now: datetime) -> dict:
    """Auto-generate a standardised filename from category template and current time.

    Returns dict with keys: filename (str), file_date (datetime), period (str or None).
    """
    date_str = now.strftime("%Y%m%d%H%M")

    period = None
    if category.has_period:
        period = "mor" if now.hour < 12 else "aft"

    filename = category.naming_template.replace("{date}", date_str)
    if period is not None:
        filename = filename.replace("{period}", period)

    file_date = now.replace(second=0, microsecond=0)
    return {"filename": filename, "file_date": file_date, "period": period}


def validate_filename(filename: str, category: Category) -> dict:
    """Validate filename against category regex. Returns extracted metadata.

    Returns dict with keys: file_date (date obj), period (str or None).
    Raises FilenameValidationError on mismatch.
    """
    pattern = category.filename_regex
    match = re.fullmatch(pattern, filename)
    if not match:
        hint = _get_naming_hint(category)
        raise FilenameValidationError(filename, category.identifier, hint)

    # Extract datetime from first 12 digits of filename (YYYYMMDDHHmm)
    date_str = filename[:12]
    try:
        file_date = datetime.strptime(date_str, "%Y%m%d%H%M")
    except ValueError:
        raise FilenameValidationError(
            filename, category.identifier, "日期时间部分无效 (YYYYMMDDHHmm)"
        )

    # Extract period for phb300
    period = None
    if category.has_period and match.lastindex and match.lastindex >= 1:
        period = match.group(1)

    return {"file_date": file_date, "period": period}


def _get_naming_hint(category: Category) -> str:
    """Generate a human-readable hint for the expected filename format."""
    if category.identifier == "phb300":
        return "YYYYMMDDHHmm_list_mor.md or YYYYMMDDHHmm_list_aft.md"
    elif category.identifier == "hy":
        return "YYYYMMDDHHmm_HY.md"
    elif category.identifier == "kx":
        return "YYYYMMDDHHmm.md"
    else:
        return category.naming_template.replace("{date}", "YYYYMMDDHHmm")


def process_upload(
    db: Session,
    file_content: bytes,
    category_identifier: str,
    key_id: Optional[int] = None,
) -> Tuple[FileRecord, bool]:
    """Process a file upload: auto-name, store, and record.

    Returns (FileRecord, is_replaced) where is_replaced indicates an overwrite.
    """
    # 1. Get category
    category = (
        db.query(Category)
        .filter(
            Category.identifier == category_identifier,
            Category.is_enabled.is_(True),
        )
        .first()
    )
    if not category:
        raise CategoryNotFoundError(category_identifier)

    # 2. Auto-generate filename from category template + current time
    now = datetime.now()
    metadata = generate_filename(category, now)
    filename = metadata["filename"]

    # 3. Compute MD5
    md5_hash = hashlib.md5(file_content).hexdigest()

    # 4. Build storage path and verify safety
    absolute_path = os.path.join(settings.UPLOAD_DIR, filename)
    real_path = os.path.realpath(absolute_path)
    real_upload_dir = os.path.realpath(settings.UPLOAD_DIR)
    if not real_path.startswith(real_upload_dir + os.sep):
        raise FilenameValidationError(
            filename, category_identifier, "路径安全校验失败"
        )

    # 5. Write file to disk
    with open(absolute_path, "wb") as f:
        f.write(file_content)

    # 6. Check for existing record (same category + filename) → overwrite
    existing = (
        db.query(FileRecord)
        .filter(
            FileRecord.category_id == category.id,
            FileRecord.filename == filename,
        )
        .first()
    )

    if existing:
        existing.file_size = len(file_content)
        existing.md5_hash = md5_hash
        existing.uploaded_by_key_id = key_id
        existing.uploaded_at = now
        db.commit()
        db.refresh(existing)
        return existing, True

    # 7. Create new database record
    record = FileRecord(
        filename=filename,
        category_id=category.id,
        file_date=metadata["file_date"],
        period=metadata["period"],
        file_size=len(file_content),
        storage_path=filename,
        md5_hash=md5_hash,
        uploaded_by_key_id=key_id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record, False


def get_files(
    db: Session,
    category_identifier: Optional[str] = None,
    period: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
) -> Tuple[List[Dict], int]:
    """Get files with filtering and pagination. Returns (files_list, total_count)."""
    query = db.query(FileRecord, Category).join(
        Category, FileRecord.category_id == Category.id
    )

    if category_identifier:
        query = query.filter(Category.identifier == category_identifier)
    if period:
        query = query.filter(FileRecord.period == period)
    if date_from:
        try:
            df = datetime.strptime(date_from, "%Y-%m-%d").date()
            query = query.filter(FileRecord.file_date >= df)
        except ValueError:
            pass
    if date_to:
        try:
            dt = datetime.strptime(date_to, "%Y-%m-%d").date()
            query = query.filter(FileRecord.file_date <= dt)
        except ValueError:
            pass

    total = query.count()
    offset = (page - 1) * page_size
    rows = (
        query.order_by(FileRecord.file_date.desc(), FileRecord.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )

    files = []
    for record, cat in rows:
        files.append(
            {
                "id": record.id,
                "filename": record.filename,
                "category": cat.identifier,
                "category_name": cat.name,
                "file_date": record.file_date.isoformat(),
                "period": record.period,
                "file_size": record.file_size,
                "uploaded_at": record.uploaded_at.isoformat() if record.uploaded_at else None,
            }
        )

    return files, total


def get_file_for_download(db: Session, file_id: int) -> Optional[Tuple[str, str]]:
    """Get file path and filename for download. Returns (absolute_path, filename) or None."""
    record = db.query(FileRecord).filter(FileRecord.id == file_id).first()
    if not record:
        return None
    absolute_path = os.path.join(settings.UPLOAD_DIR, record.storage_path)
    if not os.path.isfile(absolute_path):
        return None
    return absolute_path, record.filename


def create_batch_zip(
    db: Session,
    file_ids: Optional[List[int]] = None,
    category_identifier: Optional[str] = None,
    period: Optional[str] = None,
    latest_only: bool = False,
) -> Optional[Tuple[bytes, str]]:
    """Create a ZIP archive of selected files. Returns (zip_bytes, zip_filename) or None."""
    query = db.query(FileRecord, Category).join(
        Category, FileRecord.category_id == Category.id
    )

    if file_ids:
        query = query.filter(FileRecord.id.in_(file_ids))
    elif category_identifier:
        query = query.filter(Category.identifier == category_identifier)
        if period:
            query = query.filter(FileRecord.period == period)
        if latest_only:
            # Get the latest date for this category
            subq = (
                db.query(func.max(FileRecord.file_date))
                .join(Category, FileRecord.category_id == Category.id)
                .filter(Category.identifier == category_identifier)
            )
            if period:
                subq = subq.filter(FileRecord.period == period)
            latest_date = subq.scalar()
            if latest_date:
                query = query.filter(FileRecord.file_date == latest_date)

    rows = query.order_by(FileRecord.file_date.desc()).all()
    if not rows:
        return None

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for record, cat in rows:
            abs_path = os.path.join(settings.UPLOAD_DIR, record.storage_path)
            if os.path.isfile(abs_path):
                zf.write(abs_path, record.filename)

    zip_bytes = buf.getvalue()
    label = category_identifier or "selected"
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    zip_filename = f"{label}_{timestamp}.zip"
    return zip_bytes, zip_filename


def get_category_stats(db: Session) -> List[Dict]:
    """Get statistics for all categories."""
    categories = (
        db.query(Category).order_by(Category.is_preset.desc(), Category.id).all()
    )
    stats = []
    for cat in categories:
        file_count = (
            db.query(func.count(FileRecord.id))
            .filter(FileRecord.category_id == cat.id)
            .scalar()
        )
        last_upload = (
            db.query(func.max(FileRecord.uploaded_at))
            .filter(FileRecord.category_id == cat.id)
            .scalar()
        )

        stat = {
            "id": cat.id,
            "name": cat.name,
            "identifier": cat.identifier,
            "is_preset": cat.is_preset,
            "is_enabled": cat.is_enabled,
            "file_count": file_count or 0,
            "last_upload": last_upload,
        }

        # Period distribution for phb300
        if cat.has_period:
            mor_count = (
                db.query(func.count(FileRecord.id))
                .filter(FileRecord.category_id == cat.id, FileRecord.period == "mor")
                .scalar()
            ) or 0
            aft_count = (
                db.query(func.count(FileRecord.id))
                .filter(FileRecord.category_id == cat.id, FileRecord.period == "aft")
                .scalar()
            ) or 0
            stat["period_distribution"] = {"mor": mor_count, "aft": aft_count}

        stats.append(stat)

    return stats
