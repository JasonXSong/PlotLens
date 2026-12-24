import asyncio
import json
from collections.abc import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.agents.base import UsageTracker
from app.agents.branch_agent import resolve_anchor, write_segment_stream
from app.db.session import get_session
from app.models import (
    Branch,
    BranchContent,
    Chapter,
    ChapterSummary,
    Character,
    CharacterAnalysis,
    ModelConfig,
)
from app.schemas import BranchContinueRequest, BranchCreateRequest, BranchSettings
from app.services.usage import record_usage

router = APIRouter(prefix="/api", tags=["branches"])


def _sse(event: str, data) -> str:
    return f"data: {json.dumps({'event': event, 'data': data}, ensure_ascii=False)}\n\n"


def _get_config(session: Session) -> ModelConfig:
    cfg = session.get(ModelConfig, 1)
    return cfg if cfg is not None else ModelConfig(id=1)


def _cache_model(cfg: ModelConfig) -> str:
    return f"{cfg.provider}:{cfg.model_name}"


def _chapter_summary(session: Session, chapter_id: str) -> str:
    row = session.exec(
        select(ChapterSummary)
        .where(ChapterSummary.chapter_id == chapter_id)
        .order_by(ChapterSummary.created_at.desc())
    ).first()
    if row is None:
        return ""
    try:
        return json.loads(row.summary_json).get("summary", "")
    except Exception:  # noqa: BLE001
        return ""


def _build_context(
    session: Session,
    book_id: str,
    anchor_idx: int,
    settings: BranchSettings,
) -> str:
    """组装续写上下文：最近 5 章原文 + 前 N 章摘要 + 人物档案。"""
    recent = session.exec(
        select(Chapter)
        .where(Chapter.book_id == book_id, Chapter.idx <= anchor_idx)
        .order_by(Chapter.idx.desc())
        .limit(5)
    ).all()
    recent = list(reversed(recent))
    recent_text = "\n\n".join(
        f"第{ch.idx}章 {ch.title or ''}\n{ch.content[:1500]}" for ch in recent
    )

    summaries = session.exec(
        select(Chapter)
        .where(Chapter.book_id == book_id, Chapter.idx <= anchor_idx)
        .order_by(Chapter.idx.desc())
        .limit(settings.context_chapters)
    ).all()
    summary_parts = []
    for ch in reversed(summaries):
        s = _chapter_summary(session, ch.id)
        if s:
            summary_parts.append(f"第{ch.idx}章：{s}")
    summary_text = "\n".join(summary_parts)

    chars = session.exec(select(Character).where(Character.book_id == book_id)).all()
    mentioned = [c for c in chars if c.name and c.name in recent_text]
    related = (mentioned or list(chars))[:8]
    lines: list[str] = []
    for c in related:
        line = f"{c.name}：{c.description or ''}"
        analysis = session.exec(
            select(CharacterAnalysis)
            .where(CharacterAnalysis.character_id == c.id)
            .order_by(CharacterAnalysis.created_at.desc())
        ).first()
        if analysis is not None:
            try:
                data = json.loads(analysis.analysis_json)
                prof = data.get("profile") or {}
                traits = "、".join(prof.get("personality_traits") or [])
                beliefs = "；".join(prof.get("beliefs") or [])
                behavior = "；".join(prof.get("behavior_patterns") or [])
                goals = "；".join(prof.get("goals") or [])
                if traits:
                    line += f"\n  性格标签：{traits[:200]}"
                if beliefs:
                    line += f"\n  信念：{beliefs[:200]}"
                if behavior:
                    line += f"\n  行为模式：{behavior[:200]}"
                if goals:
                    line += f"\n  目标：{goals[:200]}"
                if data.get("summary"):
                    line += f"\n  性格分析结论：{str(data['summary'])[:200]}"
                if data.get("verdict") == "transformation":
                    line += "\n  注意：该人物经历过性格转变"
            except Exception:  # noqa: BLE001
                pass
        lines.append(line)
    char_text = "\n".join(lines)

    return (
        f"【最近章节原文】\n{recent_text}\n\n"
        f"【前情摘要】\n{summary_text or '（暂无摘要）'}\n\n"
        f"【主要人物】\n{char_text or '（暂无人物信息）'}"
    )


def _chapter_meta(session: Session, book_id: str) -> list[dict]:
    chapters = session.exec(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.idx)
    ).all()
    meta = []
    for ch in chapters:
        s = _chapter_summary(session, ch.id)
        meta.append({"idx": ch.idx, "title": ch.title or "", "summary": s[:150]})
    return meta


@router.post("/books/{book_id}/branches")
async def create_branch(
    book_id: str,
    payload: BranchCreateRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    cfg = _get_config(session)
    model = _cache_model(cfg)
    usage = UsageTracker()

    # 解析锚点章节 idx
    if payload.anchor_type == "chapter":
        anchor_chapter = session.get(Chapter, payload.anchor_chapter_id or "")
        if anchor_chapter is None or anchor_chapter.book_id != book_id:
            raise HTTPException(status_code=404, detail="锚点章节不存在")
        anchor_idx = anchor_chapter.idx
        anchor_chapter_id = anchor_chapter.id
        anchor_plot_desc = None
    elif payload.anchor_type == "plot":
        meta = _chapter_meta(session, book_id)
        if not meta:
            raise HTTPException(status_code=400, detail="暂无章节信息")
        anchor_idx = await asyncio.to_thread(
            resolve_anchor, cfg, payload.anchor_plot_desc or "", meta, usage
        )
        anchor_chapter_id = session.exec(
            select(Chapter.id).where(Chapter.book_id == book_id, Chapter.idx == anchor_idx)
        ).first()
        anchor_plot_desc = payload.anchor_plot_desc
    else:
        raise HTTPException(status_code=400, detail="anchor_type 必须是 chapter 或 plot")

    context = _build_context(session, book_id, anchor_idx, payload.settings)
    settings_json = payload.settings.model_dump_json()

    async def gen() -> AsyncIterator[str]:
        yield _sse("start", {"message": f"从第 {anchor_idx} 章后开始续写"})
        full_text = ""
        history = ""
        try:
            max_segments = 12
            for _seg in range(max_segments):
                seg_text = ""
                async for delta in write_segment_stream(
                    cfg,
                    context,
                    payload.premise,
                    history,
                    usage,
                    constraint=payload.settings.constraint,
                ):
                    seg_text += delta
                    yield _sse("chat", delta)
                full_text += seg_text
                history = seg_text[-3000:]  # 只保留最近一段，避免上下文过长
                yield _sse(
                    "progress",
                    {"message": f"已写 {len(full_text)}/{payload.settings.target_words} 字"},
                )
                if len(full_text) >= payload.settings.target_words:
                    break

            branch = Branch(
                id=uuid4().hex,
                book_id=book_id,
                anchor_type=payload.anchor_type,
                anchor_chapter_id=anchor_chapter_id,
                anchor_plot_desc=anchor_plot_desc,
                parent_branch_id=None,
                premise=payload.premise,
                title=payload.premise[:20],
            )
            session.add(branch)
            session.commit()
            session.refresh(branch)
            content = BranchContent(
                id=uuid4().hex,
                branch_id=branch.id,
                content=full_text,
                word_count=len(full_text),
                model=model,
                settings_json=settings_json,
            )
            session.add(content)
            session.commit()
            usage_dict = record_usage(
                session,
                book_id=book_id,
                kind="branch_write",
                model=model,
                tracker=usage,
            )
            if usage_dict:
                yield _sse("usage", usage_dict)
            yield _sse("result", {"branch_id": branch.id, "word_count": len(full_text)})
        except Exception as e:  # noqa: BLE001
            yield _sse("error", str(e))
        finally:
            yield _sse("done", {})

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/branches/{branch_id}/continue")
async def continue_branch(
    branch_id: str,
    payload: BranchContinueRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    parent = session.get(Branch, branch_id)
    if parent is None:
        raise HTTPException(status_code=404, detail="分支不存在")
    cfg = _get_config(session)
    model = _cache_model(cfg)
    usage = UsageTracker()

    parent_contents = session.exec(
        select(BranchContent)
        .where(BranchContent.branch_id == parent.id)
        .order_by(BranchContent.created_at.desc())
    ).all()
    parent_text = "\n\n".join(c.content for c in parent_contents)

    settings = payload.settings or BranchSettings()
    anchor_idx = 1
    if parent.anchor_chapter_id:
        _ch = session.get(Chapter, parent.anchor_chapter_id)
        if _ch is not None:
            anchor_idx = _ch.idx
    context = _build_context(session, parent.book_id, anchor_idx, settings)

    async def gen() -> AsyncIterator[str]:
        yield _sse("start", {"message": "继续续写分支"})
        full_text = ""
        history = parent_text[-3000:]
        try:
            max_segments = 12
            for _seg in range(max_segments):
                seg_text = ""
                async for delta in write_segment_stream(
                    cfg,
                    context,
                    payload.premise,
                    history,
                    usage,
                    constraint=settings.constraint,
                ):
                    seg_text += delta
                    yield _sse("chat", delta)
                full_text += seg_text
                history = seg_text[-3000:]
                yield _sse(
                    "progress",
                    {"message": f"已写 {len(full_text)}/{settings.target_words} 字"},
                )
                if len(full_text) >= settings.target_words:
                    break

            branch = Branch(
                id=uuid4().hex,
                book_id=parent.book_id,
                anchor_type=parent.anchor_type,
                anchor_chapter_id=parent.anchor_chapter_id,
                anchor_plot_desc=parent.anchor_plot_desc,
                parent_branch_id=parent.id,
                premise=payload.premise,
                title=payload.premise[:20],
            )
            session.add(branch)
            session.commit()
            session.refresh(branch)
            session.add(
                BranchContent(
                    id=uuid4().hex,
                    branch_id=branch.id,
                    content=full_text,
                    word_count=len(full_text),
                    model=model,
                    settings_json=settings.model_dump_json(),
                )
            )
            session.commit()
            usage_dict = record_usage(
                session,
                book_id=parent.book_id,
                kind="branch_write",
                model=model,
                tracker=usage,
            )
            if usage_dict:
                yield _sse("usage", usage_dict)
            yield _sse("result", {"branch_id": branch.id, "word_count": len(full_text)})
        except Exception as e:  # noqa: BLE001
            yield _sse("error", str(e))
        finally:
            yield _sse("done", {})

    return StreamingResponse(gen(), media_type="text/event-stream")


def _branch_to_dict(session: Session, b: Branch) -> dict:
    contents = session.exec(
        select(BranchContent)
        .where(BranchContent.branch_id == b.id)
        .order_by(BranchContent.created_at)
    ).all()
    children = session.exec(
        select(Branch).where(Branch.parent_branch_id == b.id).order_by(Branch.created_at)
    ).all()
    return {
        "id": b.id,
        "book_id": b.book_id,
        "anchor_type": b.anchor_type,
        "anchor_chapter_id": b.anchor_chapter_id,
        "anchor_plot_desc": b.anchor_plot_desc,
        "parent_branch_id": b.parent_branch_id,
        "premise": b.premise,
        "title": b.title,
        "created_at": b.created_at,
        "contents": [
            {
                "id": c.id,
                "content": c.content,
                "word_count": c.word_count,
                "model": c.model,
            }
            for c in contents
        ],
        "children": [_branch_to_dict(session, ch) for ch in children],
    }


@router.get("/books/{book_id}/branches")
def list_branches(book_id: str, session: Session = Depends(get_session)) -> list[dict]:
    roots = session.exec(
        select(Branch)
        .where(Branch.book_id == book_id, Branch.parent_branch_id.is_(None))
        .order_by(Branch.created_at)
    ).all()
    return [_branch_to_dict(session, b) for b in roots]
