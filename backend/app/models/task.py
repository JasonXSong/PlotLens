from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class Task(SQLModel, table=True):
    id: str = Field(primary_key=True)
    type: str  # import | summarize | analyze | branch
    status: str = "pending"  # pending | running | done | failed
    progress: float = 0.0
    params_json: Optional[str] = None
    result_json: Optional[str] = None
    error: Optional[str] = None
    created_at: str = Field(default_factory=utcnow)
    updated_at: str = Field(default_factory=utcnow)
