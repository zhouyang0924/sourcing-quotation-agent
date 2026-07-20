"""集中配置（零依赖：仅用标准库读取环境变量 + .env）。

需求 6.2 要求「模型可配置、后续可切换；Prompt/Rules 可维护；敏感字段可脱敏」。
本模块把 LLM / 遨虾(Aoxia) / ERP / 数据库 / 脱敏 / 重试等运行参数集中收口，
全部支持通过环境变量或项目根 .env 覆盖，**不写死在业务代码里**。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

# backend/ 目录（app 的上一层），作为存储相对路径的锚点。
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _BACKEND_ROOT.parent


def _load_dotenv() -> None:
    """极简 .env 解析：把 KEY=VALUE 注入 os.environ（已存在的不覆盖）。

    避免引入 python-dotenv 依赖；找不到 .env 直接跳过。
    """
    for candidate in (_PROJECT_ROOT / ".env", _BACKEND_ROOT / ".env"):
        if not candidate.exists():
            continue
        for raw in candidate.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            os.environ.setdefault(key, val)


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, str(default)))
    except (TypeError, ValueError):
        return default


def _anchor(path_str: str) -> str:
    p = Path(path_str)
    return str(p if p.is_absolute() else (_PROJECT_ROOT / p).resolve())


@dataclass
class Settings:
    # —— 大模型（OpenAI 兼容；默认 DeepSeek，可切换 base_url/model）——
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"
    llm_timeout_s: float = 120.0
    llm_max_retries: int = 3
    llm_temperature: float = 0.2
    # 没有 key 时是否允许 mock 兜底（离线确定性规则）。生产应置 false 强制真模型。
    allow_mock_llm: bool = True

    # —— 遨虾企业版 API（报价 Agent 用）——
    aoxia_api_key: str = ""
    aoxia_base_url: str = ""
    aoxia_timeout_s: float = 30.0
    aoxia_max_retries: int = 3
    aoxia_poll_interval_s: float = 2.0
    aoxia_poll_max: int = 30

    # —— 公司 ERP 回写 API ——
    erp_base_url: str = ""
    erp_api_key: str = ""
    erp_timeout_s: float = 30.0
    erp_max_retries: int = 3

    # —— 存储 ——
    data_dir: str = "./data"
    db_path: str = "./data/sourcing.db"

    # —— 服务自身鉴权（可选）：设置后所有 /api/* 请求须携带 X-API-Key ——
    service_api_key: str = ""

    # —— 脱敏：发送给模型前需脱敏的字段（需求 6.2）——
    mask_fields: tuple[str, ...] = ("competitor_link", "supplier_name", "supplier_id")

    def ensure_dirs(self) -> None:
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def aoxia_enabled(self) -> bool:
        return bool(self.aoxia_api_key and self.aoxia_base_url)

    @property
    def erp_enabled(self) -> bool:
        return bool(self.erp_base_url)


@lru_cache
def get_settings() -> Settings:
    _load_dotenv()
    s = Settings(
        llm_api_key=_env("LLM_API_KEY") or _env("DEEPSEEK_API_KEY") or _env("OPENAI_API_KEY"),
        llm_base_url=_env("LLM_BASE_URL", "https://api.deepseek.com"),
        llm_model=_env("LLM_MODEL", "deepseek-chat"),
        llm_max_retries=_env_int("LLM_MAX_RETRIES", 3),
        allow_mock_llm=_env("ALLOW_MOCK_LLM", "true").lower() != "false",
        aoxia_api_key=_env("AOXIA_API_KEY"),
        aoxia_base_url=_env("AOXIA_BASE_URL"),
        aoxia_max_retries=_env_int("AOXIA_MAX_RETRIES", 3),
        erp_base_url=_env("ERP_BASE_URL"),
        erp_api_key=_env("ERP_API_KEY"),
        data_dir=_anchor(_env("DATA_DIR", "./data")),
        db_path=_anchor(_env("DB_PATH", "./data/sourcing.db")),
        service_api_key=_env("SERVICE_API_KEY"),
    )
    s.ensure_dirs()
    return s
