"""遨虾(Aoxia)企业版 API 适配器（需求 4.5）。

边界：提交询盘 / 查询结果(轮询或回调) / 解析返回 / 失败重试 / 调用日志 / 配额与异常提示。
未配置凭证时走 mock：为每个供应商生成确定性的合成报价，覆盖有效/不完整/无效三种形态，
便于离线跑通报价 Agent 全流程与 50 条验收样本自测。
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from typing import Optional

from app import store
from app.config import get_settings


class AoxiaError(RuntimeError):
    pass


def _seed(supplier_id: str, item_id: str) -> int:
    h = hashlib.md5(f"{supplier_id}|{item_id}".encode("utf-8")).hexdigest()
    return int(h[:8], 16)


def _mock_quote(pid: str, supplier: dict, idx: int) -> dict:
    """确定性合成报价：按 idx 取模制造 有效/不完整/无效 三态。"""
    sid = supplier.get("supplier_id", f"S{idx}")
    item_id = supplier.get("item_id") or f"1688-{_seed(sid, pid) % 100000}"
    seed = _seed(sid, item_id)
    base = 8.0 + (seed % 1200) / 100.0           # 8.00 ~ 19.99
    kind = idx % 3
    quote = {
        "supplier_id": sid,
        "supplier_name": supplier.get("supplier_name", f"供应商{idx+1}"),
        "item_id": item_id,
        "item_status": "一致",
        "price_30": round(base * 1.15, 2),
        "price_50": round(base * 1.05, 2),
        "price_100": round(base, 2),
        "moq": 50 + (seed % 5) * 50,
        "lead_time": f"{10 + seed % 20}天",
        "package_info": "彩盒单个装",
        "repackaging_fee": round(0.3 + (seed % 50) / 100.0, 2),
        "customization": (seed % 2 == 0),
        "customization_fee": round((seed % 30) * 1.0, 2),
        "package_size": "20x15x10cm",
        "package_weight": f"{0.2 + (seed % 30) / 100.0:.2f}kg",
        "other_specifications_quotation": "",
    }
    if kind == 1:  # 不完整：缺补充字段
        for f in ("package_info", "package_size", "package_weight", "repackaging_fee"):
            quote[f] = None
    elif kind == 2:  # 无效：产品不一致 + 缺核心字段
        quote["item_status"] = "不一致"
        quote["price_30"] = None
        quote["moq"] = None
    return quote


def submit_inquiry(pid: str, product: dict, suppliers: list[dict],
                   task_id: Optional[str] = None) -> str:
    """提交询盘任务，返回 inquiry_id。"""
    s = get_settings()
    if not s.aoxia_enabled:
        inquiry_id = f"mock-inq-{_seed(pid, str(len(suppliers)))%1000000}"
        store.log_event(task_id, "interface", "遨虾提交询盘(mock)", stage="aoxia_submit",
                        data={"pid": pid, "suppliers": len(suppliers), "inquiry_id": inquiry_id})
        return inquiry_id

    url = s.aoxia_base_url.rstrip("/") + "/inquiry/submit"
    body = json.dumps({"pid": pid, "product": product, "suppliers": suppliers},
                      ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {s.aoxia_api_key}"}
    last_err: Optional[Exception] = None
    for attempt in range(s.aoxia_max_retries):
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=s.aoxia_timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                store.log_event(task_id, "interface", "遨虾提交询盘成功", stage="aoxia_submit",
                                data={"inquiry_id": data.get("inquiry_id")})
                return data["inquiry_id"]
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            last_err = exc
            store.log_event(task_id, "exception", f"遨虾提交失败(第{attempt+1}次): {exc}",
                            stage="aoxia_submit", level="error")
            time.sleep(1.0 * (attempt + 1))
    raise AoxiaError(f"遨虾提交询盘失败: {last_err}")


def fetch_result(inquiry_id: str, pid: str, suppliers: list[dict],
                 task_id: Optional[str] = None) -> list[dict]:
    """查询询盘结果（mock 直接合成；真实模式轮询直到完成或超限）。"""
    s = get_settings()
    if not s.aoxia_enabled:
        quotes = [_mock_quote(pid, sup, i) for i, sup in enumerate(suppliers)]
        store.log_event(task_id, "interface", "遨虾返回报价(mock)", stage="aoxia_fetch",
                        data={"count": len(quotes)})
        return quotes

    url = s.aoxia_base_url.rstrip("/") + f"/inquiry/result?inquiry_id={inquiry_id}"
    headers = {"Authorization": f"Bearer {s.aoxia_api_key}"}
    for poll in range(s.aoxia_poll_max):
        try:
            req = urllib.request.Request(url, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=s.aoxia_timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("status") == "done":
                store.log_event(task_id, "interface", "遨虾结果就绪", stage="aoxia_fetch",
                                data={"count": len(data.get("quotes", []))})
                return data.get("quotes", [])
            if data.get("status") == "quota_exceeded":
                store.log_event(task_id, "exception", "遨虾配额超限", stage="aoxia_fetch",
                                level="error")
                raise AoxiaError("遨虾 API 配额超限")
        except (urllib.error.URLError, json.JSONDecodeError) as exc:
            store.log_event(task_id, "exception", f"遨虾查询异常(第{poll+1}次): {exc}",
                            stage="aoxia_fetch", level="warn")
        time.sleep(s.aoxia_poll_interval_s)
    raise AoxiaError("遨虾结果轮询超时")
