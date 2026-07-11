"""分发器测试（需求 2.1：识别任务类型 + 分发 + 回写 + 留痕）。"""
from __future__ import annotations

from app import store
from app.framework import dispatcher
from app.schemas import TaskType


def test_identify_selection_and_quotation():
    assert dispatcher.identify_task_type({"Mpid": "MP1"}) is TaskType.SELECTION
    assert dispatcher.identify_task_type(
        {"pid": "P1", "supplier_list": [{"supplier_id": "S1"}]}) is TaskType.QUOTATION
    assert dispatcher.identify_task_type({"task_type": "选品", "Mpid": "x"}) is TaskType.SELECTION
    assert dispatcher.identify_task_type({"foo": "bar"}) is TaskType.UNKNOWN


def test_dispatch_selection_done():
    res = dispatcher.dispatch({"Mpid": "MP-D1", "product_title_en": "Aluminum Phone Stand",
                               "category": "Office", "price": 19.9})
    assert res["task_type"] == "selection"
    assert res["status"] == "done"
    assert res["result"]["Product Development Recommendation"]
    # 回写(mock)成功。
    assert res["writeback"]["ok"] is True


def test_dispatch_quotation_done():
    res = dispatcher.dispatch({"pid": "P-D2",
                               "supplier_list": [{"supplier_id": "S1"}, {"supplier_id": "S2"}]})
    assert res["task_type"] == "quotation"
    assert res["status"] == "done"
    assert len(res["result"]["quotations"]) == 2


def test_dispatch_unknown_failed():
    res = dispatcher.dispatch({"hello": "world"})
    assert res["status"] == "failed"
    assert res["task_type"] == "unknown"


def test_task_and_logs_persisted():
    res = dispatcher.dispatch({"Mpid": "MP-D3", "product_title_en": "Aluminum Phone Stand",
                               "category": "Office", "price": 19.9})
    task = store.get_task(res["task_id"])
    assert task is not None and task["status"] == "done"
    logs = store.get_logs(res["task_id"])
    assert any(l["stage"] == "dispatch" for l in logs)
