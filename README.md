# 国家标准（强制性 / 现行）数据抓取与知识图谱

> 可复用的方法论笔记（含给 Agent 的复现 Prompt）：[`docs/knowledge-graph-sqlite-notes.md`](docs/knowledge-graph-sqlite-notes.md)

![机构 × ICS 领域全景](docs/screenshot-overview.png)

![标准节点邻居子图](docs/screenshot-node.png)

本项目包含三部分：

1. 抓取全国标准信息公共服务平台「强制性 / 现行」全部 1,971 条国家标准（`src/gbkg/pipeline/fetch.py`）
2. 用 jq 合并去重为全量 JSON / CSV（`bin/build_json.sh`）
3. 从 JSON 构建轻量级图数据库 `data/compulsory/graph.sqlite`，并提供交互式网页探索（`src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py` + `src/gbkg/serve.py` + Cytoscape.js）

## 快速开始

仓库只含代码与文档（`data/`、`logs/`、`analysis/*.json`、`*.sqlite` 等体积大且可由脚本重建的产物已在 `.gitignore` 排除）。从零重建只需四步：

```bash
git clone https://github.com/wyf0931/gb-standards-knowledge-graph.git
cd gb-standards-knowledge-graph
uv sync          # 按 uv.lock 创建 .venv；Python 3.13 由 .python-version 锁定，缺失时自动下载

env -u http_proxy -u https_proxy -u all_proxy uv run gbkg-fetch   # 1. 抓取（~20 页）
./bin/build_json.sh                                                           # 2. jq 合并去重
uv run gbkg-graph                                              # 3. 建 SQLite 属性图
uv run gbkg-serve --open                                             # 4. 打开 http://127.0.0.1:8765
```

> 未安装 uv：`brew install uv` 或 `curl -LsSf https://astral.sh/uv/install.sh | sh`；也可退回 pip：
> `python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt`，再把上文的 `uv run python` 换成 `.venv/bin/python`。
> 推荐性（46,036 条）、指导性技术文件（943 条）、国家标准计划（77,814 条）把 `--dataset` 换成 `recommended` / `guidance` / `plan` 即可。计划数据集（平台的 `tid=1` 页签）说明见 `docs/datasets/plan.md`。

## 1. 抓取与整理

### 数据集（各自独立存放，不合并）

`src/gbkg/pipeline/fetch.py` 按 `--dataset` 分类型抓取，每套数据有独立的页目录、日志目录与全量 JSON：

| `--dataset` | 检⁠索⁠类⁠型 | 分页目录 | 日志目录 | 全量 JSON | 条数 |
|---|---|---|---|---|---:|
| `compulsory`（默认） | 强⁠制⁠性⁠ /⁠ 现⁠行 | `data/compulsory/pages/` | `logs/compulsory/` | `data/compulsory/gb_compulsory_current_all.json` | 1,971 |
| `recommended` | 推⁠荐⁠性⁠ /⁠ 现⁠行 | `data/recommended/pages/` | `logs/recommended/` | `data/recommended/gb_recommended_current_all.json` | 46,036 |
| `guidance` | 指⁠导⁠性⁠技⁠术⁠文⁠件⁠ /⁠ 现⁠行 | `data/guidance/pages/` | `logs/guidance/` | `data/guidance/gb_guidance_current_all.json` | 943 |
| `plan` | 国⁠家⁠标⁠准⁠计⁠划（全⁠部⁠状⁠态） | `data/plan/pages/` | `logs/plan/` | `data/plan/gb_plan_all.json` | 77,814 |

```bash
uv run gbkg-fetch --dataset guidance
./bin/build_json.sh --dataset guidance

# 国家标准计划（tid=1，无类型/状态过滤）：独立目录 data/plan/，不与上面三套合并
env -u http_proxy -u https_proxy -u all_proxy \
  uv run gbkg-fetch --dataset plan --page-size 100 --workers 2 --min-interval 1.2 --jitter 0.3
./bin/build_json.sh --dataset plan
uv run gbkg-export-plan        # -> data/plan/gb_plan_all.csv + manifest.json + docs/datasets/plan-qa.md
```

> 本机若开着代理（`http_proxy`/`https_proxy`），`std.samr.gov.cn` 的 TLS 握手会被中断（SSL_ERROR_SYSCALL）。
> 抓取时请直连：`env -u http_proxy -u https_proxy -u all_proxy uv run gbkg-fetch --dataset guidance`。
> 接口对频率敏感，实测 4 并发 + 0.4s 间隔会返回 403「访问过于频繁」，建议 `--workers 2 --min-interval 1.5`。

> 说明：三套数据集各自独立建图（见下文「构建图数据库」），图数据库与网页均支持按数据集切换，互不混合。

### 环境

依赖与 Python 版本声明在 `pyproject.toml` + `uv.lock` + `.python-version`（**Python 3.13**，唯一第三方依赖 `curl_cffi`）。重建环境：

```bash
uv sync            # 推荐：自动创建 / 同步 .venv，依赖版本由 uv.lock 锁定
# 或不使用 uv：
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

> `requirements.txt` 是 `pyproject.toml` 的导出产物（`uv export --format requirements-txt --no-hashes --no-emit-project -o requirements.txt`），仅供无 uv 的环境；改依赖请改 `pyproject.toml` 并重新 `uv sync`。

### 抓取

```bash
uv run gbkg-fetch
```

- 接口 `total=1971`，默认 `pageSize=100`（接口实测支持），共 20 页。
- 每页保存为 JSONL：`data/compulsory/pages/page_0001.jsonl` ... `page_0020.jsonl`。
- 默认并发 3，全局最小请求间隔 0.5s + 随机抖动；单页失败自动重试（默认 5 次，指数退避）。
- 失败页记录：`logs/compulsory/failed_pages.json`、`logs/compulsory/fetch_errors.jsonl`、`logs/compulsory/fetch.log`。
- 断点续跑：重跑自动跳过完整页；`--only-failed` 仅重试失败页；`--refresh` 全部重抓。

### 合并 JSON / 导出 CSV

```bash
./bin/build_json.sh
# 输出 data/compulsory/gb_compulsory_current_all.json（1971 条唯一标准）

jq -r '
  ["STD_CODE3","C_C_NAME","ISSUE_DATE","ACT_DATE","CD_NAME","STD_TYPE","ICS_NAME1_FULL"],
  (.[] | [.STD_CODE3, .C_C_NAME, .ISSUE_DATE, .ACT_DATE, .CD_NAME, .STD_TYPE, .ICS_NAME1_FULL])
  | @csv
' data/compulsory/gb_compulsory_current_all.json > data/compulsory/gb_compulsory_current_all.csv
```

其他数据集同构导出（CSV 与各自的 JSON 同目录）：

```bash
# 推荐性 -> data/recommended/gb_recommended_current_all.csv（46,036 行）
jq -r '
  ["STD_CODE3","C_C_NAME","ISSUE_DATE","ACT_DATE","CD_NAME","STD_TYPE","ICS_NAME1_FULL"],
  (.[] | [.STD_CODE3, .C_C_NAME, .ISSUE_DATE, .ACT_DATE, .CD_NAME, .STD_TYPE, .ICS_NAME1_FULL])
  | @csv
' data/recommended/gb_recommended_current_all.json > data/recommended/gb_recommended_current_all.csv

# 指导性技术文件 -> data/guidance/gb_guidance_current_all.csv（943 行）
jq -r '
  ["STD_CODE3","C_C_NAME","ISSUE_DATE","ACT_DATE","CD_NAME","STD_TYPE","ICS_NAME1_FULL"],
  (.[] | [.STD_CODE3, .C_C_NAME, .ISSUE_DATE, .ACT_DATE, .CD_NAME, .STD_TYPE, .ICS_NAME1_FULL])
  | @csv
' data/guidance/gb_guidance_current_all.json > data/guidance/gb_guidance_current_all.csv
```

## 2. 图数据库设计（SQLite 属性图）

SQLite 足够承载本项目规模（约 2.5 万节点 / 4 万条边），且零部署、单文件、易备份，比引入独立图数据库更轻量。采用通用属性图（Property Graph）表结构：

```sql
nodes(id TEXT PRIMARY KEY, type TEXT, label TEXT, props JSON)
edges(src TEXT, dst TEXT, type TEXT, props JSON, PRIMARY KEY(src, dst, type))
meta(key TEXT PRIMARY KEY, value JSON)
```

`props` 用 JSON 保存节点/边属性；`src/dst/type` 建索引，查询时直接 JOIN/递归 CTE。

### 节点与关系模型

以标准 `STD_CODE4` 为核心：

| 节点类型 | 数量 | 标识 | 来源 |
|---|---:|---|---|
| `standard` 国家标准 | 1,971 | `std:<STD_CODE4>` | `STD_CODE4`（唯一） |
| `organization` 机构 | 172 | `org:<机构名称>` | `CD_NAME` + `TA_NAME`（按名称合并；同时是主管/归口时共用节点，用角色区分） |
| `draft_unit` 起草单位 | 7,948 | `unit:<单位名称>` | `DRAFT_UNIT` 拆分 |
| `person` 起草人 | 14,438 | `person:<哈希ID>` | `DRAFT_STAFF_INFO`，以哈希 ID 去重 |
| `ics` ICS 分类 | 427 | `ics:<ICS代码>` | `ICS_NAME1_FULL` 解析出的三级层级 |

共 24,956 个节点、40,053 条边：

| 边类型 | 方向 | 数量 | 含义 |
|---|---|---:|---|
| `ADMINISTERED_BY` | 标准 → 机构 | 1,973 | 主管部门（CD_NAME；联合部门拆为多个） |
| `OVERSEEN_BY` | 标准 → 机构 | 1,971 | 归口单位（TA_NAME） |
| `DRAFTED_BY_UNIT` | 标准 → 起草单位 | 14,578 | 起草单位 |
| `DRAFTED_BY_PERSON` | 标准 → 起草人 | 19,281 | 起草人 |
| `CLASSIFIED_AS` | 标准 → ICS 最深分类 | 1,861 | ICS 分类归属 |
| `ICS_CHILD_OF` | ICS 子级 → 父级 | 389 | ICS 层级树 |

### 字段扫描与清洗策略

- **STD_CODE4**：1,971 条全部唯一，直接作为标准主键。
- **CD_NAME**：45 个取值中仅 1 个为联合部门（`全国人大常委会办公厅、国务院办公厅、国家标准委`），按 `、` 拆成多个机构；与 `TA_NAME` 同名的机构合并。
- **TA_NAME**：不按 `、` 拆分！唯一含顿号的是 `全国测量、控制和实验室电器设备安全标准化技术委员会`，顿号属于委员会正式名称。
- **DRAFT_UNIT**：
  - 实际扫描仅发现 `、`（12,649 次）、`/`（3 个机构双重名称）、`\t`（1 处）；以 `、` 为主，兼容制表符/分号/换行。
  - **不拆 `/`**：如 `中联品检（北京）检验技术有限公司/国家生态及功能纺织品服装质量检验检测中心` 是同一机构的双重名称。
  - **括号平衡时保护括号内顿号**：如 `林德集团（苏州、宁波、厦门）公司` 保持为一个节点。
  - 2 条记录括号不平衡（源数据缺失右括号）：回退为全部按 `、` 切分，并补齐未闭合括号（如 `宝马（中国` → `宝马（中国）`）。
  - 统一全角括号、去除末尾表示列举的「等」、合并空白；32 条标准无 DRAFT_UNIT。
- **ICS_NAME1_FULL**：按 `/` 拆分，段格式为 `代码_名称`，如 `29_电气工程/29.120_电工器件/29.120.30_插头、插座、连接器`，按代码点号层级建立 `ICS_CHILD_OF` 边；110 条为空；3 条源数据含空占位 `_`，保留已有上级路径并归类到一级领域。
- **DRAFT_STAFF_INFO**：JSON 字典 `姓名 -> 32位哈希ID`。以哈希 ID 为节点主键，同名不同 ID 视为不同人；同一 ID 的空白写法差异（如 `张  琦` / `张琦`）合并并保留别名。1,008 条标准该字段为 `{}`；其中 748 条有 `DRAFT_STAFF` 文本但无哈希信息，为避免同名混淆未入库（仅以文本姓名无法可靠区分重名）。

### 构建图数据库

每个数据集构建自己独立的 SQLite（互不混合）：

| `--dataset` | 源 JSON | 输出 SQLite | 节点数 | 边数 |
|---|---|---|---:|---:|
| `compulsory`（默认） | `data/compulsory/gb_compulsory_current_all.json` | `data/compulsory/graph.sqlite` | 24,956 | 40,053 |
| `recommended` | `data/recommended/gb_recommended_current_all.json` | `data/recommended/graph.sqlite` | 372,771 | 995,560 |
| `guidance` | `data/guidance/gb_guidance_current_all.json` | `data/guidance/graph.sqlite` | 19,168 | 31,432 |

```bash
uv run gbkg-graph                       # compulsory
uv run gbkg-graph --dataset recommended
uv run gbkg-graph --dataset guidance
uv run gbkg-graph --dataset all          # 依次构建三套
```

输出写入各自目录（临时文件写入后原子替换）。数据质量统计会写入 `meta` 表并打印；`meta` 中同时记录 `dataset` 与 `label`。

> 规模：推荐性 46,036 条标准 → 372,771 节点 / 995,560 边，SQLite 约 384 MB，构建约 11s。

### 直接 SQL 查询示例

```sql
-- 统计各类节点
SELECT type, COUNT(*) FROM nodes GROUP BY type;

-- 某标准的所有关联（以 GB1002-2024 为例）
SELECT e.type AS relation, n.type AS node_type, n.label
FROM edges e JOIN nodes n ON n.id = e.dst
WHERE e.src = 'std:GB1002-2024';

-- 递归 CTE：某 ICS 节点及其所有下级关联的标准数
WITH RECURSIVE sub(id) AS (
  SELECT 'ics:29'
  UNION ALL
  SELECT e.src FROM edges e JOIN sub ON e.dst = sub.id
  WHERE e.type = 'ICS_CHILD_OF'
)
SELECT COUNT(DISTINCT e.src)
FROM edges e JOIN sub ON e.dst = sub.id
WHERE e.type = 'CLASSIFIED_AS';

-- 两个机构共同主管/归口的相同标准（机构协作网络的基础）
WITH so AS (
  SELECT DISTINCT src AS std, dst AS org FROM edges
  WHERE type IN ('ADMINISTERED_BY','OVERSEEN_BY')
)
SELECT a.org, b.org, COUNT(DISTINCT a.std) AS shared
FROM so a JOIN so b ON a.std = b.std AND a.org < b.org
GROUP BY a.org, b.org
ORDER BY shared DESC
LIMIT 20;
```

## 3. 交互式网页

```bash
uv run gbkg-serve                          # http://127.0.0.1:8765（默认 compulsory）
uv run gbkg-serve --dataset recommended     # 默认打开推荐性数据集
uv run gbkg-serve --port 9000 --open
```

### 运维脚本 `bin/ops.sh`

日常启停推荐用 `bin/ops.sh`（后台运行 + 健康检查 + PID 管理，日志追加到 `logs/serve.log`）：

```bash
bin/ops.sh start                                  # 后台启动（默认 127.0.0.1:8765，compulsory）
bin/ops.sh start -p 9000 --dataset recommended --open
bin/ops.sh status                                 # 状态 + PID + /api/health（退出码 0 运行 / 3 未运行）
bin/ops.sh restart                                # 不传参数则沿用上次 start 的参数
bin/ops.sh restart -p 9100                        # 换端口重启
bin/ops.sh stop                                   # 停止并等待端口释放
```

| 选项 | 说明 |
|---|---|
| `-p, --port PORT` | 监听端口（默认 8765） |
| `--host HOST` | 监听地址（默认 127.0.0.1） |
| `--dataset NAME` | 默认数据集：`compulsory` / `recommended` / `guidance` |
| `--open` | 启动后自动打开浏览器 |
| `-h, --help` | 帮助 |

- 运行状态保存在 `.run/`（`ops.pid` / `ops.state`，已 gitignore）；`status` / `restart` 会沿用上次保存的 host/port/dataset。
- 解释器自动选择：`uv run python`（探测失败时回退 `.venv/bin/python` → `python3`），也可用 `OPS_PYTHON=...` 指定。
- 安全护栏：启动前检查端口占用（被非本项目进程占用则拒绝），停止前用工作目录校验目标进程确实是本项目的 `src/gbkg/serve.py`。

网页由 Python 标准库 HTTP 服务 + SQLite 查询 API + 本地 Cytoscape.js 组成（无前端构建步骤、无需联网 CDN）：

- **数据集切换**：顶部标签在强制性 / 推荐性 / 指导性技术文件三套独立图谱间切换（未构建的数据集自动置灰）；切换时重置画布并重新加载该数据集的统计与全景。
- **机构 × ICS 领域**：机构与 ICS 一级领域聚合网络，边权重为该机构主管/归口且属于该领域的标准数（默认只看权重 ≥ 3）。
- **机构协作网络**：两个机构共同主管/归口同一批标准，边权重为共同标准数。
- **搜索定位**：支持标准号（`GB1002` / `GB 1002-2024`）、机构、起草单位、起草人、ICS；点击结果进入其邻居子图。
- **点击节点**：右侧查看全部属性、分组关联关系与可点击邻居。
- **双击节点**：合并展开其邻居（单页最多先加载 160 个邻居，按重要度排序并提示截断）。
- **图层过滤**：按节点类型显隐；图例展示节点/边颜色与数量。
- **画布工具**：画布右上角浮动工具栏提供「适应画布」与「清空画布」两个图标按钮（hover 显示文案，键盘可达）。
- **ICS 层级**：展开标准时自动补全其 ICS 祖先链，便于理解分类层级。
- 注意：机构既做主管部门又做归口单位时，指向它的 `ADMINISTERED_BY` 与 `OVERSEEN_BY` 分别计数；例如工信部 `standard_count` 为去重标准数 529，`degree` 为边数 926。

### API

所有 `/api/*`（除 `/api/health`、`/api/datasets`）都接受 `?dataset=compulsory|recommended|guidance`，缺省为启动参数 `--dataset`（默认 `compulsory`）；未知数据集返回 400，未构建返回 404。

| 路径 | 说明 |
|---|---|
| `/api/health` | 健康检查 + 各数据集是否可用 |
| `/api/datasets` | 数据集列表（名称、条数、构建时间、是否可用） |
| `/api/stats` | 节点/边统计、数据质量、热门入口 |
| `/api/search?q=&type=&limit=` | 搜索节点 |
| `/api/node?id=` | 节点属性 + 分组关联（每组最多 24 个邻居） |
| `/api/expand?id=&limit=` | 节点及其邻居子图（含 ICS 祖先链） |
| `/api/overview?mode=org-ics\|org&min_weight=&limit=` | 全景聚合网络 |

## 文件结构

```
src/gbkg/                   Python 包（uv 可编辑安装，控制台脚本见 pyproject [project.scripts]）
  __init__.py               版本号与包说明
  paths.py                  项目根 / data / logs / docs / analysis / web 路径解析（GBKG_ROOT 可覆盖）
  core.py                   只读查询核心（SSOT，供 serve / CLI / MCP 共用）
  serve.py                  本地 HTTP 服务 + /api/* 查询（gbkg-serve）
  cli.py                    查询命令行 9 子命令（gbkg）
  mcp.py                    MCP stdio server 8 工具（gbkg-mcp）
  pipeline/fetch.py         抓取页数据（gbkg-fetch，curl_cffi，支持 --dataset）
  pipeline/build_graph.py   全量 JSON → SQLite 属性图（gbkg-graph）
  pipeline/export_plan.py   plan 数据集后处理：CSV + manifest + 核验（gbkg-export-plan）
  mining/queries.py         只读分析查询层
  mining/report.py          挖掘报告生成（gbkg-report）

bin/ops.sh                  服务运维脚本 start/stop/status/restart
bin/build_json.sh           jq 合并去重（按数据集）
scripts/                    一次性 / 独立复核脚本（probe_caps.py、verify_plan.py）
tests/                      单元测试 + 对比度审计 + 运行时探针
web/index.html              网页
web/tokens.css              设计令牌（唯一事实源，亮/暗成对）
web/ui.css                  组件库（ui- 前缀）
web/style.css               应用外壳布局
web/app.js                  Cytoscape 交互逻辑
web/vendor/cytoscape.min.js 本地 Cytoscape.js（3.30.4）

data/<dataset>/             数据集产物（gitignore）：
  compulsory/  recommended/  guidance/   pages/ + 全量 JSON + CSV + graph.sqlite
  plan/                                 pages/ + 全量 JSON + CSV + manifest.json
  raw/iso/                              外部参照原始数据（一次性导出）
logs/<dataset>/             抓取日志：fetch.log / failed_pages.json / fetch_errors.jsonl
logs/serve.log              服务输出（bin/ops.sh 启动）
logs/qa/                    QA 核验证据
analysis/                   挖掘原始结果 JSON（可重建）

docs/                       全部文档
  BUSINESS_INSIGHTS.md      商业价值洞察报告
  DESIGN.md                 设计规范（v2，唯一事实源）
  MCP_CLI.md                CLI / MCP 对外能力说明
  DECISIONS.md              架构决策记录（ADR）
  datasets/plan.md          plan 数据集说明与核验
  qa/QA_REPORT*.md          QA 验收报告
  audit/                    审计截图与运行时 JSON
  research/                 UI 调研与原始素材
```

## 说明

- 若以后需要 Cypher 语法或更大规模图计算，可平滑迁移到嵌入式图库 Kùzu；当前数据规模下 SQLite 属性图在性能、依赖和可移植性上最简单。
- 网页需通过 `src/gbkg/serve.py` 启动后访问；直接双击 `index.html` 无法加载 API 数据。
