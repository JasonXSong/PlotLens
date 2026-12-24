import json
from uuid import uuid4

from sqlmodel import Session

from app.db.session import engine
from app.models import Book, Chapter, Task
from app.services.parser import parse_txt
from app.services.parser.epub import parse_epub


def _title_from_filename(filename: str) -> str:
    return filename.rsplit(".", 1)[0] if "." in filename else filename


def run_import(task_id: str, filename: str, raw: bytes) -> None:
    """同步导入任务（在线程池中执行）。"""
    with Session(engine) as session:
        task = session.get(Task, task_id)
        if task is None:
            return
        task.status = "running"
        task.progress = 0.05
        session.add(task)
        session.commit()

        try:
            ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
            blocks = parse_epub(raw) if ext == "epub" else parse_txt(raw)

            book = Book(
                id=uuid4().hex,
                title=_title_from_filename(filename),
                source_file=filename,
            )
            session.add(book)

            total = max(len(blocks), 1)
            for i, block in enumerate(blocks, 1):
                chapter = Chapter(
                    id=uuid4().hex,
                    book_id=book.id,
                    idx=i,
                    chapter_no=block.no,
                    title=block.title,
                    content=block.content,
                    word_count=len(block.content),
                    needs_fix=block.needs_fix,
                )
                session.add(chapter)
                task.progress = 0.05 + 0.85 * (i / total)
                session.add(task)
                if i % 20 == 0:
                    session.commit()

            task.status = "done"
            task.progress = 1.0
            task.result_json = json.dumps(
                {"book_id": book.id, "chapters": len(blocks)}, ensure_ascii=False
            )
            session.add(task)
            session.commit()
        except Exception as e:  # noqa: BLE001
            task.status = "failed"
            task.error = str(e)
            session.add(task)
            session.commit()
