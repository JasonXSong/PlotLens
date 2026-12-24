import json
from collections.abc import AsyncIterator

from app.agents.base import UsageTracker, completion, stream_completion
from app.models import ModelConfig

_SEGMENT_PROMPT = """你是小说续写助手。请严格模仿原著的文风、叙事节奏和人物说话方式，为小说续写一段剧情。

【本段剧情约束】
{constraint_text}

【用户想要的剧情方向】
{premise}

【前情与人物信息】
{context}

【已写内容（接着往下写，不要重复、不要另起炉灶）】
{history}

请续写下一段（约 1500~2000 字），直接输出正文内容，不要输出任何标题、说明或标记。
"""

_CONSTRAINT_TEXT = {
    "strict": "请严格按照【用户想要的剧情方向】展开，核心设定与关键走向必须遵循；在此基础上保持人物一致性与原著文风。",
    "reference": "【用户想要的剧情方向】仅作参考，可灵活处理；请优先保持原著逻辑、人物性格与既有剧情的连贯一致。",
}

_ANCHOR_PROMPT = """下面是小说各章节的标题与摘要。请根据用户的剧情描述，判断这段剧情发生在哪一章之后（即续写应从哪一章开始）。

用户剧情描述：{plot_desc}

章节信息（JSON 数组，idx=章节号）：
{meta_json}

请只输出一个 JSON 对象，不要输出其他内容：{{"anchor_idx": 章节号}}"""


def resolve_anchor(
    cfg: ModelConfig,
    plot_desc: str,
    chapter_meta: list[dict],
    usage: UsageTracker | None = None,
) -> int:
    """根据剧情描述，从章节元信息中匹配最相关章节，返回锚点章节 idx。"""
    meta_json = json.dumps(chapter_meta, ensure_ascii=False)
    prompt = _ANCHOR_PROMPT.format(plot_desc=plot_desc, meta_json=meta_json)
    resp = completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=100,
        response_format={"type": "json_object"},
    )
    if usage is not None:
        usage.add_message(resp)
    data = json.loads(resp.choices[0].message.content)
    return int(data.get("anchor_idx", 1))


async def write_segment_stream(
    cfg: ModelConfig,
    context: str,
    premise: str,
    history: str = "",
    usage: UsageTracker | None = None,
    constraint: str = "reference",
) -> AsyncIterator[str]:
    """流式续写一段。"""
    constraint_text = _CONSTRAINT_TEXT.get(constraint, _CONSTRAINT_TEXT["reference"])
    prompt = _SEGMENT_PROMPT.format(
        context=context,
        premise=premise,
        history=history or "（无，从锚点处开始写起）",
        constraint_text=constraint_text,
    )
    resp = stream_completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=3000,
    )
    for chunk in resp:
        if usage is not None:
            usage.add_chunk(chunk)
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
