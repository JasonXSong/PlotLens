from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class TokenUsage(SQLModel, table=True):
    """一次操作（可能含多次 LLM 调用）的 token 用量汇总。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    book_id: Optional[str] = Field(default=None, index=True)
    kind: str  # summary | character_extract | character_analyze | branch_write | branch_anchor
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    created_at: str = Field(default_factory=utcnow)
