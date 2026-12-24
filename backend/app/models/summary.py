from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class ChapterSummary(SQLModel, table=True):
    id: str = Field(primary_key=True)
    chapter_id: str = Field(foreign_key="chapter.id", index=True)
    model: str
    summary_json: str  # 结构化 JSON 文本
    created_at: str = Field(default_factory=utcnow)


class RangeSummary(SQLModel, table=True):
    id: str = Field(primary_key=True)
    book_id: str = Field(foreign_key="book.id", index=True)
    start_idx: Optional[int] = None
    end_idx: Optional[int] = None
    model: str
    summary_json: str
    created_at: str = Field(default_factory=utcnow)
