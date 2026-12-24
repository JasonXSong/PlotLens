from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class Chapter(SQLModel, table=True):
    id: str = Field(primary_key=True)
    book_id: str = Field(foreign_key="book.id", index=True)
    idx: int
    chapter_no: Optional[str] = None
    title: Optional[str] = None
    content: str
    word_count: int = 0
    needs_fix: bool = False
    created_at: str = Field(default_factory=utcnow)
