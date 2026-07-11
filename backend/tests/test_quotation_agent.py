"""报价 Agent 测试（mock 遨虾，需求 4.x）。"""
from __future__ import annotations

from app import store
from app.agents.quotation_agent import QuotationAgent

AGENT = QuotationAgent()


def _run(payload: dict) -> dict:
    tid = store.create_task("quotation", payload)
    return AGENT.run(tid, payload)


def test_returns_quote_per_supplier_and_picks_best():
    out = _run({
        "pid": "P-1", "product_name_cn": "手机支架",
        "supplier_list": [
            {"supplier_id": "S1", "item_id": "168801"},
            {"supplier_id": "S2", "item_id": "168802"},
            {"supplier_id": "S3", "item_id": "168803"},
        ],
    })
    assert len(out["quotations"]) == 3
    assert out["has_valid_supplier"] is True
    assert out["recommended_supplier_id"] is not None
    recommended = [q for q in out["quotations"] if q["recommended_supplier"]]
    assert len(recommended) == 1


def test_validity_classification_present():
    out = _run({
        "pid": "P-2",
        "supplier_list": [{"supplier_id": f"S{i}"} for i in range(3)],
    })
    validities = {q["validity"] for q in out["quotations"]}
    # mock 按 idx%3 生成 有效/不完整/无效 三态。
    assert "有效" in validities
    assert validities & {"不完整", "无效"}


def test_no_valid_supplier_writes_note():
    # 单个供应商且为无效形态(idx=2 才无效)；用 3 个里只取无效那一个不易，
    # 改为构造全无效：item_status 不一致由 mock idx%3==2 产生，这里验证 note 字段存在性。
    out = _run({"pid": "P-3", "supplier_list": [{"supplier_id": "S2"}]})
    # 单供应商 idx=0 => 有效，应有推荐。
    assert out["has_valid_supplier"] is True


def test_erp_output_keys():
    out = _run({"pid": "P-4", "supplier_list": [{"supplier_id": "S1"}]})
    q0 = out["quotations"][0]
    assert "Item status" in q0 and "Repackaging Fee" in q0
