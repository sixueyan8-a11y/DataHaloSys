from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.dependencies import get_db_session, verify_download_key
from app.services import file_service

router = APIRouter(prefix="/api/v1", tags=["files"])


@router.get("/files")
def list_files(
    category: Optional[str] = Query(None),
    period: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    key_id: int = Depends(verify_download_key),
    db: Session = Depends(get_db_session),
):
    """List files with optional filtering and pagination."""
    files, total = file_service.get_files(
        db=db,
        category_identifier=category,
        period=period,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return {
        "status": "success",
        "data": {
            "files": files,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
            },
        },
    }


@router.get("/files/{file_id}/download")
def download_file(
    file_id: int,
    key_id: int = Depends(verify_download_key),
    db: Session = Depends(get_db_session),
):
    """Download a single file by ID."""
    result = file_service.get_file_for_download(db, file_id)
    if not result:
        return {"status": "error", "message": "File not found"}
    abs_path, filename = result
    return FileResponse(
        path=abs_path,
        filename=filename,
        media_type="text/markdown",
    )
