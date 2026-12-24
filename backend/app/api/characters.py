import asyncio
import json
import math
from collections.abc import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.agents.base import UsageTracker
from app.agents.character_agent import (
    aggregate_character_analysis,
    analyze_chapter_profile,
    extract_batch,
)
from app.db.session import get_session
from app.models import (
    Chapter,
    Character,
    CharacterAnalysis,
    CharacterProfile,
    ModelConfig,
)
from app.schemas import (
    CharacterAnalyzeRequest,
    CharacterCreate,
    CharacterExtractItem,
    CharacterExtractRequest,
    CharacterRead,
    CharacterUpdate,
)
from app.services.usage import record_usage

router = APIRouter(prefix="/api", tags=["characters"])


def _sse(event: str, data) -> str:
    return f"data: {json.dumps({'event': event, 'data': data}, ensure_ascii=False)}\n\n"


def _get_config(session: Session) -> ModelConfig:
    cfg = session.get(ModelConfig, 1)
    return cfg if cfg is not None else ModelConfig(id=1)


def _cache_model(cfg: ModelConfig) -> str:
    return f"{cfg.provider}:{cfg.model_name}"


def _to_read(c: Character) -> CharacterRead:
    return CharacterRead(
        id=c.id,
        book_id=c.book_id,
        name=c.name,
        aliases=json.loads(c.aliases) if c.aliases else [],
        first_appearance_idx=c.first_appearance_idx,
        description=c.description,
    )


def _resolve_chapters(
    session: Session,
    book_id: str,
    start_idx: int | None = None,
    end_idx: int | None = None,
) -> list[Chapter]:
    stmt = select(Chapter).where(Chapter.book_id == book_id)
    if start_idx is not None and end_idx is not None:
        s, e = min(start_idx, end_idx), max(start_idx, end_idx)
        stmt = stmt.where(Chapter.idx >= s, Chapter.idx <= e)
    return list(session.exec(stmt.order_by(Chapter.idx)).all())


@router.get("/books/{book_id}/characters", response_model=list[CharacterRead])
def list_characters(book_id: str, session: Session = Depends(get_session)) -> list[CharacterRead]:
    chars = session.exec(select(Character).where(Character.book_id == book_id)).all()
    return [_to_read(c) for c in chars]


@router.post("/books/{book_id}/characters", response_model=CharacterRead)
def create_character(
    book_id: str, payload: CharacterCreate, session: Session = Depends(get_session)
) -> CharacterRead:
    ch = Character(
        id=uuid4().hex,
        book_id=book_id,
        name=payload.name,
        aliases=json.dumps(payload.aliases or [], ensure_ascii=False),
    )
    session.add(ch)
    session.commit()
    session.refresh(ch)
    return _to_read(ch)


@router.put("/characters/{character_id}", response_model=CharacterRead)
def update_character(
    character_id: str, payload: CharacterUpdate, session: Session = Depends(get_session)
) -> CharacterRead:
    ch = session.get(Character, character_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="人物不存在")
    if payload.name is not None:
        ch.name = payload.name
    if payload.aliases is not None:
        ch.aliases = json.dumps(payload.aliases, ensure_ascii=False)
    if payload.description is not None:
        ch.description = payload.description
    session.add(ch)
    session.commit()
    session.refresh(ch)
    return _to_read(ch)


@router.delete("/characters/{character_id}")
def delete_character(character_id: str, session: Session = Depends(get_session)) -> dict:
    ch = session.get(Character, character_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="人物不存在")
    session.delete(ch)
    session.commit()
    return {"ok": True}


@router.post("/books/{book_id}/characters/extract")
async def extract(
    book_id: str,
    payload: CharacterExtractRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    chapters = _resolve_chapters(session, book_id, payload.start_idx, payload.end_idx)
    if not chapters:
        raise HTTPException(status_code=400, detail="未找到章节")
    cfg = _get_config(session)
    model = _cache_model(cfg)

    async def gen() -> AsyncIterator[str]:
        batch_size = 10
        total = math.ceil(len(chapters) / batch_size)
        yield _sse("start", {"message": f"共 {total} 批，开始抽取人物"})
        usage = UsageTracker()
        merged: dict[str, CharacterExtractItem] = {}
        try:
            for i in range(total):
                batch = chapters[i * batch_size : (i + 1) * batch_size]
                items = await asyncio.to_thread(extract_batch, cfg, batch, usage)
                for item in items:
                    existing_item = merged.get(item.name)
                    if existing_item is None:
                        merged[item.name] = item
                        continue
                    existing_item.aliases = list(
                        dict.fromkeys(existing_item.aliases + item.aliases)
                    )
                    if item.first_appearance_idx is not None and (
                        existing_item.first_appearance_idx is None
                        or item.first_appearance_idx < existing_item.first_appearance_idx
                    ):
                        existing_item.first_appearance_idx = item.first_appearance_idx
                    if item.description and not existing_item.description:
                        existing_item.description = item.description
                yield _sse("progress", {"message": f"已抽取 {i + 1}/{total} 批"})

            added: list[CharacterRead] = []
            for item in merged.values():
                existing = session.exec(
                    select(Character).where(
                        Character.book_id == book_id,
                        Character.name == item.name,
                    )
                ).first()
                if existing is None:
                    ch = Character(
                        id=uuid4().hex,
                        book_id=book_id,
                        name=item.name,
                        aliases=json.dumps(item.aliases, ensure_ascii=False),
                        first_appearance_idx=item.first_appearance_idx,
                        description=item.description,
                    )
                    session.add(ch)
                    session.commit()
                    session.refresh(ch)
                    added.append(_to_read(ch))
            usage_dict = record_usage(
                session,
                book_id=book_id,
                kind="character_extract",
                model=model,
                tracker=usage,
            )
            if usage_dict:
                yield _sse("usage", usage_dict)
            yield _sse("result", [c.model_dump() for c in added])
        except Exception as e:  # noqa: BLE001
            yield _sse("error", str(e))
        finally:
            yield _sse("done", {})

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/characters/{character_id}/analyses")
def list_character_analyses(
    character_id: str, session: Session = Depends(get_session)
) -> list[dict]:
    character = session.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="人物不存在")
    rows = session.exec(
        select(CharacterAnalysis)
        .where(CharacterAnalysis.character_id == character_id)
        .order_by(CharacterAnalysis.created_at.desc())
    ).all()
    out: list[dict] = []
    for r in rows:
        try:
            analysis = json.loads(r.analysis_json)
        except Exception:  # noqa: BLE001
            analysis = {}
        out.append(
            {
                "id": r.id,
                "character_id": r.character_id,
                "range_a_start": r.range_a_start,
                "range_a_end": r.range_a_end,
                "verdict": r.verdict,
                "analysis": analysis,
                "model": r.model,
                "created_at": r.created_at,
            }
        )
    return out


@router.post("/books/{book_id}/characters/analyze")
async def analyze(
    book_id: str,
    payload: CharacterAnalyzeRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    character = session.get(Character, payload.character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="人物不存在")
    chapters = _resolve_chapters(session, book_id, payload.start_idx, payload.end_idx)
    if not chapters:
        raise HTTPException(status_code=400, detail="未找到章节")
    cfg = _get_config(session)
    model = _cache_model(cfg)

    async def gen() -> AsyncIterator[str]:
        yield _sse("start", {"message": f"分析人物「{character.name}」"})
        usage = UsageTracker()
        try:
            names = [character.name]
            try:
                names += json.loads(character.aliases or "[]")
            except Exception:  # noqa: BLE001
                pass
            target_chapters = [
                c for c in chapters if any(n and n in c.content for n in names)
            ]
            if not target_chapters:
                yield _sse("error", "所选章节范围内未找到该人物")
                return

            chapter_profiles = []
            total = len(target_chapters)
            for i, ch in enumerate(target_chapters, 1):
                yield _sse(
                    "progress",
                    {"message": f"分章分析第 {ch.idx} 章（{i}/{total}）..."},
                )
                prof = await asyncio.to_thread(
                    analyze_chapter_profile, cfg, character.name, ch, usage
                )
                chapter_profiles.append((ch.idx, prof))

                existing_p = session.exec(
                    select(CharacterProfile).where(
                        CharacterProfile.character_id == character.id,
                        CharacterProfile.chapter_id == ch.id,
                        CharacterProfile.model == model,
                    ).order_by(CharacterProfile.created_at.desc())
                ).first()
                if existing_p is not None:
                    existing_p.profile_json = prof.model_dump_json()
                    session.add(existing_p)
                else:
                    session.add(
                        CharacterProfile(
                            id=uuid4().hex,
                            character_id=character.id,
                            chapter_id=ch.id,
                            model=model,
                            profile_json=prof.model_dump_json(),
                        )
                    )
                session.commit()

            yield _sse(
                "progress",
                {"message": f"汇总 {total} 章性格档案，判断性格变化..."},
            )
            result = await asyncio.to_thread(
                aggregate_character_analysis,
                cfg,
                character.name,
                chapter_profiles,
                payload.start_idx,
                payload.end_idx,
                usage,
            )
            session.add(
                CharacterAnalysis(
                    id=uuid4().hex,
                    character_id=character.id,
                    range_a_start=payload.start_idx,
                    range_a_end=payload.end_idx,
                    verdict=result.verdict,
                    analysis_json=result.model_dump_json(),
                    model=model,
                )
            )
            session.commit()
            usage_dict = record_usage(
                session,
                book_id=book_id,
                kind="character_analyze",
                model=model,
                tracker=usage,
            )
            if usage_dict:
                yield _sse("usage", usage_dict)
            out = result.model_dump()
            out["chapter_profiles"] = [
                {"chapter": idx, **prof.model_dump()} for idx, prof in chapter_profiles
            ]
            yield _sse("result", out)
        except Exception as e:  # noqa: BLE001
            yield _sse("error", str(e))
        finally:
            yield _sse("done", {})

    return StreamingResponse(gen(), media_type="text/event-stream")
