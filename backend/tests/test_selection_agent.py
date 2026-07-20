"""选品 Agent 三轮工作流测试（mock 模式，需求 3.1/3.2）。"""
from __future__ import annotations

from app import store
from app.agents.selection_agent import SelectionAgent
from app.tools import product_db

AGENT = SelectionAgent()


def _run(payload: dict) -> dict:
    tid = store.create_task("selection", payload)
    return AGENT.run(tid, payload)


def test_round3_recommend_develop_for_safe_product():
    out = _run({"Mpid": "MP-OK", "product_title_en": "Aluminum Phone Stand",
                "category": "Office", "price": 19.9, "marketplace": "Amazon US"})
    assert out["duplicate_status"] == "未开发"
    assert out["risk_level"] == "低"
    assert out["Product Development Recommendation"] == "建议开发"
    assert out["rejected_round"] is None
    assert out["suggested_price"] is not None


def test_round1_reject_when_duplicate():
    product_db.seed_products([
        {"SKU": "SKU-DUP", "product_title_en": "Aluminum Phone Stand",
         "product_title_cn": "铝合金手机支架"},
    ])
    out = _run({"Mpid": "MP-DUP", "product_title_en": "Aluminum Phone Stand",
                "category": "Office"})
    assert out["duplicate_status"] == "已开发"
    assert out["Product Development Recommendation"] == "不建议开发"
    assert out["rejected_round"] == 1
    assert out["matched_skus"]


def test_round2_reject_on_risk():
    out = _run({"Mpid": "MP-RISK", "product_title_en": "Silicone Drinking Straw Set",
                "category": "Kitchen", "price": 8.0})
    assert out["rejected_round"] == 2
    assert out["risk_level"] in ("高", "中")
    assert out["risk_items"]
    assert out["Product Development Recommendation"] == "不建议开发"
    assert out["basis"]


def test_round3_reject_on_market_hardship():
    out = _run({"Mpid": "MP-MKT", "product_title_en": "Cheap Phone Holder 9.9 price war",
                "category": "Office", "price": 3.0})
    assert out["rejected_round"] == 3
    assert out["Product Development Recommendation"] == "不建议开发"
    assert out["market_result"]


def test_logs_written_each_round():
    out = _run({"Mpid": "MP-LOG", "product_title_en": "Aluminum Phone Stand",
                "category": "Office", "price": 19.9})
    # 取最近任务的日志，至少应包含三轮的 task 日志。
    tasks = store.list_tasks(1)["tasks"]
    logs = store.get_logs(tasks[0]["task_id"])
    stages = {l["stage"] for l in logs}
    assert {"round1", "round2", "round3"} <= stages
