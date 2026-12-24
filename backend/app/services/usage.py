from sqlmodel import Session

from app.agents.base import UsageTracker
from app.models import TokenUsage


def record_usage(
    session: Session,
    *,
    book_id: str | None,
    kind: str,
    model: str,
    tracker: UsageTracker,
) -> dict | None:
    """若 tracker 有用量则写一条 TokenUsage 记录并返回用量 dict，否则返回 None。"""
    if tracker.empty:
        return None
    session.add(
        TokenUsage(
            book_id=book_id,
            kind=kind,
            model=model,
            prompt_tokens=tracker.prompt_tokens,
            completion_tokens=tracker.completion_tokens,
            total_tokens=tracker.total_tokens,
        )
    )
    session.commit()
    return tracker.as_dict()
