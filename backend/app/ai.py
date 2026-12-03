import json
import os
import re
from functools import lru_cache

import httpx
import jieba.analyse

from .config import settings

# 从 LiteratureAnalyzer 加载分类关键词映射；失败时用空映射，分类逻辑自动降级
_UNCATEGORIZED = "00-待分类"


@lru_cache(maxsize=1)
def _load_keyword_map() -> dict[str, list[str]]:
    path = settings.keyword_map_path
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                return {str(k): [str(w) for w in v] for k, v in data.items()}
        except Exception:
            pass
    return {}


def _all_categories() -> list[str]:
    """返回所有可用的分类名（主题目录），用于 UI 下拉和兜底。"""
    map_ = _load_keyword_map()
    ordered = list(map_.keys())
    ordered.append(_UNCATEGORIZED)
    return ordered


CATEGORIES = _all_categories()


def keyword_match_categories(title: str, text: str, top_k: int = 1) -> list[tuple[str, int]]:
    """基于 LiteratureAnalyzer 关键词映射给文献打分。返回 [(category, score), ...] 按分数降序。"""
    map_ = _load_keyword_map()
    if not map_:
        return []

    haystack = f"{title}\n{text[:8000]}"
    haystack_lower = haystack.lower()
    scores: dict[str, int] = {}
    for category, keywords in map_.items():
        score = 0
        for keyword in keywords:
            if not keyword:
                continue
            count = haystack_lower.count(keyword.lower())
            if count > 0:
                score += count
        if score > 0:
            scores[category] = score

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return ranked[:top_k]


def guess_category(title: str, text: str) -> str:
    """优先 LiteratureAnalyzer 关键词匹配；分数为 0 时归待分类。"""
    ranked = keyword_match_categories(title, text, top_k=1)
    if ranked and ranked[0][1] > 0:
        return ranked[0][0]
    return _UNCATEGORIZED


# ---------------- AI 调用（仅作摘要提炼 / 检索汇总；分类已由规则接管） ----------------

_ANALYZE_SYSTEM = """你是严谨的文献管理助手。请阅读文献内容并完成两件事：
1. 用 120-180 字概括文献的核心研究问题、研究方法与主要结论
2. 提取 3-6 个可以代表文献内容的关键词
只输出严格 JSON，不要输出解释或 Markdown 代码块：
{{"title": "规范化的文献标题", "summary": "中文摘要", "keywords": ["关键词1", "关键词2"]}}"""

_SEARCH_SYSTEM = """你是文献检索助手。根据用户的检索词和命中的文献片段，输出一段结构化的中文结论（250 字以内）：
1. 先给出核心结论
2. 归纳主要方法或观点，并用 [编号] 标注观点来源
3. 如有分歧或研究空白，简要指出
只能依据给定材料作答，不要编造文献中不存在的信息。"""


def ai_enabled() -> bool:
    return bool(settings.ai_base_url and settings.ai_api_key and settings.ai_model)


def _load_json(raw: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("模型未返回 JSON")
    return json.loads(text[start : end + 1])


async def _chat(messages: list[dict], max_tokens: int = 900, temperature: float = 0.2) -> str:
    payload = {
        "model": settings.ai_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(
            f"{settings.ai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {settings.ai_api_key}"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        return (data["choices"][0]["message"].get("content") or "").strip()


def _fallback_summary(text: str) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    return clean[:220] + ("…" if len(clean) > 220 else "")


def _extract_keywords(text: str) -> list[str]:
    try:
        words = jieba.analyse.extract_tags(text[:20000], topK=8)
        return [word for word in words if len(word) > 1][:6]
    except Exception:
        return []


def _clean_keywords(value) -> list[str]:
    if isinstance(value, str):
        value = re.split(r"[,，;；\s]+", value)
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        word = str(item).strip().strip("#")
        if word and len(word) <= 30 and word not in result:
            result.append(word)
    return result[:6]


async def analyze_document(title: str, text: str) -> dict:
    """提炼文献摘要 + 关键词，再用 LiteratureAnalyzer 规则定分类。"""
    category = guess_category(title, text)

    if ai_enabled():
        try:
            raw = await _chat(
                [
                    {"role": "system", "content": _ANALYZE_SYSTEM},
                    {"role": "user", "content": f"文献标题：{title}\n\n正文节选：\n{text[:8000]}"},
                ],
                max_tokens=800,
            )
            data = _load_json(raw)
            summary = str(data.get("summary", "")).strip() or _fallback_summary(text)
            keywords = _clean_keywords(data.get("keywords"))
            if not keywords:
                keywords = _extract_keywords(text)
            final_title = str(data.get("title", "")).strip() or title
            return {
                "title": final_title[:200],
                "category": category,
                "summary": summary[:600],
                "keywords": keywords,
                "is_ai": True,
            }
        except Exception:
            pass

    return {
        "title": title[:200],
        "category": category,
        "summary": _fallback_summary(text),
        "keywords": _extract_keywords(text),
        "is_ai": False,
    }


async def summarize_search(query: str, docs: list[dict]) -> dict:
    """基于检索命中的文献生成 AI 结论；不可用时降级为摘要汇总。"""
    if not docs:
        return {"text": f"未检索到与“{query}”相关的文献。", "is_ai": False}

    if ai_enabled():
        try:
            context = "\n\n".join(
                f"[{index + 1}] 标题：{doc['title']}（{doc['category']}）\n"
                f"摘要：{doc['summary']}\n片段：{doc['excerpt']}"
                for index, doc in enumerate(docs[:6])
            )
            raw = await _chat(
                [
                    {"role": "system", "content": _SEARCH_SYSTEM},
                    {"role": "user", "content": f"检索词：{query}\n\n命中文献：\n{context}"},
                ],
                max_tokens=700,
            )
            if raw:
                return {"text": raw, "is_ai": True}
        except Exception:
            pass

    prefix = (
        "AI 服务暂不可用，以下为命中的文献摘要汇总："
        if ai_enabled()
        else "当前未配置 AI 大模型，以下为命中的文献摘要汇总："
    )
    lines = [prefix]
    for index, doc in enumerate(docs[:5], start=1):
        summary = doc.get("summary") or doc.get("excerpt") or ""
        lines.append(f"{index}. 《{doc['title']}》：{summary[:140]}")
    return {"text": "\n".join(lines), "is_ai": False}
