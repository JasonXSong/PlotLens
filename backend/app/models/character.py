from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class Character(SQLModel, table=True):
    id: str = Field(primary_key=True)
    book_id: str = Field(foreign_key="book.id", index=True)
    name: str
    aliases: str = "[]"  # JSON 数组
    first_appearance_idx: Optional[int] = None
    description: Optional[str] = None
    created_at: str = Field(default_factory=utcnow)


class CharacterProfile(SQLModel, table=True):
    id: str = Field(primary_key=True)
    character_id: str = Field(foreign_key="character.id", index=True)
    chapter_id: str = Field(foreign_key="chapter.id", index=True)
    model: str
    profile_json: str
    created_at: str = Field(default_factory=utcnow)


class CharacterAnalysis(SQLModel, table=True):
    id: str = Field(primary_key=True)
    character_id: str = Field(foreign_key="character.id", index=True)
    range_a_start: Optional[int] = None
    range_a_end: Optional[int] = None
    range_b_start: Optional[int] = None
    range_b_end: Optional[int] = None
    verdict: str  # transformation | enrichment
    analysis_json: str
    model: str
    created_at: str = Field(default_factory=utcnow)
