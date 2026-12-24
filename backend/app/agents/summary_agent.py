import json
from collections.abc import AsyncIterator

from app.agents.base import UsageTracker, completion, stream_completion
from app.models import Chapter, ModelConfig
from app.schemas import ChapterSummaryData, RangeSummaryData

_SINGLE_PROMPT = """你是小说剧情概括助手。请阅读下面这一章，输出一个 JSON 对象（不要输出任何其他内容、不要用 Markdown 代码块包裹），格式如下：

{{
  "chapter_no": {chapter_no},
  "title": "章节标题",
  "summary": "本章剧情概括（发生了什么，2-4 句）",
  "key_turning_points": ["关键转折点，没有则为空数组"],
  "foreshadowing": ["伏笔或线索，没有则为空数组"],
  "characters_involved": ["本章涉及的主要人物"],
  "next_hint": "章末悬念或引出下章的内容"
}}

章节内容：
{content}
"""

_RANGE_PROMPT = """你是小说剧情概括助手。下面是第 {start_idx} 到第 {end_idx} 章的各章摘要（JSON 数组）。请综合这些摘要，输出一个 JSON 对象（不要输出任何其他内容、不要用 Markdown 代码块包裹），概括这一区间的整体剧情：

{{
  "start_idx": {start_idx},
  "end_idx": {end_idx},
  "summary": "区间整体剧情概括（3-5 句）",
  "key_turning_points": ["跨章节的关键转折"],
  "foreshadowing": ["跨章节的伏笔线索，没有则为空数组"],
  "characters_involved": ["区间主要人物"],
  "next_hint": "区间结尾的悬念"
}}

各章摘要：
{summaries_json}
"""


async def summarize_chapter_stream(
    cfg: ModelConfig, chapter: Chapter, usage: UsageTracker | None = None
) -> AsyncIterator[str]:
    """单章概括，流式输出 JSON 文本。"""
    prompt = _SINGLE_PROMPT.format(chapter_no=chapter.idx, content=chapter.content)
    resp = stream_completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=2048,
        response_format={"type": "json_object"},
    )
    for chunk in resp:
        if usage is not None:
            usage.add_chunk(chunk)
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def summarize_chapter(
    cfg: ModelConfig, chapter: Chapter, usage: UsageTracker | None = None
) -> ChapterSummaryData:
    """单章概括（非流式），返回结构化对象。用于区间补算缺失摘要。"""
    prompt = _SINGLE_PROMPT.format(chapter_no=chapter.idx, content=chapter.content)
    resp = completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=2048,
        response_format={"type": "json_object"},
    )
    if usage is not None:
        usage.add_message(resp)
    raw = resp.choices[0].message.content
    data = json.loads(raw)
    return ChapterSummaryData(**data)


async def summarize_range_stream(
    cfg: ModelConfig,
    start_idx: int,
    end_idx: int,
    chapter_summaries: list[ChapterSummaryData],
    usage: UsageTracker | None = None,
) -> AsyncIterator[str]:
    """区间聚合，流式输出 JSON 文本。"""
    summaries_json = json.dumps(
        [s.model_dump() for s in chapter_summaries], ensure_ascii=False, indent=2
    )
    prompt = _RANGE_PROMPT.format(
        start_idx=start_idx, end_idx=end_idx, summaries_json=summaries_json
    )
    resp = stream_completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=2048,
        response_format={"type": "json_object"},
    )
    for chunk in resp:
        if usage is not None:
            usage.add_chunk(chunk)
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def parse_range_summary(raw: str) -> RangeSummaryData:
    """从区间聚合返回的 JSON 文本解析结构化对象。"""
    return RangeSummaryData(**json.loads(raw))
