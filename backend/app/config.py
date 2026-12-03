import json
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

# 加载项目根目录的 .env（本地开发用）；Docker 下容器无此文件，静默跳过
try:
    from dotenv import load_dotenv

    load_dotenv(BACKEND_DIR.parent / ".env")
except ImportError:
    pass

#  LiteratureAnalyzer 现成配置（用户提供的工具），复用其 AI key 与分类规则
_LITERATURE_ANALYZER_DIR = Path(r"F:\文献共享库\91-工具与产物\LiteratureAnalyzer")


def _maybe_load_la_config() -> dict:
    try:
        cfg_path = _LITERATURE_ANALYZER_DIR / "config.json"
        if cfg_path.exists():
            with open(cfg_path, "r", encoding="utf-8") as fh:
                return json.load(fh)
    except Exception:
        pass
    return {}


class Settings:
    """运行时配置。.env 优先级最高；未填时尝试复用 LiteratureAnalyzer 现成配置。"""

    app_secret: str = os.getenv("APP_SECRET", "dev-secret-please-change")
    data_dir: str = os.getenv("DATA_DIR", str(BACKEND_DIR / "data"))
    static_dir: str = os.getenv("STATIC_DIR", str(BACKEND_DIR.parent / "frontend" / "dist"))

    # 用户的 Obsidian vault 根目录（绝对路径），所有文献实际存放处
    library_root: str = os.getenv("LIBRARY_ROOT", r"F:\文献共享库")
    keyword_map_path: str = os.getenv(
        "KEYWORD_MAP_PATH", str(_LITERATURE_ANALYZER_DIR / "keyword_map.json")
    )

    # AI 配置：环境变量 → LA config.json → 空（降级）
    _la_cfg = _maybe_load_la_config()
    ai_base_url: str = os.getenv(
        "AI_BASE_URL", (_la_cfg.get("api_endpoint") or "").rstrip("/")
    ).rstrip("/")
    ai_api_key: str = os.getenv("AI_API_KEY", _la_cfg.get("api_key", ""))
    ai_model: str = os.getenv("AI_MODEL", _la_cfg.get("model", ""))

    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "50"))
    token_expire_days: int = int(os.getenv("TOKEN_EXPIRE_DAYS", "7"))

    # 系统内部用户名，用于 vault 预索引的已有文献（非客户端上传）
    vault_username: str = os.getenv("VAULT_USERNAME", "vault")

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, "app.db")

    @property
    def la_dir(self) -> Path:
        return _LITERATURE_ANALYZER_DIR


settings = Settings()
