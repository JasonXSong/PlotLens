from charset_normalizer import from_bytes

from app.services.parser.chapter_split import ChapterBlock, split_chapters


def parse_txt(raw: bytes) -> list[ChapterBlock]:
    """TXT：自动检测编码 → 解码 → 切分章节。"""
    best = from_bytes(raw).best()
    text = str(best) if best else raw.decode("utf-8", errors="replace")
    return split_chapters(text)
