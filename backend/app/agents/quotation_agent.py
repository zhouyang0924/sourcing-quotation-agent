"""报价 Agent（需求四）。

Workflow：
  接收供应商清单 → 调用遨虾提交询盘 → 取回所有供应商报价 →
  结构化解析与字段映射(可选 LLM) → 有效性判定(有效/不完整/无效) →
  最优报价筛选 → 汇总（含无有效供应商时的原因与状态标识）。
全程留痕（4.4(2)/4.5）。
"""
from __future__ import annotations

from app import store
from app.agents.base import BaseAgent
from app.rules import quotation_rules as Q
from app.schemas import (QuotationInput, QuotationItem, QuotationOutput, TaskType)
from app.tools import aoxia_client


class QuotationAgent(BaseAgent):
    name = "quotation_agent"
    task_type = TaskType.QUOTATION

    def run(self, task_id: str, payload: dict) -> dict:
        inp = QuotationInput.from_dict(payload)
        out = QuotationOutput(pid=inp.pid)
        suppliers = [{"supplier_id": s.supplier_id, "supplier_name": s.supplier_name,
                      "item_id": s.item_id} for s in inp.supplier_list]
        store.log_event(task_id, "task", "报价-开始", stage="quotation",
                        data={"pid": inp.pid, "suppliers": len(suppliers)})

        product = {"pid": inp.pid, "product_name_cn": inp.product_name_cn,
                   "product_title_en": inp.product_title_en}

        # 1) 提交询盘 + 取回结果（遨虾适配器，含重试/日志/配额）。
        inquiry_id = aoxia_client.submit_inquiry(inp.pid, product, suppliers, task_id=task_id)
        raw_quotes = aoxia_client.fetch_result(inquiry_id, inp.pid, suppliers, task_id=task_id)

        # 2) 结构化解析与字段映射（mock 已结构化；真实杂乱数据交 LLM 归一）。
        parsed = self.call_llm(task_id, "quotation_parse",
                               self.load_prompt("quotation_parse.txt"),
                               {"raw_quotes": raw_quotes},
                               mock_fn=lambda: {"items": raw_quotes})
        items_raw = parsed.get("items", raw_quotes) or raw_quotes

        # 3) 有效性判定 + 构造结构化 QuotationItem。
        item_dicts: list[dict] = []
        for it in items_raw:
            validity, missing = Q.judge_validity(it)
            anomalies = Q.detect_anomalies(it)
            qi = QuotationItem(
                pid=inp.pid,
                supplier_id=str(it.get("supplier_id", "")),
                supplier_name=str(it.get("supplier_name", "")),
                item_id=str(it.get("item_id", "")),
                item_status=str(it.get("item_status", "")),
                price_30=it.get("price_30"), price_50=it.get("price_50"),
                price_100=it.get("price_100"), moq=it.get("moq"),
                lead_time=str(it.get("lead_time", "")),
                package_info=str(it.get("package_info") or ""),
                repackaging_fee=it.get("repackaging_fee"),
                customization=it.get("customization"),
                customization_fee=it.get("customization_fee"),
                package_size=str(it.get("package_size") or ""),
                package_weight=str(it.get("package_weight") or ""),
                other_specifications_quotation=str(it.get("other_specifications_quotation") or ""),
                validity=validity, missing_fields=missing, anomalies=anomalies,
            )
            out.quotations.append(qi)
            item_dicts.append(it)
            # 不完整/无效/异常 => 标记并触发重新对接遨虾确认（§2.2/§4.1）。
            if validity != Q.VALID or anomalies:
                store.log_event(task_id, "task",
                                f"报价需二次确认({validity})：{qi.supplier_id}",
                                stage="quotation",
                                data={"missing_fields": missing, "anomalies": anomalies})

        # 4) 最优报价筛选（仅在有效/不完整中择优）。
        best_idx, scores = Q.pick_best(item_dicts)
        out.has_valid_supplier = best_idx >= 0
        if best_idx >= 0:
            best = out.quotations[best_idx]
            best.recommended_supplier = True
            best.recommendation_reason = (
                f"加权综合评分最高({scores[best_idx]}/100)：按匹配一致性/价格/MOQ/货期/"
                f"字段完整度(权重{Q.WEIGHTS})归一化择优")
            out.recommended_supplier_id = best.supplier_id
            store.log_event(task_id, "task", f"推荐供应商：{best.supplier_id}", stage="quotation",
                            data={"score": scores[best_idx]})
        else:
            # 需求 4.4(2)：无有效供应商，回写空值 + 状态标识 + 原因。
            out.note = "无有效供应商：所有报价产品不一致或缺核心字段（价格/MOQ/交期）"
            store.log_event(task_id, "task", "无有效供应商", stage="quotation", level="warn",
                            data={"note": out.note})

        self.remember(inp.pid, f"quote|{inp.pid}", out.to_erp_dict())
        return out.to_erp_dict()
