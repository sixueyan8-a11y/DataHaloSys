from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import get_db_session, verify_upload_key
from app.services import file_service

router = APIRouter(prefix="/api/v1", tags=["upload"])


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    category: str = Form(...),
    key_id: int = Depends(verify_upload_key),
    db: Session = Depends(get_db_session),
):
    """Upload a Markdown file with category-based filename validation."""
    # Read file content (with size limit check)
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        return {"status": "error", "message": f"File too large (max {settings.MAX_UPLOAD_SIZE} bytes)"}

    filename = file.filename or ""

    record, replaced = file_service.process_upload(
        db=db,
        file_content=content,
        category_identifier=category,
        key_id=key_id,
    )

    return {
        "status": "success",
        "data": {
            "file_id": record.id,
            "filename": record.filename,
            "category": category,
            "file_date": record.file_date.isoformat(),
            "period": record.period,
            "replaced": replaced,
            "uploaded_at": record.uploaded_at.isoformat() if record.uploaded_at else None,
        },
    }
