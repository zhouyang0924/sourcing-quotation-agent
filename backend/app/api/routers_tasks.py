"""任务相关路由：接收 ERP 推送（同步/异步/批量）、查询状态/结果/日志/AI 调用、
失败重试、人工修改（审计留痕）、运行统计、产品库与规则库查询。"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query

from app import store
from app.api.deps import require_api_key
from app.framework import dispatcher, registry
from app.rules import quotation_rules, selection_rules
from app.tools import product_db

router = APIRouter(prefix="/api", tags=["tasks"], dependencies=[Depends(require_api_key)])


# ---------------------------------------------------------------------------
# 任务接收（同步 / 异步 / 批量）
# ---------------------------------------------------------------------------
@router.post("/tasks")
def receive_task(
    background: BackgroundTasks,
    payload: dict = Body(..., description="ERP 推送的任务数据"),
    mode: str = Query("sync", pattern="^(sync|async)$",
                      description="sync=同步等待结果；async=立即返回 task_id，后台处理"),
) -> dict[str, Any]:
    """ERP 任务接收接口：识别类型 → 分发 Agent → 结构化结果 → 回写 ERP。

    - ``mode=sync``（默认）：阻塞至处理完成，直接返回结构化结果；
    - ``mode=async``：先落库返回 ``task_id``，后台异步处理，ERP 可轮询
      ``GET /api/tasks/{task_id}`` 或等待回写。
    """
    if mode == "async":
        ttype = dispatcher.identify_task_type(payload)
        tid = store.create_task(ttype.value, payload)
        background.add_task(dispatcher.dispatch, payload, tid)
        return {"task_id": tid, "task_type": ttype.value, "status": "accepted",
                "detail": "已受理，后台处理中；可轮询 GET /api/tasks/{task_id}"}
    return dispatcher.dispatch(payload)


@router.post("/tasks/batch")
def receive_tasks_batch(
    background: BackgroundTasks,
    payloads: list[dict] = Body(..., description="ERP 批量推送的任务数据列表"),
) -> dict[str, Any]:
    """批量任务接收：逐条落库后台处理，立即返回每条的 task_id。"""
    if not payloads:
        raise HTTPException(status_code=422, detail="任务列表不能为空")
    accepted = []
    for payload in payloads:
        ttype = dispatcher.identify_task_type(payload)
        tid = store.create_task(ttype.value, payload)
        background.add_task(dispatcher.dispatch, payload, tid)
        accepted.append({"task_id": tid, "task_type": ttype.value, "status": "accepted"})
    return {"accepted": len(accepted), "tasks": accepted}


# ---------------------------------------------------------------------------
# 任务查询
# ---------------------------------------------------------------------------
@router.get("/tasks")
def list_tasks(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    task_type: Optional[str] = Query(None, description="按类型过滤：selection / quotation"),
    status: Optional[str] = Query(None, description="按状态过滤：received/processing/done/failed/writeback_failed"),
) -> dict[str, Any]:
    return store.list_tasks(limit, offset, task_type=task_type, status=status)


@router.get("/tasks/{task_id}")
def get_task(task_id: str) -> dict[str, Any]:
    task = store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@router.get("/tasks/{task_id}/logs")
def get_task_logs(task_id: str) -> dict[str, Any]:
    if not store.get_task(task_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"task_id": task_id, "logs": store.get_logs(task_id)}


@router.get("/tasks/{task_id}/llm-calls")
def get_task_llm_calls(task_id: str) -> dict[str, Any]:
    """AI 调用日志（需求 7.3：模型名称/模式/输入摘要/输出/耗时）。"""
    if not store.get_task(task_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"task_id": task_id, "llm_calls": store.get_llm_calls(task_id)}


# ---------------------------------------------------------------------------
# 失败重试 + 人工修改（审计留痕）
# ---------------------------------------------------------------------------
@router.post("/tasks/{task_id}/retry")
def retry_task(task_id: str) -> dict[str, Any]:
    """重试失败/回写失败的任务：复用原 payload 与 task_id 重新走全流程。"""
    res = dispatcher.retry(task_id)
    if res.get("status") == "rejected":
        code = 404 if res.get("error") == "任务不存在" else 409
        raise HTTPException(status_code=code, detail=res.get("error"))
    return res


@router.patch("/tasks/{task_id}/result")
def edit_task_result(
    task_id: str,
    fields: dict = Body(..., embed=True, description="要修改的结果字段 {字段名: 新值}"),
    editor: str = Body("", embed=True, description="修改人标识"),
) -> dict[str, Any]:
    """人工修改任务结果：逐字段留痕（manual_edits），并更新任务 result（需求 6.1）。"""
    task = store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if not fields:
        raise HTTPException(status_code=422, detail="fields 不能为空")
    result = task.get("result")
    if not isinstance(result, dict):
        raise HTTPException(status_code=409, detail="任务尚无结构化结果，无法修改")
    for key, new_val in fields.items():
        store.log_manual_edit(task_id, key, result.get(key), new_val, editor or "unknown")
        result[key] = new_val
    store.update_task(task_id, result=result)
    store.log_event(task_id, "task", f"人工修改 {len(fields)} 个字段", stage="manual_edit",
                    data={"fields": list(fields), "editor": editor or "unknown"})
    return {"task_id": task_id, "updated_fields": list(fields), "result": result}


@router.get("/tasks/{task_id}/edits")
def get_task_edits(task_id: str) -> dict[str, Any]:
    """人工修改历史（审计追溯）。"""
    if not store.get_task(task_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"task_id": task_id, "edits": store.get_manual_edits(task_id)}


# ---------------------------------------------------------------------------
# 运行统计 / 产品库 / 规则库 / Agent
# ---------------------------------------------------------------------------
@router.get("/stats")
def get_stats() -> dict[str, Any]:
    """运行统计：任务量、状态/类型分布、回写成功率、LLM 调用概况、异常数。"""
    return store.stats()


@router.post("/products/seed")
def seed_products(products: list[dict] = Body(..., description="产品库条目(SKU/标题/图片)")) -> dict[str, Any]:
    n = product_db.seed_products(products)
    return {"seeded": n, "total": store.count_products()}


@router.get("/products")
def list_products() -> dict[str, Any]:
    """产品库全量查询（查重数据源，需求 3.5）。"""
    products = store.all_products()
    return {"total": len(products), "products": products}


@router.get("/agents")
def list_agents() -> dict[str, Any]:
    return {"registered_agents": registry.registered_types()}


@router.get("/rules")
def list_rules() -> dict[str, Any]:
    """规则库版本与条目概览（需求 5.2 可版本管理）。"""
    return {
        "selection": {
            "version": selection_rules.VERSION,
            "risk_rules": len(selection_rules.ALL_RISK_RULES),
            "advisory_rules": len(selection_rules.ADVISORY_RULES),
            "market_rules": len(selection_rules.MARKET_RULES),
        },
        "quotation": {
            "version": quotation_rules.VERSION,
            "core_fields": list(quotation_rules.CORE_FIELDS),
            "supplement_fields": list(quotation_rules.SUPPLEMENT_FIELDS),
            "weights": quotation_rules.WEIGHTS,
        },
    }
