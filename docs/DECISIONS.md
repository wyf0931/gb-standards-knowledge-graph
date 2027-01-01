# DECISIONS — 架构决策记录（ADR）

> 格式：每条记录 背景 / 决策 / 备选与否决理由 / 影响面 / 演进触发器。新决策追加在文末，不删旧条目。

---

## ADR-001 目录结构重整：产物按「类型 → 数据集」两级收敛（2027-01-01）

### 背景

仓库根目录此前把 4 套数据集的数据、4 套抓取日志、运行时日志、分析产物、QA 报告、外部原始数据
全部平铺在一起（`data/` `data_recommended/` `data_guidance/` `data_plan/` `logs/` `logs_*` `serve.log`
`analysis_out/` `iso_deliverables_metadata.*` `QA_REPORT*.md` `research/`），
无法一眼判断「哪些是源码、哪些是产物」，新增第 5 套数据集时还要再复制一遍平铺命名。

### 决策

采用**两级收敛**，第一级按产物类型、第二级按数据集：

```
data/<dataset>/{pages/, *_all.{json,csv}, graph.sqlite}   # 数据集产物，全部 gitignore
data/raw/iso/                                             # 外部参照原始数据
logs/<dataset>/{fetch.log, failed_pages.json, ...}       # 抓取日志
logs/{serve.log, qa/, mining/}                            # 服务 / QA / 挖掘日志
analysis/*.json                                           # 挖掘原始结果（原 analysis_out/）
docs/{qa/, datasets/, research/, audit/}                  # 报告、数据集文档、调研、审计截图
bin/{ops.sh, build_json.sh}                               # 可执行入口
scripts/{probe_caps.py, verify_plan.py}                   # 一次性/独立复核脚本
```

### 备选与否决

| 备选 | 否决理由 |
|---|---|
| 保持平铺，仅把 `logs*` 改名 | 只解决一半问题：`data_*` 仍平铺，第 5 套数据集照样要加顶层目录 |
| 把 Python 入口脚本迁入 `src/gbkg/` 包 | 外部契约会断：MCP 客户端配置指向 `mcp_server.py` 路径，`pyproject` 明示 `package = false`；收益（导入路径更规范）不抵破坏面。见「演进触发器」 |
| 把数据目录挂到 `~/.cache` 或外部存储 | 增加环境耦合，破坏「仓库自包含、`git clone` 即可重建」的既有约定 |

### 影响面

- 路径定义集中在 4 处 `DATASETS` 表（`fetch_gb.py` / `build_graph.py` / `kg_core.py` / `mining/queries.py`）
  与 2 个 shell 入口（`bin/ops.sh` / `bin/build_json.sh`）；文档与测试同步更新。
- **对外契约不变**：`/api/*` 路径与参数、CLI 子命令、MCP 工具名与 `mcp_server.py` 位置均未改动。
- 数据集/日志产物目录整体 gitignore，README 例外放行（`data/*` + `!data/README.md`）。

### 演进触发器（何时升级到包结构）

满足任一条件再考虑把入口脚本迁入 `src/gbkg/`：

1. 需要发布为可安装包（`pip install` / 被其他项目 import）；
2. 模块数量 > 10 个或出现循环依赖；
3. 需要第二套可执行入口（如 Web 之外的长期守护进程）。

---

## ADR-002 迁入 `src/` 包结构（2027-01-01）

### 背景

ADR-001 之后仓库根目录仍是「脚本集合」：`fetch_gb.py` / `build_graph.py` / `serve.py` /
`kg_cli.py` / `mcp_server.py` / `kg_core.py` / `mining/` 平铺，导入靠 `sys.path` 注入，
`pyproject.toml` 明示 `package = false`。项目尚未对外发布服务、无外部用户依赖这些路径，
此时迁入标准包结构成本最低。

### 决策

采用 **src 布局 + 可编辑安装 + 控制台脚本**：

```
src/gbkg/
  paths.py            项目根与产物目录解析（GBKG_ROOT 可覆盖）
  core.py             只读查询核心（SSOT）
  serve.py / cli.py / mcp.py
  pipeline/{fetch,build_graph,export_plan}.py
  mining/{queries,report}.py
```

- `pyproject.toml` 增加 `[build-system] hatchling`、`[tool.uv] package = true`、
  `[project.scripts]`：`gbkg` / `gbkg-serve` / `gbkg-mcp` / `gbkg-fetch` / `gbkg-graph` /
  `gbkg-export-plan` / `gbkg-report`。
- 产物目录（`data/` `logs/` `analysis/` `docs/` `web/`）**位置不变**，由 `gbkg.paths` 统一解析，
  存量数据与脚本不受影响。
- `web/` 保持仓库根（前端静态资源，无构建链）；`bin/`、`scripts/`、`tests/` 保持仓库根。

### 备选与否决

| 备选 | 否决理由 |
|---|---|
| 保持根目录脚本 + 仅加 `PYTHONPATH=src` | 需要每个入口手工设环境变量，`gbkg-*` 控制台脚本不可用，等于没解决 |
| 单个 `gbkg` 命令承载全部子命令（含 serve/fetch） | 查询 CLI 已有 9 个子命令，再塞运维/数据侧子命令会让 `--help` 与退出码契约膨胀；控制台脚本更清晰 |
| 把 `web/` 也打进包 | 无构建链、需直接改文件，放包内反而增加定位成本；静态资源留在仓库根更直观 |

### 影响面

- 入口调用方式变化（`uv run gbkg-serve` 等）；`bin/ops.sh` 改为 `python -m gbkg.serve`。
- `tests/` 改为 `python -m gbkg.cli` / `-m gbkg.mcp` 子进程调用 + `from gbkg import core`。
- `docs/qa/QA_REPORT*.md` 为历史留档，保留当时的命令原文不改。
- 数据路径解析：`GBKG_ROOT` 环境变量 > 源码树（`parents[2]`）> 当前工作目录。

### 演进触发器

1. 需要对外分发（wheel / Docker）时，把 `web/` 一并打进包并在 `paths.py` 用 `importlib.resources` 解析；
2. 需要多入口子命令聚合（如 `gbkg ops start`）时，再引入 `gbkg/__main__.py` 分派。
