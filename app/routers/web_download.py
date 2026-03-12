import math
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.dependencies import get_db_session
from app.models.api_key import ApiKey
from app.services import api_key_service, category_service, file_service

router = APIRouter(prefix="/web", tags=["web-download"])
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


def _get_download_key_id(request: Request, db: Session) -> Optional[int]:
    """Check download session; return key_id if authenticated and key still active."""
    key_id = request.session.get("download_key_id")
    if not key_id:
        return None
    key = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.is_active.is_(True)).first()
    if not key:
        request.session.pop("download_key_id", None)
        return None
    return key_id


# --- Auth endpoints (must be defined before {file_id} route) ---


@router.post("/download/verify-key", response_class=HTMLResponse)
def verify_download_key(
    request: Request,
    api_key: str = Form(...),
    db: Session = Depends(get_db_session),
):
    try:
        key_id = api_key_service.verify_download_key(db, api_key)
    except Exception:
        return templates.TemplateResponse(
            "download.html",
            {"request": request, "authenticated": False, "error": "无效或已禁用的 API Key"},
        )
    request.session["download_key_id"] = key_id
    return RedirectResponse(url="/web/download", status_code=302)


@router.post("/download/logout")
def download_logout(request: Request):
    request.session.pop("download_key_id", None)
    return RedirectResponse(url="/web/download", status_code=302)


# --- Main download pages ---


@router.get("/download", response_class=HTMLResponse)
def download_page(
    request: Request,
    category: Optional[str] = Query(None),
    period: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db_session),
):
    key_id = _get_download_key_id(request, db)
    if not key_id:
        return templates.TemplateResponse(
            "download.html",
            {"request": request, "authenticated": False, "error": None},
        )

    categories = category_service.get_all_categories(db, include_disabled=False)
    page_size = 50

    files, total = file_service.get_files(
        db=db,
        category_identifier=category,
        period=period,
        page=page,
        page_size=page_size,
    )

    total_pages = max(1, math.ceil(total / page_size))

    # Check if selected category has period support
    selected_cat = None
    if category:
        selected_cat = category_service.get_category_by_identifier(db, category)

    return templates.TemplateResponse(
        "download.html",
        {
            "request": request,
            "authenticated": True,
            "categories": categories,
            "files": files,
            "selected_category": category,
            "selected_period": period,
            "selected_cat_obj": selected_cat,
            "page": page,
            "total_pages": total_pages,
            "total": total,
            "error": None,
        },
    )


@router.get("/download/{file_id}")
def download_single_file(
    file_id: int,
    request: Request,
    db: Session = Depends(get_db_session),
):
    key_id = _get_download_key_id(request, db)
    if not key_id:
        return RedirectResponse(url="/web/download", status_code=302)

    result = file_service.get_file_for_download(db, file_id)
    if not result:
        return Response(content="文件未找到", status_code=404)
    abs_path, filename = result
    return FileResponse(path=abs_path, filename=filename, media_type="text/markdown")


@router.post("/download/batch")
def download_batch(
    request: Request,
    file_ids: str = Form(default=""),
    category: str = Form(default=""),
    period: str = Form(default=""),
    mode: str = Form(default="selected"),
    db: Session = Depends(get_db_session),
):
    """Batch download files as ZIP.

    mode: "selected" (use file_ids), "all" (use category+period), "latest" (latest in category)
    """
    key_id = _get_download_key_id(request, db)
    if not key_id:
        return RedirectResponse(url="/web/download", status_code=302)

    if mode == "selected" and file_ids:
        ids = [int(x) for x in file_ids.split(",") if x.strip().isdigit()]
        result = file_service.create_batch_zip(db, file_ids=ids)
    elif mode == "all" and category:
        result = file_service.create_batch_zip(
            db,
            category_identifier=category,
            period=period or None,
        )
    elif mode == "latest" and category:
        result = file_service.create_batch_zip(
            db,
            category_identifier=category,
            period=period or None,
            latest_only=True,
        )
    else:
        return Response(content="无效的下载请求", status_code=400)

    if not result:
        return Response(content="没有可下载的文件", status_code=404)

    zip_bytes, zip_filename = result
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )
