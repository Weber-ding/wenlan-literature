import json
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from .ai import CATEGORIES, analyze_document
from .config import settings
from .db import db, now_iso
from .parser import extract_text
from .security import get_current_user

router = APIRouter(prefix="/api/documents", tags=["documents"])
meta_router = APIRouter(prefix="/api", tags=["meta"])

ALLOWED_EXTS = {"pdf", "docx", "txt", "md"}
LIST_FIELDS = (
    "id, title, original_name, stored_path, file_ext, category, summary, keywords, page_count, "
    "size_bytes, uploader_name, analyzed_by_ai, created_at"
)


def _serialize(row, include_content: bool = False) -> dict:
    data = {key: row[key] for key in row.keys() if key != "stored_path"}
    try:
        data["keywords"] = json.loads(data.get("keywords") or "[]")
    except Exception:
        data["keywords"] = []
    data["is_ai"] = bool(data.pop("analyzed_by_ai", 0))
    if not include_content:
        data.pop("content", None)
    return data


def _generate_md(title: str, category: str, summary: str, keywords: list[str], body_path: str) -> str:
    """生成 LA 风格的 Obsidian md 笔记内容。"""
    safe_title = title.replace('"', '\\"')
    tags_block = "\n".join(f"  - {kw}" for kw in keywords) if keywords else "  - 文献笔记"
    related_block = "\n".join(
        f"  - \"[[{subdir}/_Index|{subdir}]]\"" for subdir in ["00-待分类", category]
    )
    # 简化版 frontmatter，保留 title / tags / category / status，related 指向目录索引
    return f"""---
title: "{safe_title}"
tags:
{tags_block}
category: "{category}"
status: seedling
related:
{related_block}
---
# {title}

[📎原文]({body_path})

## 摘要

{summary}

## 关键词

{', '.join(keywords) if keywords else ''}

## 主要内容

待补充。
"""


def _choose_category_dir(base_root: Path, category: str) -> Path:
    """若 vault 中实际存在该主题目录，则用之；否则回退到 00-待分类。"""
    target = base_root / category
    if target.exists() and target.is_dir():
        return target
    fallback = base_root / "00-待分类"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


@router.post("", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(""),
    user: dict = Depends(get_current_user),
):
    ext = Path(file.filename or "").suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail="仅支持 PDF / DOCX / TXT / MD 格式的文献")

    data = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if not data:
        raise HTTPException(status_code=400, detail="文件内容为空")
    if len(data) > max_bytes:
        raise HTTPException(status_code=400, detail=f"文件大小不能超过 {settings.max_upload_mb} MB")

    try:
        text, page_count = await run_in_threadpool(extract_text, ext, data)
    except Exception:
        raise HTTPException(status_code=400, detail="文件解析失败，请确认文件未损坏")

    if not text.strip():
        raise HTTPException(status_code=400, detail="未能提取到文字内容，扫描版 PDF 暂不支持")

    default_title = title.strip() or Path(file.filename).stem
    result = await analyze_document(default_title, text)
    final_title = (title.strip() or result["title"] or default_title)[:200]

    vault_root = Path(settings.library_root)
    target_dir = _choose_category_dir(vault_root, result["category"])
    stem = Path(file.filename).stem
    safe_ext = ext

    # 1) 优先写 vault 主题目录；若因权限（sandbox / 只读）失败，降级到 data/uploads/
    stored_path = None
    vault_md_path = None
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        stored_path = target_dir / f"{stem}.{safe_ext}"
        if stored_path.exists():
            stored_path = target_dir / f"{stem}_{uuid.uuid4().hex[:6]}.{safe_ext}"
        stored_path.write_bytes(data)
        vault_md_path = stored_path.with_suffix(".md")
    except PermissionError:
        upload_dir = Path(settings.data_dir) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_path = upload_dir / f"{uuid.uuid4().hex}_{stem}.{safe_ext}"
        stored_path.write_bytes(data)
        vault_md_path = None  # 降级时不写 md 到 vault

    # 生成配套 md（LA 风格），仅当成功写入 vault 时生成；降级时跳过
    if vault_md_path is not None:
        md_content = _generate_md(
            title=final_title,
            category=result["category"],
            summary=result["summary"],
            keywords=result["keywords"],
            body_path=stored_path.name,
        )
        try:
            vault_md_path.write_text(md_content, encoding="utf-8")
        except PermissionError:
            pass  # md 写入失败不阻断主流程

    with db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO documents (
                title, original_name, stored_path, file_ext, category, summary, keywords,
                content, page_count, size_bytes, uploader_id, uploader_name, analyzed_by_ai, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                final_title,
                file.filename,
                str(stored_path),
                ext,
                result["category"],
                result["summary"],
                json.dumps(result["keywords"], ensure_ascii=False),
                text,
                page_count,
                len(data),
                user["id"],
                user["username"],
                1 if result["is_ai"] else 0,
                now_iso(),
            ),
        )
        doc_id = cursor.lastrowid

    with db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()

    return _serialize(row)


@router.get("")
def list_documents(
    category: str = "",
    q: str = "",
    limit: int = 120,
    user: dict = Depends(get_current_user),
):
    sql = f"SELECT {LIST_FIELDS} FROM documents"
    conditions = []
    params: list = []
    if category:
        conditions.append("category = ?")
        params.append(category)
    if q.strip():
        like = f"%{q.strip()}%"
        conditions.append("(title LIKE ? OR summary LIKE ? OR keywords LIKE ?)")
        params.extend([like, like, like])
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY datetime(created_at) DESC LIMIT ?"
    params.append(max(1, min(limit, 5000)))

    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"items": [_serialize(row) for row in rows]}


@router.get("/{doc_id}")
def get_document(doc_id: int, user: dict = Depends(get_current_user)):
    with db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="文献不存在")
    return _serialize(row, include_content=True)


@router.get("/{doc_id}/file")
def download_document(doc_id: int, user: dict = Depends(get_current_user)):
    with db() as conn:
        row = conn.execute(
            "SELECT stored_path, original_name FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
    if row is None or not os.path.exists(row["stored_path"]):
        raise HTTPException(status_code=404, detail="原文文件不存在")
    return FileResponse(
        row["stored_path"], filename=row["original_name"], content_disposition_type="attachment"
    )


@router.delete("/{doc_id}")
def delete_document(doc_id: int, user: dict = Depends(get_current_user)):
    """删除区分两类：
    1. 客户端自己上传的：同时删数据库 + 物理文件 + 配套 md。
    2. vault 预索引的已有文献：只从数据库移除索引，不动 vault 里的物理文件。
    """
    with db() as conn:
        row = conn.execute(
            "SELECT uploader_id, uploader_name, stored_path FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="文献不存在")

        is_vault_doc = row["uploader_name"] == settings.vault_username

        if not is_vault_doc and row["uploader_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="只能删除自己上传的文献")

        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    # 只有客户端上传的才删物理文件（含配套 md）
    if not is_vault_doc:
        try:
            path = Path(row["stored_path"])
            if path.exists():
                path.unlink()
            md_path = path.with_suffix(".md")
            if md_path.exists():
                md_path.unlink()
        except OSError:
            pass

    return {"ok": True, "is_vault_doc": is_vault_doc}


@meta_router.get("/stats")
def stats(user: dict = Depends(get_current_user)):
    with db() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM documents").fetchone()["c"]
        category_count = conn.execute(
            "SELECT COUNT(DISTINCT category) AS c FROM documents"
        ).fetchone()["c"]
        recent = conn.execute(
            "SELECT COUNT(*) AS c FROM documents WHERE datetime(created_at) >= datetime('now', '-7 days')"
        ).fetchone()["c"]
    return {"total": total, "category_count": category_count, "recent_7d": recent}


@meta_router.get("/categories")
def categories(user: dict = Depends(get_current_user)):
    with db() as conn:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS count FROM documents GROUP BY category"
        ).fetchall()
    counts = {row["category"]: row["count"] for row in rows}
    items = [{"name": name, "count": counts.get(name, 0)} for name in CATEGORIES]
    # 加上数据库里有但 CATEGORIES 没覆盖的（兼容未来新增目录）
    for name, count in counts.items():
        if name not in CATEGORIES and count > 0:
            items.append({"name": name, "count": count})
    return {"items": [item for item in items if item["count"] > 0]}
