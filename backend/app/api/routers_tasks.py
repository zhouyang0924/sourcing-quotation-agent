"""任务相关路由：接收 ERP 推送、查询状态/结果/日志、导入产品库。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException

from app import store
from app.framework import dispatcher, registry
from app.tools import product_db

router = APIRouter(prefix="/api", tags=["tasks"])


@router.post("/tasks")
def receive_task(payload: dict = Body(..., description="ERP 推送的任务数据")) -> dict[str, Any]:
    """ERP 任务接收接口：识别类型 → 分发 Agent → 结构化结果 → 回写 ERP。"""
    return dispatcher.dispatch(payload)


@router.get("/tasks")
def list_tasks(limit: int = 50) -> dict[str, Any]:
    return {"tasks": store.list_tasks(limit)}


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


@router.post("/products/seed")
def seed_products(products: list[dict] = Body(..., description="产品库条目(SKU/标题/图片)")) -> dict[str, Any]:
    n = product_db.seed_products(products)
    return {"seeded": n, "total": store.count_products()}


@router.get("/agents")
def list_agents() -> dict[str, Any]:
    return {"registered_agents": registry.registered_types()}
