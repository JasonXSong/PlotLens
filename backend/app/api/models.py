from typing import Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.agents.base import test_model
from app.db.session import get_session
from app.models import ModelConfig
from app.schemas import (
    ModelConfigRead,
    ModelConfigUpdate,
    ModelTestRequest,
    ModelTestResponse,
)

router = APIRouter(prefix="/api/models", tags=["models"])


def _get_or_create(session: Session) -> ModelConfig:
    cfg = session.get(ModelConfig, 1)
    if cfg is None:
        cfg = ModelConfig(id=1)
        session.add(cfg)
        session.commit()
        session.refresh(cfg)
    return cfg


@router.get("/config", response_model=ModelConfigRead)
def get_config(session: Session = Depends(get_session)) -> ModelConfigRead:
    cfg = _get_or_create(session)
    return ModelConfigRead(
        provider=cfg.provider,
        api_key="******" if cfg.api_key else None,
        base_url=cfg.base_url,
        model_name=cfg.model_name,
        is_active=cfg.is_active,
    )


@router.put("/config", response_model=ModelConfigRead)
def update_config(
    payload: ModelConfigUpdate, session: Session = Depends(get_session)
) -> ModelConfigRead:
    cfg = _get_or_create(session)
    cfg.provider = payload.provider
    cfg.base_url = payload.base_url
    cfg.model_name = payload.model_name
    if payload.api_key:
        cfg.api_key = payload.api_key
    session.add(cfg)
    session.commit()
    session.refresh(cfg)
    return ModelConfigRead(
        provider=cfg.provider,
        api_key="******" if cfg.api_key else None,
        base_url=cfg.base_url,
        model_name=cfg.model_name,
        is_active=cfg.is_active,
    )


@router.post("/test", response_model=ModelTestResponse)
def test(payload: ModelTestRequest, session: Session = Depends(get_session)) -> ModelTestResponse:
    cfg = _get_or_create(session)
    provider = payload.provider or cfg.provider
    ok, message = test_model(provider, cfg)
    return ModelTestResponse(ok=ok, message=message)
