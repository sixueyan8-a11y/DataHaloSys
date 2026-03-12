from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ApiKeyCreate(BaseModel):
    label: Optional[str] = Field(None, max_length=64)


class ApiKeyResponse(BaseModel):
    id: int
    key_prefix: str
    label: Optional[str]
    is_active: bool
    created_at: datetime
    last_used_at: Optional[datetime]

    class Config:
        from_attributes = True


class ApiKeyCreated(BaseModel):
    """Response when a new key is created — includes plaintext (one-time only)."""
    id: int
    key_prefix: str
    plaintext_key: str
    label: Optional[str]
    message: str = "请立即保存此密钥，它将不再显示。"
