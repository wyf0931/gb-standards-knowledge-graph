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
