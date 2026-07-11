"""大模型客户端（OpenAI 兼容，默认 DeepSeek；可切换）。

需求 5/6.2 关键点：
- 模型可配置、可切换（base_url / model 走配置）；
- 输出必须为结构化 JSON（``chat_json``）；
- 支持失败重试（SDK 网络重试 + 应用层 JSON 重试）；
- 记录每次调用日志（由调用方拿 ``LLMResult`` 元数据写入 store.log_llm_call）；
- 敏感字段脱敏后再发送（``mask_payload``）；
- 没有 key 或调用失败时，回退到 mock_fn（确定性规则），保证离线可跑。
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from app.config import get_settings


@dataclass
class LLMResult:
    data: dict
    raw: str = ""
    model: str = ""
    mode: str = "mock"          # llm / mock
    elapsed_ms: int = 0
    input_summary: str = ""
    error: str = ""


MaskFields = tuple[str, ...]


def mask_value(val: Any) -> str:
    s = str(val)
    if len(s) <= 6:
        return "***"
    return s[:3] + "***" + s[-2:]


def mask_payload(payload: dict, fields: Optional[MaskFields] = None) -> dict:
    """返回脱敏后的浅拷贝（需求 6.2：敏感字段脱敏后再发送给模型）。"""
    fields = fields or get_settings().mask_fields
    masked = dict(payload)
    for f in fields:
        if f in masked and masked[f] not in (None, ""):
            masked[f] = mask_value(masked[f])
    return masked


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def parse_json(text: str) -> Any:
    cleaned = _strip_fence(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if m:
            return json.loads(m.group(0))
        raise


def _call_openai(system: str, user: str) -> tuple[dict, str, str]:
    """真实模型调用；返回 (data, raw, model)。异常向上抛由 chat_json 兜底。"""
    from openai import OpenAI  # 延迟导入：mock 模式无需安装

    s = get_settings()
    client = OpenAI(api_key=s.llm_api_key, base_url=s.llm_base_url,
                    timeout=s.llm_timeout_s, max_retries=s.llm_max_retries)
    resp = client.chat.completions.create(
        model=s.llm_model,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user[:60000]}],
        temperature=s.llm_temperature,
        response_format={"type": "json_object"},
    )
    raw = resp.choices[0].message.content or "{}"
    return parse_json(raw), raw, s.llm_model


def chat_json(system: str, user: str, *,
              mock_fn: Optional[Callable[[], dict]] = None,
              input_summary: str = "") -> LLMResult:
    """结构化 JSON 调用，带重试与 mock 兜底。

    - 配了 key：先真实调用（含一次应用层 JSON 重试）；失败且允许 mock → 回退。
    - 没配 key：允许 mock → 直接走 mock_fn；否则报错。
    """
    s = get_settings()
    t0 = time.monotonic()
    summary = input_summary or (user[:300])

    if s.llm_enabled:
        last_err: Optional[Exception] = None
        for attempt in range(2):
            try:
                data, raw, model = _call_openai(system, user)
                return LLMResult(data=data, raw=raw, model=model, mode="llm",
                                 elapsed_ms=int((time.monotonic() - t0) * 1000),
                                 input_summary=summary)
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        if mock_fn is not None and s.allow_mock_llm:
            data = mock_fn()
            return LLMResult(data=data, raw=json.dumps(data, ensure_ascii=False),
                             model="mock", mode="mock",
                             elapsed_ms=int((time.monotonic() - t0) * 1000),
                             input_summary=summary, error=str(last_err))
        raise RuntimeError(f"LLM 调用失败且未启用 mock 兜底: {last_err}")

    if mock_fn is not None and s.allow_mock_llm:
        data = mock_fn()
        return LLMResult(data=data, raw=json.dumps(data, ensure_ascii=False),
                         model="mock", mode="mock",
                         elapsed_ms=int((time.monotonic() - t0) * 1000),
                         input_summary=summary)
    raise RuntimeError("未配置 LLM_API_KEY 且未启用 mock；无法调用模型")
