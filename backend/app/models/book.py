from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Book(SQLModel, table=True):
    id: str = Field(primary_key=True)
    title: str
    author: Optional[str] = None
    cover: Optional[str] = None
    description: Optional[str] = None
    source_file: Optional[str] = None
    created_at: str = Field(default_factory=utcnow)
    updated_at: str = Field(default_factory=utcnow)
