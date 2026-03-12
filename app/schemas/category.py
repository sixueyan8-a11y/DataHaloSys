from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    identifier: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-zA-Z][a-zA-Z0-9_]{2,19}$")
    naming_template: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=64)
    description: Optional[str] = None


class CategoryResponse(BaseModel):
    id: int
    name: str
    identifier: str
    naming_template: str
    filename_regex: str
    description: Optional[str]
    is_preset: bool
    is_enabled: bool
    has_period: bool
    period_values: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
