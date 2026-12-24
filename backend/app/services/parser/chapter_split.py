import re
from dataclasses import dataclass, field


@dataclass
class ChapterBlock:
    no: str
    title: str
    content: str
    needs_fix: bool = False


# 匹配「第X章」：中文数字或阿拉伯数字，后可跟标题
CHAPTER_RE = re.compile(
    r"^\s*第\s*([零〇一二三四五六七八九十百千万0-9]+)\s*章\s*[:：.、\s]?\s*(.*)$"
)


def split_chapters(text: str) -> list[ChapterBlock]:
    """按「第X章」切分正文，返回章节块列表（含标题）。"""
    lines = text.splitlines()
    chapters: list[ChapterBlock] = []
    current: ChapterBlock | None = None
    preamble: list[str] = []

    for line in lines:
        m = CHAPTER_RE.match(line)
        if m:
            if current is not None:
                chapters.append(current)
            current = ChapterBlock(no=m.group(1), title=m.group(2).strip(), content="")
        else:
            if current is None:
                preamble.append(line)
            else:
                current.content += line + "\n"

    if current is not None:
        chapters.append(current)

    # 无任何「第X章」匹配时，退回按空行整段切分
    if not chapters:
        blocks = _split_by_blank(text)
        chapters = [
            ChapterBlock(no=str(i), title="", content=b, needs_fix=True)
            for i, b in enumerate(blocks, 1)
        ]

    # 序言/楔子等无编号内容并入第一章开头（简化：丢弃序言）
    if preamble and chapters:
        chapters[0].content = "\n".join(preamble) + "\n" + chapters[0].content

    return chapters


def _split_by_blank(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", text)
    return [p.strip() for p in parts if p.strip()]
