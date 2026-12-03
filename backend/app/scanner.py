"""启动时扫描 Obsidian vault，把已有 PDF / md 索引进 SQLite。"""

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .db import db, now_iso
from .parser import extract_text
from .security import hash_password

# 扫描 vault 时跳过的目录
_SKIP_DIRS = {
    ".obsidian", ".claudian", ".workbuddy", ".trash",
    "91-工具与产物", "00-MOC", "00-概念", "00-知识拓展",
}
_ALLOWED_EXTS = {"pdf", "docx", "txt", "md"}

# 每 N 条 commit 一次，避免 SQLite 写锁长时间阻塞其他请求
_COMMIT_EVERY = 20


def _parse_frontmatter(md_text: str) -> tuple[dict, str]:
    """解析 Obsidian 风格 YAML frontmatter，返回 (metadata, body)。"""
    if not md_text.startswith("---"):
        return {}, md_text
    end = md_text.find("\n---", 3)
    if end == -1:
        return {}, md_text
    raw = md_text[3:end].strip()
    body = md_text[end + 4 :]
    metadata: dict = {}
    current_key = None
    for line in raw.splitlines():
        stripped = line.rstrip()
        if not stripped:
            continue
        if stripped.startswith("- ") and current_key:
            items = metadata.setdefault(current_key, [])
            value = stripped[2:].strip().strip('"').strip("'")
            if value:
                items.append(value)
        elif ":" in stripped:
            key, _, value = stripped.partition(":")
            current_key = key.strip()
            value = value.strip().strip('"').strip("'")
            if value:
                metadata[current_key] = value
    return metadata, body


def _extract_title_from_md(md_text: str, fallback: str) -> str:
    meta, body = _parse_frontmatter(md_text)
    if meta.get("title"):
        return str(meta["title"]).strip().strip('"').strip("'")
    m = re.search(r"^#\s+(.+)$", body, flags=re.MULTILINE)
    if m:
        return m.group(1).strip()
    return fallback


def _scan_subdir(root: Path) -> list[dict]:
    if not root.exists():
        return []
    records = []
    for sub in sorted(root.iterdir()):
        if not sub.is_dir() or sub.name in _SKIP_DIRS:
            continue
        if not re.match(r"^\d{2}-", sub.name):
            continue
        category = sub.name
        for file in sorted(sub.iterdir()):
            if not file.is_file() or file.name.startswith("."):
                continue
            ext = file.suffix.lower().lstrip(".")
            if ext not in _ALLOWED_EXTS:
                continue
            records.append(_make_rec(file, category))
    for file in sorted(root.iterdir()):
        if not file.is_file() or file.name.startswith("."):
            continue
        ext = file.suffix.lower().lstrip(".")
        if ext not in _ALLOWED_EXTS:
            continue
        records.append(_make_rec(file, "00-待分类"))
    return records


def _make_rec(file: Path, category: str) -> dict:
    return {
        "path": str(file),
        "name": file.name,
        "ext": file.suffix.lower().lstrip("."),
        "size": file.stat().st_size,
        "mtime": datetime.fromtimestamp(file.stat().st_mtime, tz=timezone.utc).isoformat(
            timespec="seconds"
        ),
        "category": category,
    }


def _ensure_vault_user(conn) -> int:
    existing = conn.execute(
        "SELECT id FROM users WHERE username = ?", (settings.vault_username,)
    ).fetchone()
    if existing:
        return existing["id"]
    conn.execute(
        "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
        (settings.vault_username, hash_password("system-vault"), now_iso()),
    )
    row = conn.execute(
        "SELECT id FROM users WHERE username = ?", (settings.vault_username,)
    ).fetchone()
    return row["id"] if row else 0


def _extract_summary_and_keywords(rec: dict) -> tuple[str, list[str], str]:
    """返回 (summary, keywords, content_for_search)。
    md 笔记：用 frontmatter tags + body 摘要 + 正文（让检索能命中结构化内容）。
    PDF 等二进制：只取前 220 字摘要，不存全文（避免撑库；vault 已有同名 md 笔记覆盖）。
    """
    path = Path(rec["path"])
    try:
        data = path.read_bytes()
    except OSError:
        return "", [], ""
    if len(data) > 20 * 1024 * 1024:
        return "", [], ""
    try:
        text, page_count = extract_text(rec["ext"], data)
    except Exception:
        return "", [], ""
    if not text.strip():
        return "", [], ""

    summary = ""
    keywords = []
    content = ""
    if rec["ext"] == "md":
        meta, body = _parse_frontmatter(text)
        tags = meta.get("tags", [])
        if isinstance(tags, list):
            keywords = [str(t).replace("#", "") for t in tags if str(t) != rec["category"]][:6]
        clean_body = re.sub(r"!\[.*?\]\(.*?\)", "", body, flags=re.DOTALL)
        clean_body = re.sub(r"#{1,6}\s+", "", clean_body)
        summary = clean_body[:220].strip()
        content = clean_body[:80000]  # md 正文存前 80K 用于检索
    else:
        summary = re.sub(r"\s+", " ", text).strip()[:220]

    title = Path(rec["name"]).stem
    if rec["ext"] == "md":
        title = _extract_title_from_md(text, title)
    summary = summary.replace("\x00", "").strip() or title

    return summary, keywords, content


def index_vault() -> dict:
    """扫描 vault 并索引进 SQLite。返回 {added, skipped, scanned} 统计。
    每条文献用独立短连接 INSERT，彻底释放 WAL 写锁，不阻塞并发读写。
    """
    root = Path(settings.library_root)
    if not root.exists():
        return {"added": 0, "skipped": 0, "scanned": 0, "error": f"vault 路径不存在：{settings.library_root}"}

    records = _scan_subdir(root)
    added = 0
    skipped = 0

    # 1) 先在单独连接里建 vault 系统用户
    with db() as conn:
        vault_user_id = _ensure_vault_user(conn)

    # 2) 单独连接里拉出现有 stored_path 集合
    with db() as conn:
        existing = {
            row["stored_path"]
            for row in conn.execute(
                "SELECT stored_path FROM documents WHERE uploader_name = ?",
                (settings.vault_username,),
            ).fetchall()
        }

    insert_sql = """
        INSERT INTO documents (
            title, original_name, stored_path, file_ext, category, summary, keywords,
            content, page_count, size_bytes, uploader_id, uploader_name, analyzed_by_ai, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    for rec in records:
        if rec["path"] in existing:
            skipped += 1
            continue

        path = Path(rec["path"])
        if not path.exists() or path.stat().st_size > 20 * 1024 * 1024:
            skipped += 1
            continue

        summary, keywords, content = _extract_summary_and_keywords(rec)
        if not summary:
            skipped += 1
            continue

        # 每条文献一个独立短连接 INSERT，commit 后立刻释放 WAL 写锁
        with db() as conn:
            try:
                conn.execute(
                    insert_sql,
                    (
                        Path(rec["name"]).stem[:200],
                        rec["name"],
                        rec["path"],
                        rec["ext"],
                        rec["category"],
                        summary[:600],
                        json_list(keywords),
                        content,
                        0,
                        rec["size"],
                        vault_user_id,
                        settings.vault_username,
                        0,
                        rec["mtime"],
                    ),
                )
            except Exception:
                skipped += 1
                continue
        added += 1

    return {"added": added, "skipped": skipped, "scanned": len(records)}


def json_list(items) -> str:
    import json as _json

    return _json.dumps(list(items), ensure_ascii=False)
