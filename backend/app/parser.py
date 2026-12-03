import io
import re

import docx
from pypdf import PdfReader

MAX_CONTENT_CHARS = 500_000


def _normalize(text: str) -> str:
    text = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(file_ext: str, data: bytes) -> tuple[str, int]:
    """从文件中提取纯文本，返回 (文本, 页数)。file_ext 不含点，如 pdf。"""
    if file_ext == "pdf":
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return _normalize("\n\n".join(pages))[:MAX_CONTENT_CHARS], len(reader.pages)

    if file_ext == "docx":
        document = docx.Document(io.BytesIO(data))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        return _normalize("\n".join(parts))[:MAX_CONTENT_CHARS], 0

    text = data.decode("utf-8", errors="ignore")
    if not text.strip():
        text = data.decode("gbk", errors="ignore")
    return _normalize(text)[:MAX_CONTENT_CHARS], 0
