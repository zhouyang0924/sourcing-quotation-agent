"""API 层测试：同步/异步/批量接收、重试、人工修改、统计、鉴权、规则/产品库查询。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import store
from app.api.main import app
from app.config import get_settings

SELECTION_PAYLOAD = {"Mpid": "MP-API", "product_title_en": "Aluminum Desk Organizer Tray",
                     "category": "Office", "price": 22.0, "marketplace": "Amazon US"}
QUOTATION_PAYLOAD = {"pid": "P-API",
                     "supplier_list": [{"supplier_id": "S1"}, {"supplier_id": "S2"}]}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health_and_root(client):
    assert client.get("/").status_code == 200
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert "selection" in body["agents"] and "quotation" in body["agents"]
    assert body["auth_enabled"] is False


def test_sync_task_flow(client):
    res = client.post("/api/tasks", json=SELECTION_PAYLOAD).json()
    assert res["status"] == "done"
    tid = res["task_id"]
    assert client.get(f"/api/tasks/{tid}").json()["status"] == "done"
    assert client.get(f"/api/tasks/{tid}/logs").json()["logs"]
    calls = client.get(f"/api/tasks/{tid}/llm-calls").json()["llm_calls"]
    assert calls and calls[0]["agent"] == "selection_agent"


def test_async_task_accepted_then_done(client):
    res = client.post("/api/tasks?mode=async", json=SELECTION_PAYLOAD).json()
    assert res["status"] == "accepted"
    # TestClient 在响应返回前执行 BackgroundTasks，此时任务应已完成。
    task = client.get(f"/api/tasks/{res['task_id']}").json()
    assert task["status"] == "done"
    assert task["result"]["Product Development Recommendation"]


def test_batch_tasks(client):
    res = client.post("/api/tasks/batch",
                      json=[SELECTION_PAYLOAD, QUOTATION_PAYLOAD]).json()
    assert res["accepted"] == 2
    types = {t["task_type"] for t in res["tasks"]}
    assert types == {"selection", "quotation"}
    for t in res["tasks"]:
        assert client.get(f"/api/tasks/{t['task_id']}").json()["status"] == "done"


def test_batch_empty_rejected(client):
    assert client.post("/api/tasks/batch", json=[]).status_code == 422


def test_list_tasks_filter_and_pagination(client):
    client.post("/api/tasks", json=SELECTION_PAYLOAD)
    client.post("/api/tasks", json=QUOTATION_PAYLOAD)
    client.post("/api/tasks", json={"unknown": True})   # -> failed
    all_tasks = client.get("/api/tasks").json()
    assert all_tasks["total"] == 3
    sel = client.get("/api/tasks?task_type=selection").json()
    assert sel["total"] == 1 and sel["tasks"][0]["task_type"] == "selection"
    failed = client.get("/api/tasks?status=failed").json()
    assert failed["total"] == 1
    page = client.get("/api/tasks?limit=1&offset=1").json()
    assert page["total"] == 3 and len(page["tasks"]) == 1


def test_retry_failed_task(client):
    res = client.post("/api/tasks", json={"nothing": "recognizable"}).json()
    assert res["status"] == "failed"
    tid = res["task_id"]
    # 无法识别的任务重试仍失败，但接口本身可用（复用原 payload）。
    retry = client.post(f"/api/tasks/{tid}/retry").json()
    assert retry["task_id"] == tid and retry["status"] == "failed"
    # done 状态不可重试。
    ok = client.post("/api/tasks", json=SELECTION_PAYLOAD).json()
    assert client.post(f"/api/tasks/{ok['task_id']}/retry").status_code == 409
    assert client.post("/api/tasks/no-such/retry").status_code == 404


def test_retry_recovers_after_transient_failure(client, monkeypatch):
    """模拟 Agent 瞬时异常 → failed，重试后成功 done。"""
    from app.agents.selection_agent import SelectionAgent
    original = SelectionAgent.run

    def boom(self, task_id, payload):
        raise RuntimeError("瞬时故障")

    monkeypatch.setattr(SelectionAgent, "run", boom)
    res = client.post("/api/tasks", json=SELECTION_PAYLOAD).json()
    assert res["status"] == "failed"
    monkeypatch.setattr(SelectionAgent, "run", original)
    retry = client.post(f"/api/tasks/{res['task_id']}/retry").json()
    assert retry["status"] == "done"
    assert retry["result"]["Product Development Recommendation"]


def test_manual_edit_with_audit(client):
    res = client.post("/api/tasks", json=SELECTION_PAYLOAD).json()
    tid = res["task_id"]
    old_rec = res["result"]["Product Development Recommendation"]
    patch = client.patch(f"/api/tasks/{tid}/result", json={
        "fields": {"Product Development Recommendation": "谨慎开发",
                   "suggested_price": 18.8},
        "editor": "buyer-01",
    }).json()
    assert patch["result"]["Product Development Recommendation"] == "谨慎开发"
    # result 已持久化。
    assert client.get(f"/api/tasks/{tid}").json()["result"]["suggested_price"] == 18.8
    # 审计留痕：旧值/新值/修改人。
    edits = client.get(f"/api/tasks/{tid}/edits").json()["edits"]
    assert len(edits) == 2
    rec_edit = next(e for e in edits if e["field"] == "Product Development Recommendation")
    assert rec_edit["old_value"] == old_rec
    assert rec_edit["new_value"] == "谨慎开发"
    assert rec_edit["editor"] == "buyer-01"


def test_manual_edit_validation(client):
    assert client.patch("/api/tasks/no-such/result",
                        json={"fields": {"a": 1}}).status_code == 404
    res = client.post("/api/tasks", json=SELECTION_PAYLOAD).json()
    assert client.patch(f"/api/tasks/{res['task_id']}/result",
                        json={"fields": {}}).status_code == 422
    failed = client.post("/api/tasks", json={"x": 1}).json()
    assert client.patch(f"/api/tasks/{failed['task_id']}/result",
                        json={"fields": {"a": 1}}).status_code == 409


def test_stats(client):
    client.post("/api/tasks", json=SELECTION_PAYLOAD)
    client.post("/api/tasks", json=QUOTATION_PAYLOAD)
    client.post("/api/tasks", json={"bad": True})
    s = client.get("/api/stats").json()
    assert s["tasks_total"] == 3
    assert s["tasks_by_status"]["done"] == 2
    assert s["tasks_by_status"]["failed"] == 1
    assert s["writeback_success_rate"] == 1.0
    assert s["llm_calls_by_mode"].get("mock", 0) > 0
    assert s["exception_logs"] >= 1


def test_products_and_rules(client):
    client.post("/api/products/seed", json=[
        {"SKU": "SKU-1", "product_title_en": "Aluminum Phone Stand"}])
    prods = client.get("/api/products").json()
    assert prods["total"] == 1 and prods["products"][0]["sku"] == "SKU-1"
    rules = client.get("/api/rules").json()
    assert rules["selection"]["version"].startswith("selection-rules-")
    assert rules["quotation"]["weights"]["price"] > 0


def test_service_api_key_auth(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "service_api_key", "secret-key")
    # 业务接口需要 X-API-Key；健康检查不受限。
    assert client.get("/api/tasks").status_code == 401
    assert client.get("/api/tasks", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/api/tasks", headers={"X-API-Key": "secret-key"}).status_code == 200
    assert client.get("/api/health").status_code == 200
    body = client.get("/api/health").json()
    assert body["auth_enabled"] is True
