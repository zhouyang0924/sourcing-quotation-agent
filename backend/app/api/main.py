"""FastAPI 应用入口（需求 6.1 部署形态：Agent 后端服务）。

启动：uvicorn app.api.main:app --host 0.0.0.0 --port 8000
交互式 API 文档自动可用：/docs（Swagger）与 /redoc。
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import store
from app.api.routers_tasks import router as tasks_router
from app.config import get_settings
from app.framework import registry

app = FastAPI(
    title="选品与询价 Agent",
    description="ERP 对接的多 Agent 服务：任务接收 → 识别 → 分发(选品/报价) → 结构化结果 → 回写 ERP",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(tasks_router)


@app.on_event("startup")
def _startup() -> None:
    get_settings()
    store.init_db()


@app.get("/api/health", tags=["health"])
def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "llm_enabled": s.llm_enabled,
        "aoxia_enabled": s.aoxia_enabled,
        "erp_enabled": s.erp_enabled,
        "agents": registry.registered_types(),
        "products_in_db": store.count_products(),
    }


@app.get("/", tags=["health"])
def root() -> dict:
    return {"service": "product-sourcing-agent", "docs": "/docs", "health": "/api/health"}
