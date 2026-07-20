"""离线演示：零依赖跑通「框架 + 选品 Agent + 报价 Agent」全流程。

运行：python run_demo.py
无需任何 API Key（自动走 mock 兜底）。演示选品 4 种结局 + 报价全流程，
并打印每个任务的结构化结果与关键日志。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "backend"))

# Windows 控制台默认 GBK，强制 UTF-8 输出避免中文乱码。
try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:  # noqa: BLE001
    pass
os.environ.setdefault("ALLOW_MOCK_LLM", "true")
os.environ.setdefault("DATA_DIR", str(HERE / "data"))
os.environ.setdefault("DB_PATH", str(HERE / "data" / "demo.db"))

from app import store                       # noqa: E402
from app.framework import dispatcher        # noqa: E402
from app.tools import product_db            # noqa: E402

SCENARIOS = [
    ("选品·建议开发", {
        "Mpid": "MP-OK", "product_title_en": "Aluminum Desk Organizer Tray",
        "category": "Office", "price": 22.0, "marketplace": "Amazon US"}),
    ("选品·首轮否决(已开发)", {
        "Mpid": "MP-DUP", "product_title_en": "Aluminum Alloy Phone Stand",
        "category": "Office", "price": 18.0}),
    ("选品·次轮否决(风险)", {
        "Mpid": "MP-RISK", "product_title_en": "Silicone Baby Food Feeding Straw Cup",
        "category": "Baby", "price": 9.9}),
    ("选品·三轮否决(市场)", {
        "Mpid": "MP-MKT", "product_title_en": "Generic Phone Holder price war 9.9 红海",
        "category": "Office", "price": 2.5}),
    ("报价·全流程", {
        "pid": "P-DEMO", "product_name_cn": "铝合金桌面收纳盘",
        "supplier_list": [
            {"supplier_id": "SUP-01", "item_id": "1688-1"},
            {"supplier_id": "SUP-02", "item_id": "1688-2"},
            {"supplier_id": "SUP-03", "item_id": "1688-3"}]}),
]


def main() -> None:
    store.init_db()
    seed = json.loads((HERE / "samples" / "products_seed.json").read_text(encoding="utf-8"))
    n = product_db.seed_products(seed)
    print(f"已导入产品库 {n} 条；LLM={'真模型' if store.get_settings().llm_enabled else 'mock'}\n"
          if hasattr(store, "get_settings") else f"已导入产品库 {n} 条\n")

    for title, payload in SCENARIOS:
        res = dispatcher.dispatch(payload)
        r = res.get("result", {})
        print("=" * 72)
        print(f"# {title}  ->  状态={res['status']}  类型={res['task_type']}")
        if res["task_type"] == "selection":
            print(f"  产品: {r.get('product_name_en')} / 类目={r.get('category')}")
            print(f"  查重: {r.get('duplicate_status')}  匹配SKU={r.get('matched_skus')}")
            print(f"  风险: {r.get('risk_level')}  项={r.get('risk_items')}")
            print(f"  市场: {r.get('market_result')}")
            print(f"  结论: {r.get('Product Development Recommendation')}  "
                  f"(否决轮={r.get('rejected_round')})  建议价={r.get('suggested_price')}")
            print(f"  依据: {r.get('basis')}")
        elif res["task_type"] == "quotation":
            print(f"  供应商数={len(r.get('quotations', []))}  "
                  f"有有效供应商={r.get('has_valid_supplier')}  "
                  f"推荐={r.get('recommended_supplier_id')}")
            for q in r.get("quotations", []):
                star = "★" if q.get("recommended_supplier") else " "
                print(f"   {star} {q['supplier_id']}: {q['validity']} "
                      f"price_100={q.get('price_100')} moq={q.get('moq')} "
                      f"missing={q.get('missing_fields')}")
        else:
            print(f"  错误: {res.get('error')}")
    print("=" * 72)
    stats = store.stats()
    print(f"# 运行统计: 任务={stats['tasks_total']}  "
          f"状态分布={stats['tasks_by_status']}  "
          f"回写成功率={stats['writeback_success_rate']}  "
          f"LLM调用={stats['llm_calls_by_mode']}")
    print("演示完成。结构化结果与全程日志已写入:", store.get_settings().db_path
          if hasattr(store, "get_settings") else "data/demo.db")


if __name__ == "__main__":
    main()
