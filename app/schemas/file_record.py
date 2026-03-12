from datetime import date, datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class FileUploadResponse(BaseModel):
    status: str = "success"
    data: Dict[str, Any]


class FileListResponse(BaseModel):
    status: str = "success"
    data: Dict[str, Any]


class ErrorResponse(BaseModel):
    status: str = "error"
    message: str
