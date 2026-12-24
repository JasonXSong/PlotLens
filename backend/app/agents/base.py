import logging
import time
from collections.abc import Iterator
from typing import Any

import litellm

from app.models import ModelConfig

logger = logging.getLogger(__name__)

# 失败重试：最多 3 次，退避 1s / 3s
_RETRY_ATTEMPTS = 3
_RETRY_DELAYS = (1.0, 3.0)
# 这些状态码是请求本身的问题，重试无意义
_NO_RETRY_STATUS = {400, 401, 403, 404, 422}


class UsageTracker:
    """累计一次操作（可能含多次 LLM 调用）的 token 用量。"""

    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0

    def add(self, usage: Any) -> None:
        if usage is None:
            return
        if isinstance(usage, dict):
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            tt = int(usage.get("total_tokens") or 0)
        else:
            pt = int(getattr(usage, "prompt_tokens", 0) or 0)
            ct = int(getattr(usage, "completion_tokens", 0) or 0)
            tt = int(getattr(usage, "total_tokens", 0) or 0)
        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.total_tokens += tt or (pt + ct)

    def add_message(self, response: Any) -> None:
        self.add(getattr(response, "usage", None))

    def add_chunk(self, chunk: Any) -> None:
        self.add(getattr(chunk, "usage", None))

    @property
    def empty(self) -> bool:
        return self.total_tokens == 0

    def as_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


def _should_retry(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    return status not in _NO_RETRY_STATUS


def _delay(attempt: int) -> float:
    return _RETRY_DELAYS[min(attempt, len(_RETRY_DELAYS) - 1)]


def model_str(cfg: ModelConfig) -> str:
    if cfg.provider == "deepseek":
        return f"openai/{cfg.model_name}"
    if cfg.provider == "ollama":
        return f"ollama_chat/{cfg.model_name}"
    raise ValueError(f"unknown provider: {cfg.provider}")


def api_kwargs(cfg: ModelConfig) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if cfg.provider == "deepseek":
        kwargs["api_key"] = cfg.api_key
        kwargs["api_base"] = cfg.base_url or "https://api.deepseek.com"
    elif cfg.provider == "ollama":
        kwargs["api_base"] = cfg.base_url or "http://127.0.0.1:11434"
    return kwargs


def request_kwargs(cfg: ModelConfig, kwargs: dict[str, Any]) -> dict[str, Any]:
    """合并调用参数：DeepSeek 默认关闭思考模式（结构化 JSON 任务不需要，且省 token）。"""
    merged = api_kwargs(cfg)
    merged.update(kwargs)
    if cfg.provider == "deepseek":
        extra = dict(merged.get("extra_body") or {})
        extra.setdefault("thinking", {"type": "disabled"})
        merged["extra_body"] = extra
    return merged


def completion(cfg: ModelConfig, messages: list[dict], **kwargs: Any) -> Any:
    """非流式补全，失败自动重试（最多 3 次）。"""
    for attempt in range(_RETRY_ATTEMPTS):
        try:
            return litellm.completion(
                model=model_str(cfg),
                messages=messages,
                **request_kwargs(cfg, kwargs),
            )
        except Exception as exc:  # noqa: BLE001
            if attempt == _RETRY_ATTEMPTS - 1 or not _should_retry(exc):
                raise
            wait = _delay(attempt)
            logger.warning("LLM 调用失败，%.0fs 后重试(%s): %s", wait, attempt + 1, exc)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def stream_completion(cfg: ModelConfig, messages: list[dict], **kwargs: Any) -> Iterator[Any]:
    """流式补全。若在吐出第一个 chunk 之前失败则自动重试（已输出内容后不重试，避免重复）。"""
    # 流式调用需要显式要求返回 usage（最后一个 chunk 带 usage、choices 为空）
    if cfg.provider == "deepseek":
        kwargs.setdefault("stream_options", {"include_usage": True})

    def _gen() -> Iterator[Any]:
        for attempt in range(_RETRY_ATTEMPTS):
            emitted = False
            try:
                resp = litellm.completion(
                    model=model_str(cfg),
                    messages=messages,
                    stream=True,
                    **request_kwargs(cfg, kwargs),
                )
                for chunk in resp:
                    emitted = True
                    yield chunk
                return
            except Exception as exc:  # noqa: BLE001
                if emitted or attempt == _RETRY_ATTEMPTS - 1 or not _should_retry(exc):
                    raise
                wait = _delay(attempt)
                logger.warning("流式调用失败，%.0fs 后重试(%s): %s", wait, attempt + 1, exc)
                time.sleep(wait)

    return _gen()


def test_model(provider: str, cfg: ModelConfig) -> tuple[bool, str]:
    tmp = cfg.model_copy(update={"provider": provider})
    try:
        completion(tmp, [{"role": "user", "content": "回复两个字：正常"}], max_tokens=8)
        return True, "连接成功"
    except Exception as e:  # noqa: BLE001
        return False, str(e)
