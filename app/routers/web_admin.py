import json
from pathlib import Path

from typing import Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.dependencies import get_db_session
from app.models.admin import AdminUser
from app.services import admin_service, api_key_service, category_service, file_service

router = APIRouter(prefix="/admin", tags=["admin"])
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


def _get_admin_or_redirect(request: Request, db: Session) -> Optional[AdminUser]:
    """Check admin session; return AdminUser or None if not authenticated."""
    token = request.session.get("admin_token")
    if not token:
        return None
    return admin_service.verify_session(db, token)


# --- Root redirect ---
from fastapi import APIRouter as _AR  # just to keep imports at top

_root_router = APIRouter(tags=["root"])


@_root_router.get("/")
def root_redirect():
    return RedirectResponse(url="/web/download", status_code=302)


# We'll add this to the app via the router module
router_root = _root_router


# --- Login / Logout ---


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db_session)):
    has_password = admin_service.admin_has_password(db)
    return templates.TemplateResponse(
        "admin/login.html", {"request": request, "error": None, "has_password": has_password}
    )


@router.post("/login", response_class=HTMLResponse)
def handle_login(
    request: Request,
    username: str = Form(default=""),
    password: str = Form(default=""),
    admin_key: str = Form(default=""),
    db: Session = Depends(get_db_session),
):
    has_password = admin_service.admin_has_password(db)

    if has_password:
        # Password-based login
        user = admin_service.authenticate_admin(db, username, password)
        if not user:
            return templates.TemplateResponse(
                "admin/login.html",
                {"request": request, "error": "用户名或密码错误", "has_password": True},
            )
    else:
        # Key-based login
        user = admin_service.authenticate_admin_by_key(db, admin_key)
        if not user:
            return templates.TemplateResponse(
                "admin/login.html",
                {"request": request, "error": "管理密钥无效", "has_password": False},
            )

    token = admin_service.create_session(db, user.id)
    request.session["admin_token"] = token
    return RedirectResponse(url="/admin/dashboard", status_code=302)


@router.post("/logout")
def handle_logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/admin/login", status_code=302)


# --- Dashboard ---


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db_session)):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    stats = file_service.get_category_stats(db)
    return templates.TemplateResponse(
        "admin/dashboard.html",
        {"request": request, "admin": admin, "stats": stats},
    )


# --- Category Management ---


@router.get("/categories", response_class=HTMLResponse)
def categories_list(request: Request, db: Session = Depends(get_db_session)):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    categories = category_service.get_all_categories(db, include_disabled=True)
    message = request.query_params.get("message")
    error = request.query_params.get("error")
    return templates.TemplateResponse(
        "admin/categories.html",
        {
            "request": request,
            "admin": admin,
            "categories": categories,
            "message": message,
            "error": error,
        },
    )


@router.get("/categories/new", response_class=HTMLResponse)
def new_category_form(request: Request, db: Session = Depends(get_db_session)):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    return templates.TemplateResponse(
        "admin/category_form.html",
        {"request": request, "admin": admin, "category": None, "error": None},
    )


@router.post("/categories", response_class=HTMLResponse)
def create_category(
    request: Request,
    name: str = Form(...),
    identifier: str = Form(...),
    naming_template: str = Form(...),
    description: str = Form(default=""),
    db: Session = Depends(get_db_session),
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    try:
        category_service.create_category(
            db,
            name=name,
            identifier=identifier,
            naming_template=naming_template,
            description=description or None,
        )
        return RedirectResponse(
            url="/admin/categories?message=分类创建成功", status_code=302
        )
    except Exception as e:
        return templates.TemplateResponse(
            "admin/category_form.html",
            {"request": request, "admin": admin, "category": None, "error": str(e)},
        )


@router.get("/categories/{cat_id}/edit", response_class=HTMLResponse)
def edit_category_form(
    cat_id: int, request: Request, db: Session = Depends(get_db_session)
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    cat = category_service.get_category_by_id(db, cat_id)
    if not cat:
        return RedirectResponse(
            url="/admin/categories?error=分类不存在", status_code=302
        )

    return templates.TemplateResponse(
        "admin/category_form.html",
        {"request": request, "admin": admin, "category": cat, "error": None},
    )


@router.post("/categories/{cat_id}/edit", response_class=HTMLResponse)
def update_category(
    cat_id: int,
    request: Request,
    name: str = Form(...),
    description: str = Form(default=""),
    db: Session = Depends(get_db_session),
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    try:
        category_service.update_category(
            db, cat_id, name=name, description=description or None
        )
        return RedirectResponse(
            url="/admin/categories?message=分类更新成功", status_code=302
        )
    except Exception as e:
        cat = category_service.get_category_by_id(db, cat_id)
        return templates.TemplateResponse(
            "admin/category_form.html",
            {"request": request, "admin": admin, "category": cat, "error": str(e)},
        )


@router.post("/categories/{cat_id}/toggle")
def toggle_category(
    cat_id: int, request: Request, db: Session = Depends(get_db_session)
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    cat = category_service.get_category_by_id(db, cat_id)
    if not cat:
        return RedirectResponse(
            url="/admin/categories?error=分类不存在", status_code=302
        )

    category_service.toggle_category(db, cat_id, not cat.is_enabled)
    action = "启用" if not cat.is_enabled else "禁用"
    return RedirectResponse(
        url=f"/admin/categories?message=分类已{action}", status_code=302
    )


@router.post("/categories/{cat_id}/delete")
def delete_category(
    cat_id: int, request: Request, db: Session = Depends(get_db_session)
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    try:
        category_service.delete_category(db, cat_id)
        return RedirectResponse(
            url="/admin/categories?message=分类已删除", status_code=302
        )
    except Exception as e:
        return RedirectResponse(
            url=f"/admin/categories?error={str(e)}", status_code=302
        )


# --- API Key Management ---


@router.get("/api-keys", response_class=HTMLResponse)
def api_keys_list(request: Request, db: Session = Depends(get_db_session)):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    keys = api_key_service.list_api_keys(db)
    new_key = request.session.pop("new_api_key", None)
    new_admin_key = request.session.pop("new_admin_key", None)
    message = request.query_params.get("message")
    return templates.TemplateResponse(
        "admin/api_keys.html",
        {
            "request": request,
            "admin": admin,
            "keys": keys,
            "new_key": new_key,
            "new_admin_key": new_admin_key,
            "message": message,
        },
    )


@router.post("/api-keys")
def generate_api_key(
    request: Request,
    label: str = Form(default=""),
    key_type: str = Form(default="upload"),
    db: Session = Depends(get_db_session),
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    if key_type not in ("upload", "download"):
        return RedirectResponse(
            url="/admin/api-keys?message=无效的密钥类型", status_code=302
        )

    plaintext, key_record = api_key_service.generate_api_key(
        db, label=label or None, key_type=key_type
    )
    # Store key in session to avoid URL special-char truncation
    request.session["new_api_key"] = plaintext
    type_label = "上传" if key_type == "upload" else "下载"
    return RedirectResponse(
        url=f"/admin/api-keys?message={type_label}密钥已生成，请立即保存",
        status_code=302,
    )


@router.post("/api-keys/{key_id}/disable")
def disable_api_key(
    key_id: int, request: Request, db: Session = Depends(get_db_session)
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    try:
        api_key_service.disable_api_key(db, key_id)
        return RedirectResponse(
            url="/admin/api-keys?message=密钥已禁用", status_code=302
        )
    except Exception as e:
        return RedirectResponse(
            url=f"/admin/api-keys?message={str(e)}", status_code=302
        )


# --- Change Password ---


@router.get("/change-password", response_class=HTMLResponse)
def change_password_page(request: Request, db: Session = Depends(get_db_session)):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    message = request.query_params.get("message")
    error = request.query_params.get("error")
    return templates.TemplateResponse(
        "admin/change_password.html",
        {"request": request, "admin": admin, "message": message, "error": error},
    )


@router.post("/change-password", response_class=HTMLResponse)
def handle_change_password(
    request: Request,
    old_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db_session),
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    if new_password != confirm_password:
        return RedirectResponse(
            url="/admin/change-password?error=两次输入的新密码不一致", status_code=302
        )
    if len(new_password) < 8:
        return RedirectResponse(
            url="/admin/change-password?error=新密码长度不能少于8位", status_code=302
        )

    ok = admin_service.change_password(db, admin.id, old_password, new_password)
    if not ok:
        return RedirectResponse(
            url="/admin/change-password?error=原密码错误", status_code=302
        )

    return RedirectResponse(
        url="/admin/change-password?message=密码修改成功", status_code=302
    )


# --- Admin Key Management ---


@router.post("/generate-admin-key")
def generate_admin_key(
    request: Request,
    db: Session = Depends(get_db_session),
):
    admin = _get_admin_or_redirect(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)

    plaintext, prefix = admin_service.generate_admin_key(db, admin.id)
    request.session["new_admin_key"] = plaintext
    return RedirectResponse(
        url="/admin/api-keys?message=管理密钥已生成，初始密码已删除，以后请使用此密钥登录",
        status_code=302,
    )
