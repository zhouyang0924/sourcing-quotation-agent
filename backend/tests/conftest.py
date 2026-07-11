"""测试夹具：临时隔离 DB + 强制 mock 模式（零依赖，无需 API Key）。"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# 让 `import app...` 可用（backend/ 加入路径）。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 在任何 app 导入前设置环境：临时库 + 强制 mock。
_TMP = tempfile.mkdtemp(prefix="psa_test_")
os.environ["DATA_DIR"] = _TMP
os.environ["DB_PATH"] = str(Path(_TMP) / "test.db")
os.environ["ALLOW_MOCK_LLM"] = "true"
for k in ("LLM_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY",
          "AOXIA_API_KEY", "AOXIA_BASE_URL", "ERP_BASE_URL"):
    os.environ.pop(k, None)

import pytest  # noqa: E402

from app import store  # noqa: E402

_TABLES = ("tasks", "logs", "llm_calls", "products", "memory_cases", "manual_edits")


@pytest.fixture(autouse=True)
def fresh_db():
    store.init_db()
    with store._conn() as c:
        for t in _TABLES:
            c.execute(f"DELETE FROM {t}")
    yield
