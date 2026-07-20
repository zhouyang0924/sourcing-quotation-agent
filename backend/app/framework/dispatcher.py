"""任务分发器（需求 2.1 整体流程的核心）。

接收 ERP 推送数据 → 识别任务类型 → 分配对应 Agent → 输出结构化结果 → 回写 ERP，
全程写任务/接口/异常日志，单个任务失败不影响服务（需求 7.1 服务稳定性）。
"""
from __future__ import annotations

from typing import Any, Optional

from app import store
from app.framework import registry
from app.schemas import SchemaError, TaskType
from app.tools import erp_client


def identify_task_type(payload: dict) -> TaskType:
    """识别任务类型：优先显式 task_type，否则按字段特征启发式判断。"""
    explicit = str(payload.get("task_type", "")).strip().lower()
    if explicit in (TaskType.SELECTION.value, "选品", "selection"):
        return TaskType.SELECTION
    if explicit in (TaskType.QUOTATION.value, "报价", "询价", "quotation"):
        return TaskType.QUOTATION
    # 启发式：有供应商清单 → 报价；有 Mpid/竞品链接 → 选品。
    if payload.get("supplier_list"):
        return TaskType.QUOTATION
    if payload.get("Mpid") or payload.get("mpid") or payload.get("competitor_link"):
        return TaskType.SELECTION
    if payload.get("pid"):
        return TaskType.QUOTATION
    return TaskType.UNKNOWN


def dispatch(payload: dict, task_id: Optional[str] = None) -> dict[str, Any]:
    """处理一条 ERP 推送任务，返回 {task_id, task_type, status, result, error}。"""
    ttype = identify_task_type(payload)
    tid = task_id or store.create_task(ttype.value, payload)
    store.log_event(tid, "task", "收到 ERP 推送", stage="dispatch",
                    data={"identified_type": ttype.value})

    if ttype is TaskType.UNKNOWN:
        msg = "无法识别任务类型：缺少 task_type / Mpid / supplier_list 等特征字段"
        store.update_task(tid, status="failed", error=msg)
        store.log_event(tid, "exception", msg, stage="dispatch", level="error")
        return {"task_id": tid, "task_type": ttype.value, "status": "failed", "error": msg}

    agent = registry.get_agent(ttype)
    if agent is None:
        msg = f"未注册的 Agent 类型: {ttype.value}"
        store.update_task(tid, status="failed", error=msg)
        store.log_event(tid, "exception", msg, stage="dispatch", level="error")
        return {"task_id": tid, "task_type": ttype.value, "status": "failed", "error": msg}

    store.update_task(tid, status="processing")
    try:
        result = agent.run(tid, payload)
    except SchemaError as exc:
        msg = f"输入校验失败: {exc}"
        store.update_task(tid, status="failed", error=msg)
        store.log_event(tid, "exception", msg, stage="agent", level="error")
        return {"task_id": tid, "task_type": ttype.value, "status": "failed", "error": msg}
    except Exception as exc:  # noqa: BLE001 - 兜底：单任务异常不拖垮服务
        msg = f"Agent 执行异常: {exc}"
        store.update_task(tid, status="failed", error=msg)
        store.log_event(tid, "exception", msg, stage="agent", level="error")
        return {"task_id": tid, "task_type": ttype.value, "status": "failed", "error": msg}

    # 回写 ERP（适配器内部按是否配置走真实/mock）。
    wb = erp_client.writeback(tid, ttype.value, result)
    status = "done" if wb.get("ok") else "writeback_failed"
    store.update_task(tid, status=status, result=result)
    store.log_event(tid, "task", f"任务完成，回写={wb.get('mode')}/{wb.get('status')}",
                    stage="dispatch")
    return {"task_id": tid, "task_type": ttype.value, "status": status,
            "result": result, "writeback": wb}


RETRYABLE_STATUSES = ("failed", "writeback_failed")


def retry(task_id: str) -> dict[str, Any]:
    """重试一条失败/回写失败的任务：复用原 payload 与 task_id 重新走全流程。

    返回与 dispatch 相同结构；任务不存在或状态不可重试时返回 status=rejected。
    """
    task = store.get_task(task_id)
    if not task:
        return {"task_id": task_id, "status": "rejected", "error": "任务不存在"}
    if task["status"] not in RETRYABLE_STATUSES:
        return {"task_id": task_id, "status": "rejected",
                "error": f"当前状态 {task['status']} 不可重试（仅 {'/'.join(RETRYABLE_STATUSES)}）"}
    payload = task.get("payload") or {}
    if not isinstance(payload, dict):
        return {"task_id": task_id, "status": "rejected", "error": "原始 payload 缺失或损坏"}
    store.log_event(task_id, "task", "人工触发重试", stage="dispatch",
                    data={"prev_status": task["status"]})
    store.update_task(task_id, status="received", error="")
    return dispatch(payload, task_id=task_id)
