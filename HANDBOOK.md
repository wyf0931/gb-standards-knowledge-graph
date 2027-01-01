# HANDBOOK — 国家标准知识图谱（GB Standards Knowledge Graph）

> 本文件是全 Agent 团队共享上下文的**唯一入口**。任何 Agent 开工前先读本文件与 `PROGRESS.md`，再按需读 `USER_STORIES.md` / `RAID.md`。

## 1. 项目是什么

面向「国家标准（强制性 / 推荐性 / 指导性技术文件）」的可离线知识图谱：

1. `src/gbkg/pipeline/fetch.py` 抓取全国标准信息公共服务平台数据（curl_cffi，支持断点续跑）；
2. `bin/build_json.sh`（jq）合并去重为全量 JSON / CSV；
3. `src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py` 从 JSON 构建 SQLite 属性图（`nodes` / `edges` / `meta` 三表）；
4. `src/gbkg/serve.py` + `web/`（本地 Cytoscape.js）提供交互式图谱探索网页与 `/api/*` 查询接口。

**当前用户痛点（2026-12 立项背景）**：① UI 黑黢黢一片、视觉疲劳，未达国际顶尖水准；② 拖拽节点时关联节点与属性不跟随，像「定死」；③ 无对外能力面（MCP / CLI），其他 Agent 无法复用图谱；④ 缺少自动化的数据挖掘与商业价值探索。

## 2. 技术栈

- Python **3.13**（`uv` 管理，`.venv`，唯一第三方依赖 `curl_cffi`）
- SQLite 属性图：`nodes(id, type, label, props JSON)` / `edges(src, dst, type, props JSON)` / `meta(key, value JSON)`
- 后端：Python 标准库 HTTP 服务（无框架）
- 前端：原生 HTML/CSS/JS + 本地 `web/vendor/cytoscape.min.js`（3.30.4），**无前端构建步骤、无 CDN**

## 3. 如何启动 / 验证

| 场景 | 命令 |
|---|---|
| 后台启动（推荐） | `bin/ops.sh start`（默认 `127.0.0.1:8765`，compulsory） |
| 换端口 / 数据集 | `bin/ops.sh start -p 9000 --dataset recommended --open` |
| 状态（0=运行 / 3=未运行） | `bin/ops.sh status` |
| 停止 / 重启 | `bin/ops.sh stop` / `bin/ops.sh restart` |
| 前台启动 | `uv run gbkg-serve --open` |
| 健康检查 | `curl -fsS http://127.0.0.1:8765/api/health` |
| 重建图库 | `uv run gbkg-graph [--dataset compulsory\|recommended\|guidance\|all]` |
| 抓取 / 合并 | `env -u http_proxy -u https_proxy -u all_proxy uv run gbkg-fetch` → `./bin/build_json.sh` |
| 计划数据集 | `... .venv/bin/gbkg-fetch --dataset plan --workers 2 --min-interval 1.2` → `./bin/build_json.sh --dataset plan` → `.venv/bin/gbkg-export-plan`（说明见 `docs/datasets/plan.md`） |
| 依赖同步 | `uv sync`（改依赖只改 `pyproject.toml`） |

> 抓取需直连（代理会打断 TLS）；平台限频，建议 `--workers 2 --min-interval 1.5`。
> 网页必须经 `src/gbkg/serve.py` 打开，直接双击 `index.html` 无法取数。

## 4. 关键路径

```
src/gbkg/                    Python 包（uv 可编辑安装；控制台脚本见 pyproject [project.scripts]）
  paths.py                   项目根 / data / logs / docs / analysis / web 路径解析（GBKG_ROOT 可覆盖）
  core.py                    只读查询核心（HTTP / CLI / MCP 共用 SSOT）
  serve.py                   本地 HTTP 服务 + /api/* 查询（gbkg-serve）
  cli.py                     查询命令行 9 子命令（gbkg）
  mcp.py                     MCP stdio server 8 工具（gbkg-mcp）
  pipeline/fetch.py          分页抓取（gbkg-fetch）
  pipeline/build_graph.py    全量 JSON → SQLite 属性图（gbkg-graph）
  pipeline/export_plan.py    plan 数据集后处理（gbkg-export-plan）
  mining/queries.py          只读分析查询层
  mining/report.py           挖掘报告生成（gbkg-report）

bin/ops.sh                   启停 / 状态 / 健康检查
bin/build_json.sh            jq 合并去重（按数据集）
web/index.html               页面骨架
web/style.css                应用外壳布局（零字面色值，令牌在 tokens.css）
web/app.js                   Cytoscape 交互逻辑（cy 初始化、layout、搜索、面板）
web/vendor/cytoscape.min.js  本地图库（不要改）

data/<dataset>/              数据集产物（gitignore）：compulsory / recommended / guidance / plan
  <dataset>/pages/           分页 JSONL + meta.json
  <dataset>/graph.sqlite     图数据库（plan 数据集未建图）
data/raw/iso/                外部参照原始数据（一次性导出）
logs/<dataset>/              抓取日志：fetch.log / failed_pages.json / fetch_errors.jsonl
logs/serve.log               服务输出（bin/ops.sh 启动）
logs/qa/                     QA 核验证据
analysis/                    挖掘原始结果 JSON

docs/                        全部文档
  DESIGN.md / DESIGN_SYSTEM.md     设计规范（v2 为唯一事实源，v1 已废弃）
  MCP_CLI.md / DECISIONS.md        对外能力说明 / 架构决策记录
  BUSINESS_INSIGHTS.md             商业价值洞察报告
  datasets/plan.md                  plan 数据集说明与核验
  qa/QA_REPORT*.md                 QA 验收报告
  audit/ research/                 审计截图与调研
```

> 目录约定与重整理由见 `docs/DECISIONS.md`（ADR-001 目录收敛、ADR-002 src 包结构）。

## 5. 三个数据集（互不混合，各自独立图库）

| `--dataset` | 类型 | 标准数 | 节点 / 边 | SQLite |
|---|---|---:|---|---|
| `compulsory`（默认） | 强制性 / 现行 | 1,971 | 24,956 / 40,053 | `data/compulsory/graph.sqlite` |
| `recommended` | 推荐性 / 现行 | 46,036 | 372,771 / 995,560 | `data/recommended/graph.sqlite` |
| `guidance` | 指导性技术文件 / 现行 | 943 | 19,168 / 31,432 | `data/guidance/graph.sqlite` |
| `plan`（第 4 套，独立不合并） | 国家标准计划 / 全部状态 | 77,814 | —（未建图） | `data/plan/`（JSON + CSV + manifest） |

节点类型：`standard` / `organization` / `draft_unit` / `person` / `ics`。
边类型：`ADMINISTERED_BY`、`OVERSEEN_BY`、`DRAFTED_BY_UNIT`、`DRAFTED_BY_PERSON`、`CLASSIFIED_AS`、`ICS_CHILD_OF`；网页全景另有 `ORG_ICS`、`ORG_ORG`。

## 6. 现有 API 面（对外能力面的基线）

`/api/health`、`/api/datasets`、`/api/stats`、`/api/search?q=&type=&limit=`、`/api/node?id=`、`/api/expand?id=&limit=`、`/api/overview?mode=org-ics|org&min_weight=&limit=`。
除 `health` / `datasets` 外均接受 `?dataset=`，未知数据集 400、未构建 404。

## 7. 团队角色与分工

| 角色 | 职责 | 产物 |
|---|---|---|
| Chief of Staff / 总参 | 分诊、跨 Epic 排期、升级裁决 | 分诊指令 |
| Product Manager | 价值判断、范围与优先级、商业洞察口径 | PRD、机会记录 |
| Project Manager（本 Agent） | 故事拆解、验收标准、进度账本、RAID、FinOps | `HANDBOOK.md` / `USER_STORIES.md` / `PROGRESS.md` / `RAID.md` |
| UI/UX Designer | 视觉与交互规范（配色、层级、密度、空态、微交互、拖拽反馈） | 设计规范、走查清单 |
| coder | 实现代码 | 代码变更 + 自测证据 |
| QA & Eval Engineer | 验收证据落盘（对比度审计、拖拽回归、CLI/MCP 冒烟、分析复跑） | `docs/qa/QA_REPORT.md`、截图、日志 |

## 8. 约定（硬约束）

1. **只读 DB**：任何分析 / 对外能力面默认以**只读方式**打开 `*.sqlite`（`mode=ro` URI），不得写入 `data/*/graph.sqlite`；重建图库只经 `src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py`（原子替换）。
2. **不写凭据 / 隐私**：任何文档、日志、代码、提交中不得出现 API Key、Token、代理地址、内网路径；`person` 节点数据按源平台公开字段使用。
3. **零重跑纪律**：状态更新只认已落盘证据，不接受「快好了 / 90%」。
4. **不新增前端构建链**：保持原生 HTML/CSS/JS，无 npm 构建。
5. **不破坏现有 API 契约**：`/api/*` 路径、参数、错误码为兼容面；新增能力走新增路径。
6. **量化门禁必须可溯源**：任何阈值须写明来源（误差预算 / 基线+Headroom / 同口径参考 / 相对回归），无基线时标 `[Hypothesis / 待校准]`。
7. **单一写入者**：`PROGRESS.md` 仅由 Project Manager 写入。

## 9. 构建 / 验证命令速查

```bash
uv sync                                        # 环境
bin/ops.sh start && bin/ops.sh status          # 起服务
curl -fsS 'http://127.0.0.1:8765/api/stats' | head -c 400
bin/ops.sh stop
# 数据重建（仅在需要时）
uv run gbkg-graph --dataset compulsory
```
