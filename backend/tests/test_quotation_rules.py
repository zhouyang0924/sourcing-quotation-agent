"""报价规则测试：有效性 / 异常识别 / 加权最优（需求 4.2/4.3）。"""
from __future__ import annotations

from app.rules import quotation_rules as Q

_FULL = {
    "item_status": "一致", "price_30": 12, "price_50": 11, "price_100": 10,
    "moq": 50, "lead_time": "10天", "package_info": "彩盒", "package_size": "20cm",
    "package_weight": "0.3kg", "customization": True, "repackaging_fee": 0.5,
}


def test_weights_sum_to_one():
    assert abs(sum(Q.WEIGHTS.values()) - 1.0) < 1e-9


def test_validity_levels():
    assert Q.judge_validity(_FULL)[0] == Q.VALID
    incomplete = dict(_FULL); incomplete.pop("package_info")
    assert Q.judge_validity(incomplete)[0] == Q.INCOMPLETE
    invalid = dict(_FULL); invalid["item_status"] = "不一致"
    assert Q.judge_validity(invalid)[0] == Q.INVALID
    nocore = dict(_FULL); nocore["moq"] = None
    assert Q.judge_validity(nocore)[0] == Q.INVALID


def test_detect_anomalies():
    assert Q.detect_anomalies(_FULL) == []
    inverted = dict(_FULL); inverted["price_100"] = 99
    assert "阶梯价倒挂" in Q.detect_anomalies(inverted)
    neg = dict(_FULL); neg["price_30"] = -1
    assert "价格非正" in Q.detect_anomalies(neg)
    badmoq = dict(_FULL); badmoq["moq"] = 0
    assert "MOQ 异常" in Q.detect_anomalies(badmoq)


def test_pick_best_prefers_cheaper_valid():
    cheap = dict(_FULL, supplier_id="A", price_100=8, moq=50, lead_time="8天")
    pricey = dict(_FULL, supplier_id="B", price_100=20, moq=300, lead_time="40天")
    invalid = {"supplier_id": "C", "item_status": "不一致"}
    best, scores = Q.pick_best([cheap, pricey, invalid])
    assert best == 0
    assert scores[0] > scores[1] > scores[2]


def test_pick_best_none_when_all_invalid():
    bad = [{"item_status": "不一致"}, {"item_status": "不一致"}]
    best, scores = Q.pick_best(bad)
    assert best == -1
    assert scores == [0.0, 0.0]


def test_anomaly_penalizes_score():
    good = dict(_FULL, supplier_id="A")
    anomalous = dict(_FULL, supplier_id="B", price_100=99)  # 阶梯价倒挂
    scores, _ = Q.score_quotes([good, anomalous])
    assert scores[0] > scores[1]
