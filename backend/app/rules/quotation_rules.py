"""报价 Agent 业务规则库（需求 4.2 / 4.3 / 5.2）。

- 报价有效性判定（有效 / 不完整 / 无效）；
- 异常报价识别（§2.2/§4.1：标记异常报价，触发重新对接遨虾确认）；
- 最优报价**可配置加权评分**（§4.3：产品匹配一致性 / 价格 / MOQ / 货期 / 字段完整度），
  采用候选集内**相对归一化**打分 + 平手决胜，权重集中在 ``WEIGHTS`` 便于维护/版本管理。
"""
from __future__ import annotations

from typing import Optional

VERSION = "quotation-rules-2026.06.11"

# 4.2：核心关键字段（缺任一 => 无效）。
CORE_FIELDS = ("item_status", "price_30", "moq", "lead_time")
# 补充字段（缺 => 不完整，但仍可用）。
SUPPLEMENT_FIELDS = ("package_info", "package_size", "package_weight",
                     "customization", "repackaging_fee")

VALID = "有效"
INCOMPLETE = "不完整"
INVALID = "无效"

# 4.3 最优报价权重（可维护、可版本化；和为 1）。
WEIGHTS = {
    "match": 0.30,         # 产品匹配一致性
    "price": 0.30,         # 价格（越低越优）
    "moq": 0.15,           # 最小起订量（越低越优）
    "lead_time": 0.15,     # 大货交期（越短越优）
    "completeness": 0.10,  # 字段完整度
}

_CONSISTENT = ("", "一致", "match", "consistent", "true", "True")


def _has(value) -> bool:
    return value not in (None, "", [], {})


def _price_of(item: dict) -> Optional[float]:
    for k in ("price_100", "price_50", "price_30"):
        v = item.get(k)
        if isinstance(v, (int, float)) and v > 0:
            return float(v)
    return None


def _lead_days(item: dict) -> Optional[int]:
    digits = "".join(ch for ch in str(item.get("lead_time", "")) if ch.isdigit())
    return int(digits) if digits else None


def _is_consistent(item: dict) -> bool:
    return str(item.get("item_status", "")).strip() in _CONSISTENT


def judge_validity(item: dict) -> tuple[str, list[str]]:
    """返回 (有效性, 缺失字段列表)。见 §4.2。"""
    if not _is_consistent(item):
        missing_core = [f for f in CORE_FIELDS if not _has(item.get(f))]
        return INVALID, missing_core or ["item_status=不一致"]
    missing_core = [f for f in CORE_FIELDS if not _has(item.get(f))]
    if missing_core:
        return INVALID, missing_core
    missing_supp = [f for f in SUPPLEMENT_FIELDS if not _has(item.get(f))]
    if missing_supp:
        return INCOMPLETE, missing_supp
    return VALID, []


def detect_anomalies(item: dict) -> list[str]:
    """异常报价识别（§2.2/§4.1）：触发重新对接遨虾/供应商确认。"""
    issues: list[str] = []
    p30, p50, p100 = item.get("price_30"), item.get("price_50"), item.get("price_100")
    nums = [p for p in (p30, p50, p100) if isinstance(p, (int, float))]
    if any(p <= 0 for p in nums):
        issues.append("价格非正")
    # 阶梯价应随起订量上升而下降（p30>=p50>=p100）。
    ladder = [p for p in (p30, p50, p100) if isinstance(p, (int, float)) and p > 0]
    if len(ladder) >= 2 and any(ladder[i] < ladder[i + 1] for i in range(len(ladder) - 1)):
        issues.append("阶梯价倒挂")
    moq = item.get("moq")
    if isinstance(moq, (int, float)) and (moq <= 0 or moq > 100000):
        issues.append("MOQ 异常")
    if _has(item.get("lead_time")) and _lead_days(item) is None:
        issues.append("交期无法解析")
    return issues


def _norm_lower_better(values: dict[int, Optional[float]], idx: int) -> float:
    """同维度内相对归一化：越低越优 → 最优=1，最差=0；缺值=0。"""
    present = {k: float(v) for k, v in values.items()
              if isinstance(v, (int, float)) and v > 0}
    v = values.get(idx)
    if not isinstance(v, (int, float)) or v <= 0 or not present:
        return 0.0
    lo, hi = min(present.values()), max(present.values())
    if hi == lo:
        return 1.0
    return (hi - float(v)) / (hi - lo)


def score_quotes(items: list[dict]) -> tuple[list[float], list[dict]]:
    """对全部报价做加权评分，返回 (scores[0..100], 各维度 breakdown)。"""
    n = len(items)
    validities = [judge_validity(it)[0] for it in items]
    eligible = [i for i in range(n) if validities[i] != INVALID]
    prices = {i: _price_of(items[i]) for i in eligible}
    moqs = {i: items[i].get("moq") for i in eligible}
    leads = {i: _lead_days(items[i]) for i in eligible}

    scores: list[float] = []
    breakdowns: list[dict] = []
    for i in range(n):
        if validities[i] == INVALID:
            scores.append(0.0)
            breakdowns.append({"validity": INVALID})
            continue
        match = 1.0 if _is_consistent(items[i]) else 0.0
        completeness = 1.0 if validities[i] == VALID else 0.6
        sp, sm, sl = (_norm_lower_better(prices, i), _norm_lower_better(moqs, i),
                      _norm_lower_better(leads, i))
        raw = (WEIGHTS["match"] * match + WEIGHTS["price"] * sp +
               WEIGHTS["moq"] * sm + WEIGHTS["lead_time"] * sl +
               WEIGHTS["completeness"] * completeness)
        penalty = 0.05 * len(detect_anomalies(items[i]))
        scores.append(round(max(0.0, raw - penalty) * 100, 2))
        breakdowns.append({"match": match, "price": round(sp, 2), "moq": round(sm, 2),
                           "lead_time": round(sl, 2), "completeness": completeness})
    return scores, breakdowns


def _tiebreak_key(items: list[dict], scores: list[float], i: int):
    # 评分高优先；同分则价格低、MOQ 低、交期短优先（缺值排末位）。
    big = 1e9
    price = _price_of(items[i]) or big
    moq = items[i].get("moq")
    moq = float(moq) if isinstance(moq, (int, float)) and moq > 0 else big
    lead = _lead_days(items[i])
    lead = float(lead) if isinstance(lead, (int, float)) else big
    return (scores[i], -price, -moq, -lead)


def pick_best(items: list[dict]) -> tuple[int, list[float]]:
    """返回 (最优 index 或 -1, 各报价分数)。仅在有效/不完整中择优。"""
    scores, _ = score_quotes(items)
    eligible = [i for i, it in enumerate(items) if judge_validity(it)[0] != INVALID]
    if not eligible:
        return -1, scores
    best = max(eligible, key=lambda i: _tiebreak_key(items, scores, i))
    return best, scores
