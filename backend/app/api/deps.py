"""API 公共依赖：可选服务鉴权（需求 6.2 安全性）。

设置 SERVICE_API_KEY 后，所有业务接口须携带请求头 ``X-API-Key``；
未设置时不做校验（联调前本地自测友好）。
"""
from __future__ import annotations

from fastapi import Header, HTTPException

from app.config import get_settings


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = get_settings().service_api_key
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="无效或缺失 X-API-Key")
