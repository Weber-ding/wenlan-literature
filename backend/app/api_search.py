import re

from fastapi import APIRouter, Depends, HTTPException

from .ai import ai_enabled, summarize_search
from .db import db
from .security import get_current_user

router = APIRouter(prefix="/api/search", tags=["search"])


def _excerpt(content: str, summary: str, query: str) -> str:
    compact = re.sub(r"\s+", " ", content or "").strip()
    index = compact.lower().find(query.lower())
    if index == -1:
        return summary or compact[:180]
    start = max(0, index - 90)
    end = min(len(compact), index + len(query) + 150)
    snippet = compact[start:end]
    return ("…" if start > 0 else "") + snippet + ("…" if end < len(compact) else "")


def _score(query: str, row) -> int:
    q = query.lower()
    title = (row["title"] or "").lower()
    summary = (row["summary"] or "").lower()
    keywords = (row["keywords"] or "").lower()
    content = (row["content"] or "").lower()
    return (
        title.count(q) * 6
        + keywords.count(q) * 4
        + summary.count(q) * 3
        + min(content.count(q), 20)
    )


@router.get("")
async def search(
    q: str,
    category: str = "",
    user: dict = Depends(get_current_user),
):
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="请输入检索关键词")

    like = f"%{query}%"
    sql = """
        SELECT id, title, category, summary, keywords, content, uploader_name,
               created_at, size_bytes, file_ext, page_count
        FROM documents
        WHERE (title LIKE ? OR summary LIKE ? OR keywords LIKE ? OR content LIKE ?)
    """
    params: list = [like, like, like, like]
    if category:
        sql += " AND category = ?"
        params.append(category)
    sql += " LIMIT 150"

    with db() as conn:
        rows = conn.execute(sql, params).fetchall()

    results = []
    for row in rows:
        results.append(
            {
                "id": row["id"],
                "title": row["title"],
                "category": row["category"],
                "summary": row["summary"],
                "excerpt": _excerpt(row["content"], row["summary"], query),
                "uploader_name": row["uploader_name"],
                "created_at": row["created_at"],
                "size_bytes": row["size_bytes"],
                "file_ext": row["file_ext"],
                "page_count": row["page_count"],
                "score": _score(query, row),
            }
        )

    results.sort(key=lambda item: item["score"], reverse=True)
    top_results = results[:8]

    summary = await summarize_search(query, top_results)

    return {
        "query": query,
        "total": len(results),
        "ai_enabled": ai_enabled(),
        "ai_summary": summary["text"],
        "ai_summary_is_ai": summary["is_ai"],
        "results": top_results,
    }
