import io
import re

from ebooklib import ITEM_DOCUMENT, epub

from app.services.parser.chapter_split import ChapterBlock, split_chapters


def _html_to_text(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_epub(raw: bytes) -> list[ChapterBlock]:
    """EPUB：提取全部文档文本合并后按「第X章」切分。"""
    book = epub.read_epub(io.BytesIO(raw))
    parts: list[str] = []
    for item in book.get_items_of_type(ITEM_DOCUMENT):
        html = item.get_content().decode("utf-8", errors="replace")
        text = _html_to_text(html)
        if text:
            parts.append(text)
    return split_chapters("\n\n".join(parts))
