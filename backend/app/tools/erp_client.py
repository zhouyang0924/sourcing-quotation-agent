"""ERP 回写适配器（需求 2.1「将结果回写 ERP」/ 6.1 API 接口）。

未配置 ERP_BASE_URL 时走 mock（仅记录日志并返回成功），便于联调前自测；
配置后通过 HTTP 回写真实 ERP，带失败重试与调用日志（需求 7.1 回写成功率/异常日志）。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Optional

from app import store
from app.config import get_settings


def writeback(task_id: str, task_type: str, result: dict) -> dict:
    """把结构化结果回写 ERP。返回 {ok, mode, status}。"""
    s = get_settings()
    if not s.erp_enabled:
        store.log_event(task_id, "interface", "ERP 回写(mock)", stage="erp_writeback",
                        data={"task_type": task_type})
        return {"ok": True, "mode": "mock", "status": "written"}

    url = s.erp_base_url.rstrip("/") + "/tasks/result"
    body = json.dumps({"task_id": task_id, "task_type": task_type, "result": result},
                      ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if s.erp_api_key:
        headers["Authorization"] = f"Bearer {s.erp_api_key}"

    last_err: Optional[Exception] = None
    for attempt in range(s.erp_max_retries):
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=s.erp_timeout_s) as resp:
                store.log_event(task_id, "interface", "ERP 回写成功", stage="erp_writeback",
                                data={"http_status": resp.status})
                return {"ok": True, "mode": "real", "status": resp.status}
        except urllib.error.URLError as exc:
            last_err = exc
            store.log_event(task_id, "exception", f"ERP 回写失败(第{attempt+1}次): {exc}",
                            stage="erp_writeback", level="error")
            time.sleep(1.0 * (attempt + 1))
    return {"ok": False, "mode": "real", "status": "failed", "error": str(last_err)}
