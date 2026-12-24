from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    books,
    branches,
    chapters,
    characters,
    models,
    summaries,
    tasks,
    usage,
)
from app.config import settings
from app.db.session import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(books.router)
app.include_router(branches.router)
app.include_router(chapters.router)
app.include_router(characters.router)
app.include_router(summaries.router)
app.include_router(models.router)
app.include_router(tasks.router)
app.include_router(usage.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
