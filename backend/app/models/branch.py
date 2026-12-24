from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class Branch(SQLModel, table=True):
    id: str = Field(primary_key=True)
    book_id: str = Field(foreign_key="book.id", index=True)
    anchor_type: str  # chapter | plot
    anchor_chapter_id: Optional[str] = None
    anchor_plot_desc: Optional[str] = None
    parent_branch_id: Optional[str] = None
    premise: Optional[str] = None
    title: Optional[str] = None
    created_at: str = Field(default_factory=utcnow)


class BranchContent(SQLModel, table=True):
    id: str = Field(primary_key=True)
    branch_id: str = Field(foreign_key="branch.id", index=True)
    content: str
    word_count: int = 0
    model: str
    settings_json: str = "{}"
    created_at: str = Field(default_factory=utcnow)
