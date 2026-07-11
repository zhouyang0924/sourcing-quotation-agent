"""Agent 基类（需求五：能力配置要求）。

把一个 Agent 抽象为 5 件套：
- Prompt / 角色设定：从 prompts/ 目录按文件加载，可外部维护（5.1）；
- Rules / 业务规则库：由各 Agent 引用 rules.* 模块（5.2）；
- Tool / Skill：通过 tools.* 适配器调用外部接口（5.3）；
- Memory / 案例库：store.find_case / save_case（5.4）；
- Workflow：子类在 run() 内按固定步骤编排，每步留痕（5.5）。

并统一封装「带日志与 mock 兜底的结构化 LLM 调用」。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Optional

from app import llm, store
from app.schemas import TaskType

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


class BaseAgent:
    name: str = "base"
    task_type: TaskType = TaskType.UNKNOWN

    def load_prompt(self, filename: str) -> str:
        return (_PROMPTS_DIR / filename).read_text(encoding="utf-8").strip()

    def call_llm(self, task_id: Optional[str], stage: str, system_prompt: str,
                 model_payload: dict, mock_fn: Callable[[], dict],
                 *, mask: bool = True) -> dict:
        """结构化 LLM 调用：脱敏 → 调用(含重试/mock) → 记录 AI 调用日志。"""
        payload = llm.mask_payload(model_payload) if mask else dict(model_payload)
        user = json.dumps(payload, ensure_ascii=False)
        summary = f"{stage}: " + user[:240]
        res = llm.chat_json(system_prompt, user, mock_fn=mock_fn, input_summary=summary)
        store.log_llm_call(task_id, self.name, stage, res.model, res.mode,
                           res.input_summary, res.raw, res.elapsed_ms)
        if res.error:
            store.log_event(task_id, "exception",
                            f"LLM({stage}) 已回退 mock: {res.error}",
                            stage=stage, level="warn")
        return res.data

    def remember(self, cache_key: str, input_summary: str, output: dict) -> None:
        store.save_case(self.name, cache_key, input_summary, output)

    def recall(self, cache_key: str) -> Optional[dict]:
        return store.find_case(self.name, cache_key)

    def run(self, task_id: str, payload: dict) -> dict:  # pragma: no cover - 抽象
        raise NotImplementedError
