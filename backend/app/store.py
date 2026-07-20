"""持久化层（零依赖：标准库 sqlite3）。

承载需求 6.1 的「数据库」职责：任务数据、报价结果、选品结果、模型调用记录、
异常/接口/任务日志、人工修改记录、产品库、案例库（Memory）。
全部为同步实现，FastAPI 端点以线程池方式调用，简单稳健、可追溯（需求 7.x）。
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from app.config import get_settings


def _now() -> float:
    return time.time()


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    s = get_settings()
    conn = sqlite3.connect(s.db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id     TEXT PRIMARY KEY,
    task_type   TEXT NOT NULL,
    status      TEXT NOT NULL,
    payload     TEXT,
    result      TEXT,
    error       TEXT,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS logs (
    id          TEXT PRIMARY KEY,
    task_id     TEXT,
    log_type    TEXT NOT NULL,          -- task / interface / exception
    stage       TEXT,
    level       TEXT,                   -- info / warn / error
    message     TEXT,
    data        TEXT,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id              TEXT PRIMARY KEY,
    task_id         TEXT,
    agent           TEXT,
    stage           TEXT,
    model           TEXT,
    mode            TEXT,               -- llm / mock
    input_summary   TEXT,
    output_raw      TEXT,
    elapsed_ms      INTEGER,
    created_at      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    sku                 TEXT PRIMARY KEY,
    product_title_en    TEXT,
    product_title_cn    TEXT,
    product_images      TEXT,
    created_at          REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_cases (
    id              TEXT PRIMARY KEY,
    agent           TEXT,
    cache_key       TEXT,
    input_summary   TEXT,
    output_json     TEXT,
    created_at      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS manual_edits (
    id          TEXT PRIMARY KEY,
    task_id     TEXT,
    field       TEXT,
    old_value   TEXT,
    new_value   TEXT,
    editor      TEXT,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_logs_task ON logs(task_id);
CREATE INDEX IF NOT EXISTS idx_llm_task ON llm_calls(task_id);
CREATE INDEX IF NOT EXISTS idx_mem_key  ON memory_cases(agent, cache_key);
"""


def init_db() -> None:
    with _conn() as c:
        c.executescript(_SCHEMA)


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------
def create_task(task_type: str, payload: dict, task_id: Optional[str] = None) -> str:
    tid = task_id or new_id("task_")
    now = _now()
    with _conn() as c:
        c.execute(
            "INSERT INTO tasks(task_id,task_type,status,payload,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?)",
            (tid, task_type, "received", json.dumps(payload, ensure_ascii=False), now, now),
        )
    return tid


def update_task(task_id: str, *, status: Optional[str] = None,
                result: Optional[dict] = None, error: Optional[str] = None) -> None:
    sets, vals = [], []
    if status is not None:
        sets.append("status=?"); vals.append(status)
    if result is not None:
        sets.append("result=?"); vals.append(json.dumps(result, ensure_ascii=False))
    if error is not None:
        sets.append("error=?"); vals.append(error)
    sets.append("updated_at=?"); vals.append(_now())
    vals.append(task_id)
    with _conn() as c:
        c.execute(f"UPDATE tasks SET {','.join(sets)} WHERE task_id=?", vals)


def get_task(task_id: str) -> Optional[dict]:
    with _conn() as c:
        row = c.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    for k in ("payload", "result"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (TypeError, ValueError):
                pass
    return d


def list_tasks(limit: int = 50, offset: int = 0, *,
               task_type: Optional[str] = None,
               status: Optional[str] = None) -> dict:
    """任务列表：支持按类型/状态过滤 + 分页，返回 {total, tasks}。"""
    where, vals = [], []
    if task_type:
        where.append("task_type=?"); vals.append(task_type)
    if status:
        where.append("status=?"); vals.append(status)
    cond = (" WHERE " + " AND ".join(where)) if where else ""
    with _conn() as c:
        total = c.execute(f"SELECT COUNT(*) FROM tasks{cond}", vals).fetchone()[0]
        rows = c.execute(
            f"SELECT task_id,task_type,status,error,created_at,updated_at FROM tasks{cond}"
            " ORDER BY created_at DESC LIMIT ? OFFSET ?", (*vals, limit, offset)
        ).fetchall()
    return {"total": total, "tasks": [dict(r) for r in rows]}


# ---------------------------------------------------------------------------
# 日志（任务 / 接口 / 异常）—— 需求 2.1 + 7.x
# ---------------------------------------------------------------------------
def log_event(task_id: Optional[str], log_type: str, message: str, *,
              stage: str = "", level: str = "info", data: Any = None) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO logs(id,task_id,log_type,stage,level,message,data,created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (new_id("log_"), task_id, log_type, stage, level, message,
             json.dumps(data, ensure_ascii=False) if data is not None else None, _now()),
        )


def get_logs(task_id: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM logs WHERE task_id=? ORDER BY created_at ASC", (task_id,)
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d.get("data"):
            try:
                d["data"] = json.loads(d["data"])
            except (TypeError, ValueError):
                pass
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# AI 调用日志 —— 需求 7.3：模型名称/版本/输入摘要/输出/时间
# ---------------------------------------------------------------------------
def log_llm_call(task_id: Optional[str], agent: str, stage: str, model: str,
                 mode: str, input_summary: str, output_raw: str, elapsed_ms: int) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO llm_calls(id,task_id,agent,stage,model,mode,input_summary,"
            "output_raw,elapsed_ms,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (new_id("llm_"), task_id, agent, stage, model, mode,
             input_summary[:2000], output_raw[:8000], elapsed_ms, _now()),
        )


def get_llm_calls(task_id: str) -> list[dict]:
    """查询某任务的全部 AI 调用记录（需求 7.3 可追溯性）。"""
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM llm_calls WHERE task_id=? ORDER BY created_at ASC", (task_id,)
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 产品库 —— 需求 3.5
# ---------------------------------------------------------------------------
def upsert_product(sku: str, title_en: str, title_cn: str, images: list[str]) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO products(sku,product_title_en,product_title_cn,product_images,created_at)"
            " VALUES(?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET"
            " product_title_en=excluded.product_title_en,"
            " product_title_cn=excluded.product_title_cn,"
            " product_images=excluded.product_images",
            (sku, title_en, title_cn, json.dumps(images, ensure_ascii=False), _now()),
        )


def all_products() -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM products").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["product_images"] = json.loads(d["product_images"] or "[]")
        except (TypeError, ValueError):
            d["product_images"] = []
        out.append(d)
    return out


def count_products() -> int:
    with _conn() as c:
        return c.execute("SELECT COUNT(*) FROM products").fetchone()[0]


# ---------------------------------------------------------------------------
# 案例库 Memory —— 需求 5.4
# ---------------------------------------------------------------------------
def save_case(agent: str, cache_key: str, input_summary: str, output: dict) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO memory_cases(id,agent,cache_key,input_summary,output_json,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (new_id("case_"), agent, cache_key, input_summary,
             json.dumps(output, ensure_ascii=False), _now()),
        )


def find_case(agent: str, cache_key: str) -> Optional[dict]:
    with _conn() as c:
        row = c.execute(
            "SELECT output_json FROM memory_cases WHERE agent=? AND cache_key=?"
            " ORDER BY created_at DESC LIMIT 1", (agent, cache_key)
        ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["output_json"])
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 人工修改记录 —— 需求 6.1
# ---------------------------------------------------------------------------
def log_manual_edit(task_id: str, field_name: str, old: Any, new: Any, editor: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO manual_edits(id,task_id,field,old_value,new_value,editor,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (new_id("edit_"), task_id, field_name, json.dumps(old, ensure_ascii=False),
             json.dumps(new, ensure_ascii=False), editor, _now()),
        )


def get_manual_edits(task_id: str) -> list[dict]:
    """查询某任务的人工修改记录（审计留痕）。"""
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM manual_edits WHERE task_id=? ORDER BY created_at ASC", (task_id,)
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("old_value", "new_value"):
            if d.get(k):
                try:
                    d[k] = json.loads(d[k])
                except (TypeError, ValueError):
                    pass
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# 运行统计 —— 需求 7.1（回写成功率 / 任务处理情况一目了然）
# ---------------------------------------------------------------------------
def stats() -> dict:
    """服务运行统计：任务量、按状态/类型分布、回写成功率、LLM 调用概况。"""
    with _conn() as c:
        total = c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        by_status = {r["status"]: r["n"] for r in c.execute(
            "SELECT status, COUNT(*) AS n FROM tasks GROUP BY status")}
        by_type = {r["task_type"]: r["n"] for r in c.execute(
            "SELECT task_type, COUNT(*) AS n FROM tasks GROUP BY task_type")}
        llm_by_mode = {r["mode"]: r["n"] for r in c.execute(
            "SELECT mode, COUNT(*) AS n FROM llm_calls GROUP BY mode")}
        avg_llm_ms = c.execute(
            "SELECT AVG(elapsed_ms) FROM llm_calls").fetchone()[0]
        exceptions = c.execute(
            "SELECT COUNT(*) FROM logs WHERE log_type='exception'").fetchone()[0]
    done = by_status.get("done", 0)
    wb_failed = by_status.get("writeback_failed", 0)
    attempted = done + wb_failed
    return {
        "tasks_total": total,
        "tasks_by_status": by_status,
        "tasks_by_type": by_type,
        "writeback_success_rate": (round(done / attempted, 4) if attempted else None),
        "llm_calls_by_mode": llm_by_mode,
        "llm_avg_elapsed_ms": round(avg_llm_ms, 1) if avg_llm_ms is not None else None,
        "exception_logs": exceptions,
    }


# 模块导入即确保表存在：不依赖框架 startup 钩子，脚本 / 测试 / API 任一入口都安全。
init_db()
