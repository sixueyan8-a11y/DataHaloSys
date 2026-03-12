from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import get_db_session
from app.services import api_key_service, category_service, file_service

router = APIRouter(prefix="/web", tags=["web-upload"])
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request, db: Session = Depends(get_db_session)):
    categories = category_service.get_all_categories(db, include_disabled=False)
    return templates.TemplateResponse(
        "upload.html",
        {
            "request": request,
            "categories": categories,
            "message": None,
            "error": None,
        },
    )


@router.post("/upload", response_class=HTMLResponse)
async def handle_upload(
    request: Request,
    file: UploadFile = File(...),
    category: str = Form(...),
    api_key: str = Form(...),
    db: Session = Depends(get_db_session),
):
    categories = category_service.get_all_categories(db, include_disabled=False)
    ctx = {"request": request, "categories": categories, "message": None, "error": None}

    # Verify API key
    try:
        key_id = api_key_service.verify_upload_key(db, api_key)
    except Exception:
        ctx["error"] = "无效或已禁用的 API Key"
        return templates.TemplateResponse("upload.html", ctx)

    # Read file
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        ctx["error"] = f"文件过大（最大 {settings.MAX_UPLOAD_SIZE // 1024 // 1024}MB）"
        return templates.TemplateResponse("upload.html", ctx)

    filename = file.filename or ""

    try:
        record, replaced = file_service.process_upload(
            db=db,
            file_content=content,
            category_identifier=category,
            key_id=key_id,
        )
        if replaced:
            ctx["message"] = f"文件 '{record.filename}' 已更新（覆盖同名文件）！"
        else:
            ctx["message"] = f"文件 '{record.filename}' 上传成功！"
    except Exception as e:
        ctx["error"] = str(e)

    return templates.TemplateResponse("upload.html", ctx)
