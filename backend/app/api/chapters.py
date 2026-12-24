from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db.session import get_session
from app.models import Chapter
from app.schemas import ChapterContent, ChapterRead, ChapterUpdate

router = APIRouter(prefix="/api", tags=["chapters"])


@router.get("/books/{book_id}/chapters", response_model=list[ChapterRead])
def list_chapters(book_id: str, session: Session = Depends(get_session)) -> list[Chapter]:
    chapters = session.exec(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.idx)
    ).all()
    return list(chapters)


@router.get("/chapters/{chapter_id}", response_model=ChapterContent)
def get_chapter(chapter_id: str, session: Session = Depends(get_session)) -> ChapterContent:
    chapter = session.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="chapter not found")
    return ChapterContent(content=chapter.content)


@router.put("/chapters/{chapter_id}", response_model=ChapterRead)
def update_chapter(
    chapter_id: str, payload: ChapterUpdate, session: Session = Depends(get_session)
) -> Chapter:
    chapter = session.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="chapter not found")
    if payload.title is not None:
        chapter.title = payload.title
    if payload.content is not None:
        chapter.content = payload.content
        chapter.word_count = len(payload.content)
    if payload.needs_fix is not None:
        chapter.needs_fix = payload.needs_fix
    session.add(chapter)
    session.commit()
    session.refresh(chapter)
    return chapter
