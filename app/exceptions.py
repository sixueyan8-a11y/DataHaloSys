from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse


class DataHaloError(Exception):
    """Base exception for DataHalo."""

    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class InvalidApiKeyError(DataHaloError):
    def __init__(self, message: str = "Invalid or disabled API key"):
        super().__init__(message, status_code=401)


class CategoryNotFoundError(DataHaloError):
    def __init__(self, identifier: str):
        super().__init__(
            f"Category '{identifier}' not found or disabled", status_code=400
        )


class FilenameValidationError(DataHaloError):
    def __init__(self, filename: str, category: str, hint: str = ""):
        msg = f"Filename '{filename}' does not match category \"{category}\" rule"
        if hint:
            msg += f" (expected: {hint})"
        super().__init__(msg, status_code=400)


class DuplicateFileError(DataHaloError):
    def __init__(self, filename: str, category: str):
        super().__init__(
            f"File '{filename}' already exists in category '{category}'",
            status_code=409,
        )


class TemplateValidationError(DataHaloError):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class PresetCategoryError(DataHaloError):
    def __init__(self, action: str):
        super().__init__(
            f"Cannot {action} a preset category", status_code=403
        )


def register_exception_handlers(app):
    @app.exception_handler(DataHaloError)
    async def datahalo_error_handler(request: Request, exc: DataHaloError):
        if request.url.path.startswith("/api/"):
            return JSONResponse(
                status_code=exc.status_code,
                content={"status": "error", "message": exc.message},
            )
        # For web pages, we re-raise as HTTPException so templates can handle it
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    @app.exception_handler(404)
    async def not_found_handler(request: Request, exc):
        if request.url.path.startswith("/api/"):
            return JSONResponse(
                status_code=404,
                content={"status": "error", "message": "Not found"},
            )
        return HTMLResponse("<h1>404 - Not Found</h1>", status_code=404)

    @app.exception_handler(500)
    async def internal_error_handler(request: Request, exc):
        if request.url.path.startswith("/api/"):
            return JSONResponse(
                status_code=500,
                content={"status": "error", "message": "Internal server error"},
            )
        return HTMLResponse("<h1>500 - Internal Server Error</h1>", status_code=500)
