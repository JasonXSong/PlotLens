from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.db.session import get_session
from app.models import Task
from app.schemas import TaskRead

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: str, session: Session = Depends(get_session)) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="task not found")
    return task
