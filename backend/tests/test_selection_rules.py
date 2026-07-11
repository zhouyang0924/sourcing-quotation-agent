"""扩充后的风险/市场规则测试（需求 3.1 次轮/三轮）。"""
from __future__ import annotations

from app import store
from app.agents.selection_agent import SelectionAgent
from app.rules import selection_rules as R

AGENT = SelectionAgent()


def _run(payload: dict) -> dict:
    tid = store.create_task("selection", payload)
    return AGENT.run(tid, payload)


def test_round2_reject_strong_magnet():
    out = _run({"Mpid": "MP-MAG", "product_title_en": "Strong Magnet Balls Desk Set",
                "category": "Gadget", "price": 9.0})
    assert out["rejected_round"] == 2
    assert any("强磁" in x for x in out["risk_items"])


def test_round2_reject_counterfeit():
    out = _run({"Mpid": "MP-FAKE", "product_title_en": "High Replica Brand Handbag",
                "category": "Bags", "price": 30.0})
    assert out["rejected_round"] == 2
    assert any("仿冒" in x or "商标" in x for x in out["risk_items"])


def test_advisory_is_non_blocking():
    out = _run({"Mpid": "MP-BT", "product_title_en": "Wireless Bluetooth Speaker",
                "category": "Audio", "price": 35.0})
    # 例行无线认证只提示、不否决：仍应建议开发。
    assert out["Product Development Recommendation"] == "建议开发"
    assert out["rejected_round"] is None
    assert out["compliance_notes"]
    assert any("FCC" in n or "无线" in n for n in out["compliance_notes"])


def test_round3_reject_oversize_logistics():
    out = _run({"Mpid": "MP-BIG", "product_title_en": "Oversize Storage Cabinet",
                "category": "Home", "price": 120.0})
    assert out["rejected_round"] == 3
    assert "物流" in out["market_result"] or "体积" in out["market_result"]


def test_scan_advisory_unit():
    hits = R.scan_advisory("a portable bluetooth wireless gadget")
    assert hits and any("FCC" in h["note"] or "无线" in h["note"] for h in hits)


def test_scan_risks_still_separates_advisory():
    # 蓝牙/无线不应进入否决性风险（只进 advisory）。
    risks = R.scan_risks("wireless bluetooth speaker")
    assert risks == []
