"""Agent 注册表（需求 2.1「支持后续扩展更多 Agent」）。

新增 Agent 只需实现 BaseAgent 并在此 register，框架其余部分无需改动。
"""
from __future__ import annotations

from typing import Dict

from app.agents.base import BaseAgent
from app.agents.quotation_agent import QuotationAgent
from app.agents.selection_agent import SelectionAgent
from app.schemas import TaskType

_REGISTRY: Dict[TaskType, BaseAgent] = {}


def register(agent: BaseAgent) -> None:
    _REGISTRY[agent.task_type] = agent


def get_agent(task_type: TaskType) -> BaseAgent | None:
    return _REGISTRY.get(task_type)


def registered_types() -> list[str]:
    return [t.value for t in _REGISTRY]


# 内置注册：选品 + 报价。
register(SelectionAgent())
register(QuotationAgent())
