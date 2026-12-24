import asyncio
import json
from collections.abc import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.agents.base import UsageTracker
from app.agents.summary_agent import (
    parse_range_summary,
    summarize_chapter,
    summarize_chapter_stream,
    summarize_range_stream,
)
from app.db.session import get_session
from app.models import Chapter, ChapterSummary, ModelConfig, RangeSummary
from app.schemas import ChapterSummaryData, SummarizeRequest
from app.services.usage import record_usage

router = APIRouter(prefix="/api/books", tags=["summaries"])


def _sse(event: str, data) -> str:
    return f"data: {json.dumps({'event': event, 'data': data}, ensure_ascii=False)}\n\n"


def _get_config(session: Session) -> ModelConfig:
    cfg = session.get(ModelConfig, 1)
    return cfg if cfg is not None else ModelConfig(id=1)


def _cache_model(cfg: ModelConfig) -> str:
    return f"{cfg.provider}:{cfg.model_name}"


def _resolve_chapters(
    session: Session, book_id: str, payload: SummarizeRequest
) -> list[Chapter]:
    if payload.chapter_ids:
        rows = session.exec(
            select(Chapter)
            .where(Chapter.id.in_(payload.chapter_ids))
            .order_by(Chapter.idx)
        ).all()
        return list(rows)
    if payload.start_idx is not None and payload.end_idx is not None:
        start = min(payload.start_idx, payload.end_idx)
        end = max(payload.start_idx, payload.end_idx)
        rows = session.exec(
            select(Chapter)
            .where(
                Chapter.book_id == book_id,
                Chapter.idx >= start,
                Chapter.idx <= end,
            )
            .order_by(Chapter.idx)
        ).all()
        return list(rows)
    return []


def _find_cached(session: Session, chapter_id: str, model: str) -> ChapterSummary | None:
    return session.exec(
        select(ChapterSummary).where(
            ChapterSummary.chapter_id == chapter_id,
            ChapterSummary.model == model,
        )
    ).first()


def _find_cached_range(
    session: Session, book_id: str, start_idx: int, end_idx: int, model: str
) -> RangeSummary | None:
    return session.exec(
        select(RangeSummary)
        .where(
            RangeSummary.book_id == book_id,
            RangeSummary.start_idx == start_idx,
            RangeSummary.end_idx == end_idx,
            RangeSummary.model == model,
        )
        .order_by(RangeSummary.created_at.desc())
    ).first()


@router.post("/{book_id}/summaries")
async def summarize(
    book_id: str,
    payload: SummarizeRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    chapters = _resolve_chapters(session, book_id, payload)
    if not chapters:
        raise HTTPException(status_code=400, detail="未找到章节")
    cfg = _get_config(session)
    model = _cache_model(cfg)

    if len(chapters) == 1:
        return StreamingResponse(
            _single_chapter_stream(session, cfg, model, chapters[0]),
            media_type="text/event-stream",
        )

    start_idx = chapters[0].idx
    end_idx = chapters[-1].idx
    cached_range = _find_cached_range(session, book_id, start_idx, end_idx, model)
    if cached_range is not None:

        async def _cached_range_stream() -> AsyncIterator[str]:
            yield _sse("start", {"message": "命中缓存"})
            yield _sse("result", json.loads(cached_range.summary_json))
            yield _sse("done", {})

        return StreamingResponse(
            _cached_range_stream(), media_type="text/event-stream"
        )

    return StreamingResponse(
        _range_stream(session, cfg, model, book_id, chapters),
        media_type="text/event-stream",
    )


async def _single_chapter_stream(
    session: Session, cfg: ModelConfig, model: str, chapter: Chapter
) -> AsyncIterator[str]:
    cached = _find_cached(session, chapter.id, model)
    if cached is not None:
        yield _sse("start", {"message": "命中缓存"})
        yield _sse("result", json.loads(cached.summary_json))
        yield _sse("done", {})
        return

    yield _sse("start", {"message": "开始概括"})
    full = ""
    usage = UsageTracker()
    try:
        async for delta in summarize_chapter_stream(cfg, chapter, usage):
            full += delta
            yield _sse("chat", delta)
        data = json.loads(full)
        session.add(
            ChapterSummary(
                id=uuid4().hex,
                chapter_id=chapter.id,
                model=model,
                summary_json=full,
            )
        )
        session.commit()
        usage_dict = record_usage(
            session, book_id=chapter.book_id, kind="summary", model=model, tracker=usage
        )
        if usage_dict:
            yield _sse("usage", usage_dict)
        yield _sse("result", data)
    except Exception as e:  # noqa: BLE001
        yield _sse("error", str(e))
    finally:
        yield _sse("done", {})


async def _range_stream(
    session: Session,
    cfg: ModelConfig,
    model: str,
    book_id: str,
    chapters: list[Chapter],
) -> AsyncIterator[str]:
    start_idx = chapters[0].idx
    end_idx = chapters[-1].idx
    yield _sse("start", {"message": f"概括第 {start_idx}~{end_idx} 章"})
    usage = UsageTracker()

    try:
        # 1. 收集各章摘要（缓存命中直接用，缺失则补算）
        summaries: list[ChapterSummaryData] = []
        for ch in chapters:
            cached = _find_cached(session, ch.id, model)
            if cached is not None:
                summaries.append(ChapterSummaryData(**json.loads(cached.summary_json)))
                continue
            yield _sse("progress", {"message": f"补算第 {ch.idx} 章摘要..."})
            s = await asyncio.to_thread(summarize_chapter, cfg, ch, usage)
            summaries.append(s)
            session.add(
                ChapterSummary(
                    id=uuid4().hex,
                    chapter_id=ch.id,
                    model=model,
                    summary_json=s.model_dump_json(),
                )
            )
            session.commit()

        # 2. 聚合区间摘要（流式）
        full = ""
        async for delta in summarize_range_stream(
            cfg, start_idx, end_idx, summaries, usage
        ):
            full += delta
            yield _sse("chat", delta)
        data = parse_range_summary(full)
        session.add(
            RangeSummary(
                id=uuid4().hex,
                book_id=book_id,
                start_idx=start_idx,
                end_idx=end_idx,
                model=model,
                summary_json=full,
            )
        )
        session.commit()
        usage_dict = record_usage(
            session, book_id=book_id, kind="summary", model=model, tracker=usage
        )
        if usage_dict:
            yield _sse("usage", usage_dict)
        yield _sse("result", data.model_dump())
    except Exception as e:  # noqa: BLE001
        yield _sse("error", str(e))
    finally:
        yield _sse("done", {})


@router.get("/{book_id}/summaries")
def list_summaries(
    book_id: str, session: Session = Depends(get_session)
) -> dict:
    chapters = session.exec(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.idx)
    ).all()
    idx_map = {c.id: c.idx for c in chapters}
    chapter_items: list[dict] = []
    if idx_map:
        rows = session.exec(
            select(ChapterSummary).where(
                ChapterSummary.chapter_id.in_(list(idx_map))
            )
        ).all()
        for r in rows:
            try:
                data = json.loads(r.summary_json)
            except Exception:  # noqa: BLE001
                data = {}
            chapter_items.append(
                {
                    "chapter_id": r.chapter_id,
                    "chapter_idx": idx_map.get(r.chapter_id),
                    "model": r.model,
                    "summary": data,
                    "created_at": r.created_at,
                }
            )
        chapter_items.sort(key=lambda x: (x["chapter_idx"] or 0, x["created_at"]))

    range_items: list[dict] = []
    for r in session.exec(
        select(RangeSummary)
        .where(RangeSummary.book_id == book_id)
        .order_by(RangeSummary.created_at.desc())
    ).all():
        try:
            data = json.loads(r.summary_json)
        except Exception:  # noqa: BLE001
            data = {}
        range_items.append(
            {
                "id": r.id,
                "start_idx": r.start_idx,
                "end_idx": r.end_idx,
                "model": r.model,
                "summary": data,
                "created_at": r.created_at,
            }
        )

    return {"chapter_summaries": chapter_items, "range_summaries": range_items}
