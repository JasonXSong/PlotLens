import json

from app.agents.base import UsageTracker, completion
from app.models import Chapter, ModelConfig
from app.schemas import (
    ChapterProfileData,
    CharacterAnalysisData,
    CharacterExtractItem,
)

_MAX_BATCH_CHAPTERS = 10
_MAX_EXTRACT_CHARS = 8000
_MAX_ANALYZE_CHARS = 15000

_EXTRACT_PROMPT = """你是小说人物识别助手。请阅读下面的小说章节内容，识别其中出现的**主要人物**（排除纯路人、无名龙套），输出 JSON 对象（不要输出其他内容、不要用 Markdown 代码块包裹）：

{{
  "characters": [
    {{
      "name": "人物标准名",
      "aliases": ["别名/称呼"],
      "first_appearance_idx": 首次出现的章节号,
      "description": "一句话介绍"
    }}
  ]
}}

要求：
- 同一个人的不同称呼（如「张三」和「三哥」）归并为一条：标准名放 name，其余称呼放 aliases。
- 只列主要人物。

章节内容：
{content}
"""

_ANALYZE_PROMPT = """你是小说人物性格分析助手。请分析人物「{name}」在第 {start}~{end} 章范围内的性格，输出 JSON 对象（不要输出其他内容、不要用 Markdown 代码块包裹）：

{{
  "character": "{name}",
  "profile": {{
    "personality_traits": ["性格标签"],
    "beliefs": ["信念/价值观"],
    "behavior_patterns": ["行为模式"],
    "goals": ["目标/动机"]
  }},
  "evidence": [
    {{"chapter": 章节号, "quote": "原文片段", "trait": "对应的性格标签"}}
  ],
  "changes": [
    {{
      "dimension": "性格标签|信念|行为模式|目标",
      "before": "早期表现",
      "after": "后期表现",
      "reason": "变化原因",
      "trigger_chapters": [关键章节号],
      "change_type": "transformation 或 enrichment"
    }}
  ],
  "summary": "整体结论（2-3句）"
}}

changes 字段说明：
- 描述该人物在此范围内的性格变化。
- 若某性格维度发生**冲突性改变**（前后矛盾、方向转变），change_type 填 "transformation"；
- 若只是**补充细节、加深印象**（前后一致、更丰满），change_type 填 "enrichment"。
- 没有明显变化时，changes 返回空数组。

章节内容：
{content}
"""


def _join_chapters(chapters: list[Chapter], limit: int) -> str:
    parts: list[str] = []
    total = 0
    for ch in chapters:
        text = f"第{ch.idx}章 {ch.title or ''}\n{ch.content}"
        parts.append(text)
        total += len(text)
        if total >= limit:
            break
    return "\n\n".join(parts)


def extract_batch(
    cfg: ModelConfig, chapters: list[Chapter], usage: UsageTracker | None = None
) -> list[CharacterExtractItem]:
    """单批抽取人物（供流式接口逐批调用）。"""
    content = _join_chapters(chapters, _MAX_EXTRACT_CHARS)
    prompt = _EXTRACT_PROMPT.format(content=content)
    resp = completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=2048,
        response_format={"type": "json_object"},
    )
    if usage is not None:
        usage.add_message(resp)
    data = json.loads(resp.choices[0].message.content)
    return [CharacterExtractItem(**c) for c in data.get("characters", [])]


def extract_characters(cfg: ModelConfig, chapters: list[Chapter]) -> list[CharacterExtractItem]:
    """分批抽取人物，按标准名合并去重。"""
    merged: dict[str, CharacterExtractItem] = {}
    for i in range(0, len(chapters), _MAX_BATCH_CHAPTERS):
        batch = chapters[i : i + _MAX_BATCH_CHAPTERS]
        for item in extract_batch(cfg, batch):
            existing = merged.get(item.name)
            if existing is None:
                merged[item.name] = item
                continue
            existing.aliases = list(dict.fromkeys(existing.aliases + item.aliases))
            if item.first_appearance_idx is not None and (
                existing.first_appearance_idx is None
                or item.first_appearance_idx < existing.first_appearance_idx
            ):
                existing.first_appearance_idx = item.first_appearance_idx
            if item.description and not existing.description:
                existing.description = item.description
    return list(merged.values())


def analyze_character(
    cfg: ModelConfig,
    character_name: str,
    chapters: list[Chapter],
    start_idx: int,
    end_idx: int,
    usage: UsageTracker | None = None,
) -> CharacterAnalysisData:
    """分析人物性格，程序判定转变/丰满。"""
    content = _join_chapters(chapters, _MAX_ANALYZE_CHARS)
    prompt = _ANALYZE_PROMPT.format(
        name=character_name, start=start_idx, end=end_idx, content=content
    )
    resp = completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=3000,
        response_format={"type": "json_object"},
    )
    if usage is not None:
        usage.add_message(resp)
    data = json.loads(resp.choices[0].message.content)
    result = CharacterAnalysisData(**data)
    # 程序判定：存在冲突性变化 → transformation；否则 enrichment
    result.verdict = (
        "transformation"
        if any(c.change_type == "transformation" for c in result.changes)
        else "enrichment"
    )
    return result


_CHAPTER_PROFILE_PROMPT = """你是小说人物性格分析助手。请仅基于下面这一章原文，提炼人物「{name}」在第 {chapter} 章中体现出的性格档案，输出一个 JSON 对象（不要输出其他内容、不要用 Markdown 代码块包裹）：

{{
  "personality_traits": ["性格标签"],
  "beliefs": ["信念/价值观"],
  "behavior_patterns": ["行为模式"],
  "goals": ["目标/动机"],
  "evidence": [
    {{"quote": "原文短句", "trait": "对应的性格标签"}}
  ]
}}

要求：只提取本章确实体现出的内容，不要臆测；本章若几乎没有提到该人物，各项可为空数组。

章节内容：
{content}
"""

_AGGREGATE_PROMPT = """你是小说人物性格分析助手。下面是人物「{name}」在第 {start}~{end} 章范围内逐章提炼的性格档案（按章节顺序）。请综合这些分章档案，完成整体分析：

1. profile：整体性格档案（personality_traits / beliefs / behavior_patterns / goals）
2. evidence：挑出最具代表性的原文证据（每条含 chapter、quote、trait）
3. changes：跨章节的性格变化。某维度若发生冲突性改变（前后矛盾、方向转变），change_type 填 transformation；若只是补充细节、加深印象，填 enrichment；没有明显变化则返回空数组。每条含 dimension、before、after、reason、trigger_chapters、change_type
4. verdict：存在 transformation 则为 transformation，否则 enrichment
5. summary：2-3 句整体结论

请输出 JSON 对象（不要输出其他内容）：
{{
  "character": "{name}",
  "verdict": "transformation 或 enrichment",
  "profile": {{"personality_traits": [], "beliefs": [], "behavior_patterns": [], "goals": []}},
  "evidence": [{{"chapter": 1, "quote": "...", "trait": "..."}}],
  "changes": [{{"dimension": "...", "before": "...", "after": "...", "reason": "...", "trigger_chapters": [1, 2], "change_type": "transformation"}}],
  "summary": "..."
}}

分章档案（JSON）：
{profiles_json}
"""

_MAX_CHAPTER_PROFILE_CHARS = 8000


def analyze_chapter_profile(
    cfg: ModelConfig,
    character_name: str,
    chapter: Chapter,
    usage: UsageTracker | None = None,
) -> ChapterProfileData:
    """单章人物性格档案。"""
    content = (
        f"第{chapter.idx}章 {chapter.title or ''}\n"
        f"{chapter.content[:_MAX_CHAPTER_PROFILE_CHARS]}"
    )
    prompt = _CHAPTER_PROFILE_PROMPT.format(
        name=character_name, chapter=chapter.idx, content=content
    )
    resp = completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=1500,
        response_format={"type": "json_object"},
    )
    if usage is not None:
        usage.add_message(resp)
    data = json.loads(resp.choices[0].message.content)
    profile = ChapterProfileData(**data)
    profile.chapter = chapter.idx
    return profile


def aggregate_character_analysis(
    cfg: ModelConfig,
    character_name: str,
    chapter_profiles: list[tuple[int, ChapterProfileData]],
    start_idx: int,
    end_idx: int,
    usage: UsageTracker | None = None,
) -> CharacterAnalysisData:
    """综合逐章档案，生成整体分析 + 转变/丰满判定。"""
    payload = [{"chapter": idx, **prof.model_dump()} for idx, prof in chapter_profiles]
    profiles_json = json.dumps(payload, ensure_ascii=False, indent=2)
    prompt = _AGGREGATE_PROMPT.format(
        name=character_name,
        start=start_idx,
        end=end_idx,
        profiles_json=profiles_json,
    )
    resp = completion(
        cfg,
        [{"role": "user", "content": prompt}],
        max_tokens=3000,
        response_format={"type": "json_object"},
    )
    if usage is not None:
        usage.add_message(resp)
    data = json.loads(resp.choices[0].message.content)
    result = CharacterAnalysisData(**data)
    result.verdict = (
        "transformation"
        if any(c.change_type == "transformation" for c in result.changes)
        else "enrichment"
    )
    return result
