import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api_auth import router as auth_router
from .api_docs import meta_router
from .api_docs import router as documents_router
from .api_search import router as search_router
from .config import settings
from .db import init_db
from .scanner import index_vault

app = FastAPI(title="文澜 · 云端文献共享平台", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# vault 索引状态全局变量
_index_status: dict = {"running": False, "last": None, "thread": None}


def _run_index_async() -> None:
    _index_status["running"] = True
    try:
        summary = index_vault()
        _index_status["last"] = summary
        print(
            f"[vault-done] scanned={summary.get('scanned', 0)} added={summary.get('added', 0)} "
            f"skipped={summary.get('skipped', 0)}"
            + (f" error={summary['error']}" if summary.get("error") else "")
        )
    except Exception as exc:
        _index_status["last"] = {"error": str(exc)}
        print(f"[vault-error] {exc}")
    finally:
        _index_status["running"] = False


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    # 后台线程做 vault 索引，不阻塞服务启动；PDF 解析量大会花几分钟
    thread = threading.Thread(target=_run_index_async, daemon=True)
    _index_status["thread"] = thread
    thread.start()
    print(f"[vault] 后台索引已启动，root={settings.library_root!r}")


@app.get("/api/health")
def health():
    return {"status": "ok", "vault_indexing": _index_status["running"], "vault_root": settings.library_root}


@app.get("/api/vault/status")
def vault_status():
    """查询 vault 索引状态（UI 可轮询显示进度）。"""
    return {
        "running": _index_status["running"],
        "last": _index_status["last"],
        "vault_root": settings.library_root,
        "la_configured": bool(settings.ai_base_url and settings.ai_api_key and settings.ai_model),
    }


@app.post("/api/vault/reindex")
def vault_reindex():
    """手动触发 vault 重新索引（清空 vault 系统用户的旧数据再重建）。"""
    from .db import db

    if _index_status["running"]:
        return {"ok": False, "message": "索引正在进行中"}
    with db() as conn:
        conn.execute("DELETE FROM documents WHERE uploader_name = ?", (settings.vault_username,))
    thread = threading.Thread(target=_run_index_async, daemon=True)
    _index_status["thread"] = thread
    thread.start()
    return {"ok": True, "message": "vault 索引已触发，后台运行中"}


app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(meta_router)

static_dir = Path(settings.static_dir)
if static_dir.exists():
    assets_dir = static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="接口不存在")
        root = static_dir.resolve()
        candidate = (static_dir / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(root)):
            return FileResponse(candidate)
        index = static_dir / "index.html"
        if index.exists():
            return FileResponse(index)
        return JSONResponse({"detail": "前端尚未构建，请先在 frontend 目录执行 npm run build"}, status_code=404)
