from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.db.session import get_session
from app.models import TokenUsage

router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("/summary")
def usage_summary(
    book_id: str | None = None, session: Session = Depends(get_session)
) -> dict:
    stmt = select(TokenUsage)
    if book_id:
        stmt = stmt.where(TokenUsage.book_id == book_id)
    rows = session.exec(stmt).all()

    total = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    by_kind: dict[str, dict] = {}
    for r in rows:
        total["prompt_tokens"] += r.prompt_tokens
        total["completion_tokens"] += r.completion_tokens
        total["total_tokens"] += r.total_tokens
        bucket = by_kind.setdefault(
            r.kind,
            {
                "kind": r.kind,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        )
        bucket["prompt_tokens"] += r.prompt_tokens
        bucket["completion_tokens"] += r.completion_tokens
        bucket["total_tokens"] += r.total_tokens

    return {"total": total, "count": len(rows), "by_kind": list(by_kind.values())}


@router.get("/recent")
def recent_usage(
    limit: int = 20, session: Session = Depends(get_session)
) -> list[dict]:
    rows = session.exec(
        select(TokenUsage).order_by(TokenUsage.id.desc()).limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "book_id": r.book_id,
            "kind": r.kind,
            "model": r.model,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "total_tokens": r.total_tokens,
            "created_at": r.created_at,
        }
        for r in rows
    ]
