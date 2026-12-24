from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.book import utcnow


class ModelConfig(SQLModel, table=True):
    id: int = Field(default=1, primary_key=True)
    provider: str = "deepseek"  # deepseek | ollama
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: str = "deepseek-flash"
    is_active: bool = True
    updated_at: str = Field(default_factory=utcnow)
