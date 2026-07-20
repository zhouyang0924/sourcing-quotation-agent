# 选品与询价 Agent

> 可与 ERP 对接的多 Agent 服务：**任务接收 → 识别任务类型 → 分发对应 Agent（选品 / 报价）→ 结构化结果 → 回写 ERP**，全程留痕。
> 按需求说明书实施顺序落地：**先搭框架 → 优先选品 Agent → 接入报价 Agent**。

本项目复用本仓库既有资产的成熟范式：
- `agent_factory/`：Prompt + Rules + 结构化 JSON 输出 + mock 兜底；
- `*-analyzer/`：配置化 LLM 客户端（OpenAI 兼容）+ 失败重试 + 数据库留痕。

外部接口（遨虾 / ERP / 大模型）凭证按需求 §8.2 由甲方后续提供，因此全部采用
**「适配器 + mock 兜底」**：未配置凭证时离线全流程可跑，配置后即切真实接口。

---

## 1. 快速开始（零依赖，无需任何 API Key）

```bash
cd product-sourcing-agent

# 1) 离线演示：选品 4 种结局 + 报价全流程
python run_demo.py

# 2) 离线自检（pytest；核心逻辑全部 mock，可断网跑）
cd backend && python -m pytest -q
```

启动 HTTP 服务（需要 `pip install -r requirements.txt`）：

```bash
cd product-sourcing-agent/backend
uvicorn app.api.main:app --host 0.0.0.0 --port 8000
# 打开 http://localhost:8000/docs 查看交互式 API 文档
```

用真模型：复制 `.env.example` 为 `.env`，填 `LLM_API_KEY`（DeepSeek/OpenAI 兼容）。

---

## 2. 架构（需求 6.1）

```
ERP ──push──▶  POST /api/tasks
                    │
            ┌───────▼────────┐
            │   Dispatcher    │  识别任务类型 + 异常兜底 + 留痕
            └───────┬────────┘
          selection │ quotation
        ┌───────────▼──────────┐
        │   Agent Registry      │  可扩展更多 Agent
        └───┬───────────────┬──┘
   ┌────────▼───┐     ┌─────▼─────────┐
   │ 选品 Agent │     │  报价 Agent    │   每个 Agent =
   │ 三轮工作流 │     │  遨虾询盘流水线 │   Prompt+Rules+Tool+Memory+Workflow
   └────┬───────┘     └─────┬─────────┘
        │  结构化 JSON       │
        └─────────┬─────────┘
            ┌─────▼─────┐
            │ ERP 回写   │  + SQLite 留痕(任务/接口/异常/AI 调用/人工修改)
            └───────────┘
```

目录：

```
backend/app/
  config.py            集中配置（LLM/遨虾/ERP/脱敏/重试，全部可env覆盖）
  schemas.py           ERP 输入输出字段 + 映射 + 校验（3.3/3.4/3.5/4.6/4.7）
  llm.py               OpenAI 兼容客户端 + 脱敏 + JSON 解析 + 重试 + mock 兜底
  store.py             SQLite：任务/日志/AI调用/产品库/案例库/人工修改
  prompts/             各 Agent 角色 Prompt（可外部维护，5.1）
  rules/               业务规则库（含版本号，5.2）
  tools/               产品库查重 / ERP / 遨虾 适配器（5.3）
  agents/              BaseAgent + 选品 + 报价（5.x）
  framework/           registry + dispatcher（2.1）
  api/                 FastAPI 路由（6.1）
```

## 3. 选品 Agent 三轮工作流（需求 3）

1. **首轮**：输入校验 → AI 产品识别（中/英名、类目、用途、卖点）→ 产品库查重。
   命中同款 → `不建议开发`（否决轮=1，标注匹配 SKU）。
2. **次轮**：分层风险扫描（合规 / 知识产权 / 安全，任一命中即终止）→ `不建议开发`（否决轮=2）。
3. **三轮**：市场评估（需求真实性 / 竞争格局 / 周期趋势 / 物流成本）→ `建议开发 / 谨慎开发 / 不建议开发`。

每轮写任务日志；所有「不建议开发」必带可回溯依据与否决轮次（3.2(3)/7.3）。

## 4. 报价 Agent 流水线（需求 4）

提交遨虾询盘 → 取回所有供应商报价 → 结构化解析与字段映射 → 有效性判定
（有效 / 不完整 / 无效）→ 最优报价筛选 → 汇总输出；无有效供应商时回写空值 + 状态 + 原因。

## 5. 能力配置（需求 5）

| 能力 | 实现位置 |
|---|---|
| Prompt / 角色设定（可维护，不写死） | `app/prompts/*.txt` |
| Rules / 业务规则库（可版本管理） | `app/rules/*.py`（含 `VERSION`） |
| Tool / Skill 调用 + 失败处理 | `app/tools/*.py`（重试 + mock 兜底 + 日志） |
| Memory / 案例库 | `store.save_case / find_case` |
| Workflow / 流程控制（每步留痕） | `agents/*.py` + `store.log_event` |
| 结构化输出与校验 | `schemas.py`（`to_erp_dict` / `from_dict`） |

模型可配置/可切换、失败重试、每次调用记录日志、敏感字段脱敏后再发送 → 见 `config.py` + `llm.py`（需求 6.2）。

## 6. API（需求 6.1 / 7.1）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/tasks` | ERP 任务接收（识别→分发→回写）；`?mode=async` 立即返回 task_id 后台处理 |
| POST | `/api/tasks/batch` | 批量任务接收（逐条落库后台处理） |
| GET | `/api/tasks` | 任务列表（`task_type` / `status` 过滤 + `limit` / `offset` 分页） |
| GET | `/api/tasks/{id}` | 任务状态与结构化结果 |
| GET | `/api/tasks/{id}/logs` | 任务/接口/异常日志 |
| GET | `/api/tasks/{id}/llm-calls` | AI 调用日志（模型/模式/输入摘要/输出/耗时） |
| POST | `/api/tasks/{id}/retry` | 重试失败/回写失败任务（复用原 payload 与 task_id） |
| PATCH | `/api/tasks/{id}/result` | 人工修改结果字段（旧值/新值/修改人全留痕） |
| GET | `/api/tasks/{id}/edits` | 人工修改历史（审计追溯） |
| GET | `/api/stats` | 运行统计（任务量/状态分布/回写成功率/LLM 调用/异常数） |
| POST | `/api/products/seed` | 导入产品库 |
| GET | `/api/products` | 产品库查询 |
| GET | `/api/rules` | 规则库版本与条目概览 |
| GET | `/api/agents` | 已注册 Agent |
| GET | `/api/health` | 健康检查（不受鉴权限制） |

> 安全：`.env` 设置 `SERVICE_API_KEY` 后，所有 `/api/*` 业务接口须携带请求头
> `X-API-Key`（健康检查除外）；不设置则不校验，便于联调前自测。

示例：

```bash
# 同步：阻塞至处理完成，直接返回结构化结果
curl -X POST http://localhost:8000/api/tasks -H "Content-Type: application/json" \
  -d @samples/selection_task.json

# 异步：立即返回 task_id，之后轮询查询
curl -X POST "http://localhost:8000/api/tasks?mode=async" -H "Content-Type: application/json" \
  -d @samples/quotation_task.json
curl http://localhost:8000/api/tasks/<task_id>

# 人工修改（留痕）
curl -X PATCH http://localhost:8000/api/tasks/<task_id>/result \
  -H "Content-Type: application/json" \
  -d '{"fields": {"suggested_price": 18.8}, "editor": "buyer-01"}'
```

## 7. 验收对照（需求 7）

| 验收项 | 落地 |
|---|---|
| ERP 任务接收接口 | `POST /api/tasks` + `dispatcher.dispatch` |
| 任务类型识别 | `dispatcher.identify_task_type`（显式 + 启发式） |
| Agent 分发逻辑 | `framework/registry` |
| 结构化输出 | `schemas.*.to_erp_dict()`（JSON） |
| ERP 回写 | `tools/erp_client.writeback`（重试）+ `/api/stats` 回写成功率 |
| 异常日志/重试/提示 | `store.log_event` + 适配器重试 + `POST /api/tasks/{id}/retry` |
| 可追溯性 | `logs` / `llm_calls` / `manual_edits` 表 + 否决轮次 + 依据 |
| AI 调用日志 | `store.log_llm_call` + `GET /api/tasks/{id}/llm-calls` |
| 离线自检 | `python -m pytest`（mock，无需 key） |

## 8. 扩展新 Agent

实现 `BaseAgent` 子类（设置 `name` / `task_type` 与 `run()`），在 `framework/registry.py`
`register(YourAgent())` 即可，框架其余部分无需改动（需求 2.1 可扩展）。

## 9. 责任边界

服务商已落地：框架 + 选品 Agent + 报价 Agent + 大模型/遨虾/ERP 封装 + 结构化 JSON +
错误日志/重试/异常提示 + API/部署/数据库文档。待甲方提供（§8.2）：ERP 联调环境、
样例数据、遨虾企业版 API 权限与费用——届时在 `.env` 填入凭证即从 mock 切真实接口。
