from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlmodel import Session, func, select

from app.db.session import get_session
from app.models import (
    Book,
    Branch,
    BranchContent,
    Chapter,
    ChapterSummary,
    Character,
    CharacterAnalysis,
    CharacterProfile,
    RangeSummary,
    Task,
    TokenUsage,
)
from app.schemas import BookCreate, BookRead, BookUpdate
from app.tasks.import_task import run_import

router = APIRouter(prefix="/api/books", tags=["books"])


def _to_read(book: Book, chapter_count: int) -> BookRead:
    return BookRead(
        id=book.id,
        title=book.title,
        author=book.author,
        cover=book.cover,
        description=book.description,
        chapter_count=chapter_count,
        created_at=book.created_at,
        updated_at=book.updated_at,
    )


def _chapter_count(session: Session, book_id: str) -> int:
    return session.exec(
        select(func.count()).select_from(Chapter).where(Chapter.book_id == book_id)
    ).one()


@router.post("/import")
async def import_book(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> dict:
    raw = await file.read()
    task_id = uuid4().hex
    session.add(Task(id=task_id, type="import", status="pending"))
    session.commit()
    background_tasks.add_task(run_import, task_id, file.filename or "未命名", raw)
    return {"task_id": task_id}


@router.get("", response_model=list[BookRead])
def list_books(session: Session = Depends(get_session)) -> list[BookRead]:
    books = session.exec(select(Book).order_by(Book.created_at.desc())).all()
    return [_to_read(b, _chapter_count(session, b.id)) for b in books]


@router.post("", response_model=BookRead)
def create_book(payload: BookCreate, session: Session = Depends(get_session)) -> BookRead:
    book = Book(id=uuid4().hex, **payload.model_dump())
    session.add(book)
    session.commit()
    session.refresh(book)
    return _to_read(book, 0)


@router.get("/{book_id}", response_model=BookRead)
def get_book(book_id: str, session: Session = Depends(get_session)) -> BookRead:
    book = session.get(Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="book not found")
    return _to_read(book, _chapter_count(session, book_id))


@router.put("/{book_id}", response_model=BookRead)
def update_book(
    book_id: str, payload: BookUpdate, session: Session = Depends(get_session)
) -> BookRead:
    book = session.get(Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="book not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(book, field, value)
    session.add(book)
    session.commit()
    session.refresh(book)
    return _to_read(book, _chapter_count(session, book_id))


@router.delete("/{book_id}")
def delete_book(book_id: str, session: Session = Depends(get_session)) -> dict:
    book = session.get(Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="book not found")

    chapter_ids = list(
        session.exec(select(Chapter.id).where(Chapter.book_id == book_id)).all()
    )
    character_ids = list(
        session.exec(select(Character.id).where(Character.book_id == book_id)).all()
    )
    branch_ids = list(
        session.exec(select(Branch.id).where(Branch.book_id == book_id)).all()
    )

    if chapter_ids:
        for row in session.exec(
            select(ChapterSummary).where(ChapterSummary.chapter_id.in_(chapter_ids))
        ).all():
            session.delete(row)
    if character_ids:
        for row in session.exec(
            select(CharacterProfile).where(
                CharacterProfile.character_id.in_(character_ids)
            )
        ).all():
            session.delete(row)
        for row in session.exec(
            select(CharacterAnalysis).where(
                CharacterAnalysis.character_id.in_(character_ids)
            )
        ).all():
            session.delete(row)
    if branch_ids:
        for row in session.exec(
            select(BranchContent).where(BranchContent.branch_id.in_(branch_ids))
        ).all():
            session.delete(row)
    for row in session.exec(
        select(RangeSummary).where(RangeSummary.book_id == book_id)
    ).all():
        session.delete(row)
    for row in session.exec(
        select(TokenUsage).where(TokenUsage.book_id == book_id)
    ).all():
        session.delete(row)
    for row in session.exec(
        select(Chapter).where(Chapter.book_id == book_id)
    ).all():
        session.delete(row)
    for row in session.exec(
        select(Character).where(Character.book_id == book_id)
    ).all():
        session.delete(row)
    for row in session.exec(select(Branch).where(Branch.book_id == book_id)).all():
        session.delete(row)
    session.delete(book)
    session.commit()
    return {"ok": True}
