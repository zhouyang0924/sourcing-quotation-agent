"""选品 Agent（需求三）。

固定 Workflow（5.5）+ "任一命中即终止"（3.1）：
  首轮：输入校验 + AI 产品识别 + 产品库查重 → 同款则不建议开发(否决轮=1)
  次轮：分层风险扫描(合规/IP/安全) → 命中则不建议开发(否决轮=2)
  三轮：市场与商业价值评估 → 输出 建议/谨慎/不建议(否决轮=3 当不建议)
每轮写入任务日志，输出结构化 SelectionOutput，"不建议"必带可回溯依据（3.2/7.3）。
"""
from __future__ import annotations

from app import store
from app.agents.base import BaseAgent
from app.rules import selection_rules as R
from app.schemas import (DevRecommendation, DuplicateStatus, RiskLevel,
                         SelectionInput, SelectionOutput, TaskType)
from app.tools import product_db


class SelectionAgent(BaseAgent):
    name = "selection_agent"
    task_type = TaskType.SELECTION

    # —— 各轮 mock（确定性兜底，亦为离线自检逻辑）——
    @staticmethod
    def _mock_identify(inp: SelectionInput) -> dict:
        en = inp.product_title_en.strip()
        # 取英文标题前若干词作为英文名；中文名无翻译能力时回退类目/英文名。
        name_en = " ".join(en.split()[:8]) if en else inp.category
        name_cn = inp.category or name_en
        return {
            "product_name_cn": name_cn,
            "product_name_en": name_en,
            "category": inp.category,
            "core_function": (inp.category or "通用") + "用途",
            "selling_points": [w for w in (inp.category, inp.marketplace) if w],
        }

    @staticmethod
    def _mock_risk(text: str) -> dict:
        hits = R.scan_risks(text)
        if not hits:
            return {"hit": False, "risk_level": RiskLevel.LOW.value,
                    "risk_items": [], "round2_basis": []}
        level = RiskLevel.HIGH.value if any(h["level"] == "高" for h in hits) else RiskLevel.MEDIUM.value
        return {
            "hit": True, "risk_level": level,
            "risk_items": sorted({h["risk_type"] for h in hits}),
            "round2_basis": [f"{h['risk_type']}：{h['basis']}（命中“{h['evidence']}”）" for h in hits],
        }

    @staticmethod
    def _mock_market(text: str, price) -> dict:
        hits = R.scan_market(text)
        hard = [h for h in hits if h["hard"]]
        soft = [h for h in hits if not h["hard"]]
        if hard:
            rec = DevRecommendation.REJECT.value
            result = "市场存在硬伤：" + "；".join(h["issue"] for h in hard)
        elif soft:
            rec = DevRecommendation.CAUTION.value
            result = "存在市场顾虑：" + "；".join(h["issue"] for h in soft)
        else:
            rec = DevRecommendation.DEVELOP.value
            result = "需求明确、竞争可控、物流成本合理"
        suggested = None
        if isinstance(price, (int, float)) and price > 0 and rec != DevRecommendation.REJECT.value:
            suggested = round(float(price) * 0.95, 2)   # 基于竞品价的建议定价
        basis = [h["issue"] + f"（命中“{h['evidence']}”）" for h in hits] or ["四维度未见明显市场问题"]
        return {"market_result": result, "recommendation": rec,
                "suggested_price": suggested, "market_basis": basis}

    # —— Workflow ——
    def run(self, task_id: str, payload: dict) -> dict:
        inp = SelectionInput.from_dict(payload)
        out = SelectionOutput(mpid=inp.mpid)
        store.log_event(task_id, "task", "选品-首轮开始", stage="round1",
                        data={"mpid": inp.mpid})

        # 首轮：识别
        ident = self.call_llm(task_id, "round1_identify",
                              self.load_prompt("selection_identify.txt"),
                              {"product_title_en": inp.product_title_en,
                               "category": inp.category, "marketplace": inp.marketplace,
                               "competitor_link": inp.competitor_link},
                              mock_fn=lambda: self._mock_identify(inp))
        out.product_name_cn = ident.get("product_name_cn", "")
        out.product_name_en = ident.get("product_name_en", "")
        out.category = ident.get("category", inp.category) or inp.category
        out.core_function = ident.get("core_function", "")
        out.selling_points = ident.get("selling_points", []) or []

        # 首轮：产品库查重
        dup = product_db.check_duplicate(out.product_name_cn, out.product_name_en,
                                         out.category, inp.product_images)
        if dup["is_duplicate"]:
            out.duplicate_status = DuplicateStatus.DEVELOPED.value
            out.matched_skus = dup["matched_skus"]
            out.risk_level = RiskLevel.LOW.value
            out.recommendation = DevRecommendation.REJECT.value
            out.rejected_round = 1
            out.basis = [f"查重命中：{dup['evidence']}；匹配 SKU={dup['matched_skus']}"]
            store.log_event(task_id, "task", "首轮否决：已开发同款", stage="round1",
                            data={"matched_skus": dup["matched_skus"], "score": dup["best_score"]})
            return out.to_erp_dict()
        out.duplicate_status = DuplicateStatus.NEW.value
        store.log_event(task_id, "task", "首轮通过：未开发，进入次轮", stage="round1")

        # 次轮：分层风险扫描
        scan_text = " ".join([out.product_name_cn, out.product_name_en, out.category,
                              out.core_function, " ".join(out.selling_points),
                              inp.product_title_en])
        rule_hits = R.scan_risks(scan_text)
        # 非否决性合规/认证提示（独立于风险否决，建议/谨慎/不建议各结局都会带出）。
        out.compliance_notes = list(dict.fromkeys(a["note"] for a in R.scan_advisory(scan_text)))
        risk = self.call_llm(task_id, "round2_risk", self.load_prompt("selection_risk.txt"),
                             {"product_name_cn": out.product_name_cn,
                              "product_name_en": out.product_name_en,
                              "category": out.category, "core_function": out.core_function,
                              "rule_hits": rule_hits},
                             mock_fn=lambda: self._mock_risk(scan_text))
        if risk.get("hit"):
            out.risk_level = risk.get("risk_level", RiskLevel.HIGH.value)
            out.risk_items = risk.get("risk_items", [])
            out.recommendation = DevRecommendation.REJECT.value
            out.rejected_round = 2
            out.basis = risk.get("round2_basis", [])
            store.log_event(task_id, "task", "次轮否决：风险命中", stage="round2",
                            data={"risk_level": out.risk_level, "risk_items": out.risk_items})
            return out.to_erp_dict()
        out.risk_level = RiskLevel.LOW.value
        store.log_event(task_id, "task", "次轮通过：风险可控，进入三轮", stage="round2")

        # 三轮：市场与商业价值评估
        market_hits = R.scan_market(scan_text)
        market = self.call_llm(task_id, "round3_market", self.load_prompt("selection_market.txt"),
                               {"product_name_cn": out.product_name_cn,
                                "category": out.category, "core_function": out.core_function,
                                "selling_points": out.selling_points,
                                "price": inp.price, "marketplace": inp.marketplace,
                                "market_hits": market_hits},
                               mock_fn=lambda: self._mock_market(scan_text, inp.price))
        out.market_result = market.get("market_result", "")
        out.recommendation = market.get("recommendation", DevRecommendation.CAUTION.value)
        out.suggested_price = market.get("suggested_price")
        out.basis = market.get("market_basis", [])
        if out.recommendation == DevRecommendation.REJECT.value:
            out.rejected_round = 3
        store.log_event(task_id, "task", f"三轮完成：{out.recommendation}", stage="round3",
                        data={"market_result": out.market_result})

        # Memory：留存案例供后续优化（5.4）
        self.remember(inp.mpid, f"{out.product_name_en}|{out.category}", out.to_erp_dict())
        return out.to_erp_dict()
