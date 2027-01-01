# 国家标准知识图谱 · 对外能力面（CLI + MCP）

> 本文是**对外契约文档**：给其他 Agent / 外部客户端看「能调什么、怎么调、出错长什么样」。
> 内部开发约定见 `HANDBOOK.md`；进度见 `PROGRESS.md`。
>
> **事实来源**：本文所有参数、字段、退出码、错误消息均取自本机实跑输出
> （`kg_cli.py --help`、各子命令 `--help`、`mcp_server.py --list-tools`、真实请求/错误请求），
> 不是凭印象编写。每段标注 **`[实跑 YYYY-MM-DD]`** 或 **`[未实跑]`**。
> 采集环境：Python 3.13.18 / `gb-standards-kg` v1.0.0 / 文档生成于 2026-12-31。

---

## 0. 能力面一览

| 能力面 | 入口 | 传输 | 只读 | 适用 |
|---|---|---|---|---|
| CLI | `kg_cli.py`（9 个子命令） | 进程内 | 是 | 人手工排查、脚本管道、Agent 的 bash 工具 |
| MCP server | `mcp_server.py`（8 个工具） | stdio / JSON-RPC 2.0（每行一条消息） | 是 | MCP 客户端（Claude Desktop / Cursor / 自研 Agent） |
| HTTP API | `serve.py` `/api/*` | HTTP | 是 | 网页前端（契约不变，本文不展开） |

底层共用同一份查询核心 `kg_core.py`（**唯一事实来源**）：CLI 与 MCP 的参数语义、返回字段、
错误消息完全一致，不存在两套口径。

三个数据集互不混合，各自独立 SQLite：

| `dataset` | 含义 | 标准数 | SQLite |
|---|---|---:|---|
| `compulsory` | 强制性国家标准（默认） | 1,971 | `data/compulsory/graph.sqlite` |
| `recommended` | 推荐性国家标准 | 46,036 | `data/recommended/graph.sqlite` |
| `guidance` | 指导性技术文件 | 943 | `data/guidance/graph.sqlite` |

---

## 1. 30 秒上手

```bash
# ① 同步依赖（唯一第三方依赖 curl_cffi，仅抓取用）
uv sync

# ② 可选：起网页服务；纯 Agent 用法可跳过
bin/ops.sh start                 # 默认 127.0.0.1:8765，compulsory
curl -fsS http://127.0.0.1:8765/api/health

# ③ 第一条 CLI 查询
uv run python kg_cli.py search GB1002 --limit 3

# ④ 第一条 MCP 调用（stdio，无需起服务：管道喂 JSON-RPC）
printf '%s\n' \
 '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"demo","version":"0"}}}' \
 '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
 '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"kg_search","arguments":{"q":"GB1002","limit":2}}}' \
 | uv run python mcp_server.py
```

`[实跑 2026-12-31]` ③④ 的真实输出见 §6。

> 沙箱提示：若 `uv` 报 `Failed to initialize cache ... Operation not permitted`，说明缓存目录不可写，
> 用 `UV_CACHE_DIR="$PWD/.uvcache" uv run --no-sync python ...` 或直接 `.venv/bin/python ...`。
> 这是环境问题，不是能力面问题。

---

## 2. CLI 速查表

### 2.1 调用形状

```
kg_cli.py [-h] [--dataset {compulsory,guidance,recommended}] [--db DB] [--json] [--limit LIMIT] <子命令> ...
```

全局选项可写在子命令**前或后**（每个子命令各自定义了一份同名选项）。`[实跑]`

| 选项 | 取值 | 说明 |
|---|---|---|
| `--dataset` | `compulsory` \| `guidance` \| `recommended` | 数据集；缺省 `compulsory`。注意 argparse 的枚举顺序字面量就是 `{compulsory,guidance,recommended}` |
| `--db` | 路径 | 覆盖该数据集的库文件（**只读**打开），用于指向自建/导出图库 |
| `--json` | flag | 输出机器可读 JSON（Agent 首选） |
| `--limit` | 整数 | 条数上限，各子命令有默认值与上限 |

### 2.2 子命令速查

所有查询类子命令**默认输出人读表格**，加 `--json` 输出 JSON；`mine`/`sql` 例外见备注。
`[实跑]`（逐个 `<cmd> --help` 采集）

| 子命令 | 位置参数 | 专属选项 | 返回内容 | 退出码 |
|---|---|---|---|---|
| `search` | `query` 关键词（标准号/标准名/机构/起草单位/起草人/ICS） | `--type {draft_unit,ics,organization,person,standard}` | 命中列表：`id/type/type_label/label/subtitle/degree` | 0 / 2 / 3 |
| `node` | `id` 节点 ID，如 `std:GB1002-2024` | — | 全量属性 + 按边类型分组的上下游关联（每组 ≤24） | 0 / 3（节点不存在） |
| `expand` | `id` 中心节点 ID | — | 一跳子图 `{center, nodes[], edges[]}`，自动补 ICS 祖先链 | 0 / 3 |
| `neighbors` | `id` 节点 ID | `--edge-type {ADMINISTERED_BY,CLASSIFIED_AS,DRAFTED_BY_PERSON,DRAFTED_BY_UNIT,ICS_CHILD_OF,ORG_ICS,ORG_ORG,OVERSEEN_BY}`、`--direction {both,in,out}`（默认 both） | 扁平邻居列表（边类型/方向/邻居） | 0 / 2 / 3 |
| `path` | `src dst` 两端点 ID | `--max-hops` 1–6，默认 4 | 节点链 + 边链（无向、按边数最短路） | 0 / 3 |
| `stats` | — | — | 节点/边类型计数、数据质量指标、构建时间、Top 机构/起草单位/起草人/ICS | 0 |
| `overview` | — | `--mode {org-ics,org}`（默认 `org-ics`）、`--min-weight` 默认 2 | 聚合网络（机构×ICS 或机构协作） | 0 / 2 |
| `mine` | `tool` 可省（省略即列出全部） | `--list`、`--params '<JSON 对象>'` | 挖掘结果；`--tool` 省略时打印工具表 | 0 / 2 |
| `sql` | `statement` 单条 `SELECT`/`WITH` | — | `columns/rows/row_count`，自动强制外层 `LIMIT`（默认 100，上限 1000） | 0 / 2 |

补充事实：

- `search` 空 `query` = 按类型列出热门节点（MCP 工具描述同义）。
- `neighbors` 表头会显式标注 `已截断 / 完整`；`sql` 表头标注 `N 行（上限 M）｜已截断`。`[实跑]`
- `mine`：当前仓库 `mining/` 存在但**未暴露任何 `kg_mine_*` 工具**，因此 `kg_cli.py mine` 输出
  `可用挖掘工具：` + `（无数据）`，退出码 **0**。`mcp_server.py --list-tools` 同时在 stderr 打印
  `[gb-standards-kg] mining 包已加载，暴露 0 个 kg_mine_* 工具`。`[实跑 2026-12-31 — 现状：无工具，非报错]`

### 2.3 退出码约定

| 码 | 含义 | 真实触发 |
|---:|---|---|
| 0 | 成功 | `search GB1002` → `rc=0` |
| 1 | 运行时/内部异常（兜底） | 未在本次验证中触发 `[未实跑]` |
| 2 | 参数错误 | `--dataset foo`（argparse `invalid choice`）、`sql "DELETE FROM nodes"`（只读白名单拒绝）、无子命令、`path` 缺参数 → 均 `rc=2` `[实跑]` |
| 3 | 数据缺失 | `node std:GB999999-1999` → `错误：节点不存在: std:GB999999-1999`，`rc=3`；未知/未构建数据集、`mining/` 不可用亦走此码 `[实跑]` |

错误消息走 **stderr**，前缀统一 `错误：`。已知小瑕疵：`node` 不存在时该行会打印两次
（stderr + 兜底 payload 各一次），解析时以**退出码 + 首次出现**为准。`[实跑]`

### 2.4 JSON 形态（Agent 消费口径）

`search --json`（原样摘录）：

```json
{
  "dataset": "compulsory",
  "query": "GB1002",
  "type": "",
  "count": 1,
  "items": [
    {"id": "std:GB1002-2024", "type": "standard", "type_label": "国家标准",
     "label": "GB 1002-2024", "subtitle": "2024-07-24 · 安全 · 现行", "degree": 146}
  ]
}
```

`expand --json`（字段骨架，原样摘录开始处）：`{"center": "std:GB1002-2024", "nodes": [{"id","type","label","props": {...}}, ...], "edges": [...]}`
—— `props` 是 SQLite 里 `props` JSON 的展开（`std_code4/std_code3/name/issue_date/act_date/state/type/nature/degree` 等）。`[实跑]`

---

## 3. MCP server 接入

### 3.1 传输与协议

- **stdio**：每行一条 JSON-RPC 2.0 消息（LSP 风格 framing）；stdout **只**输出协议消息，所有日志走 stderr。`[实跑]`
- 支持方法：`initialize`、`notifications/initialized`（通知，无回包）、`ping`、`tools/list`、`tools/call`、`shutdown`。
  其他方法 → `-32601 Method not found`。`[源码 + 实跑]`
- 协议版本协商：服务端支持 `2025-06-18` / `2025-03-26` / `2024-11-05`；
  客户端请求版本不在列表内时回落 **`2025-06-18`**（最新）。`[源码]`
- **不支持 batch**：一行内数组 → `-32600 不支持批量请求（每行必须是单条 JSON-RPC 消息）`。`[源码]`
- 成功结果同时给 `content[0].text`（JSON 字符串）与 `structuredContent`（当结果是 dict/list）。`[实跑]`

### 3.2 客户端配置片段（占位符，勿写真实绝对路径/密钥）

```json
{
  "mcpServers": {
    "gb-standards-kg": {
      "command": "uv",
      "args": ["run", "python", "mcp_server.py", "--dataset", "compulsory"],
      "cwd": "<REPO_ROOT>"
    }
  }
}
```

已创建 `.venv` 时可免 `uv`（更稳，不受缓存目录影响）：

```json
{
  "mcpServers": {
    "gb-standards-kg": {
      "command": "<REPO_ROOT>/.venv/bin/python",
      "args": ["<REPO_ROOT>/mcp_server.py", "--dataset", "compulsory"]
    }
  }
}
```

> 说明：`<REPO_ROOT>` 为仓库根目录占位符；本能力面**不需要任何 API key / 凭据**，也不要往配置里塞密钥。

### 3.3 服务端参数与自检

```
mcp_server.py [-h] [--dataset {compulsory,guidance,recommended}] [--db DB] [--list-tools] [--version]
```

| 选项 | 说明 |
|---|---|
| `--dataset` | 默认数据集（工具入参 `dataset` 可逐个覆盖） |
| `--db` | 覆盖默认数据集的库路径（只读打开） |
| `--list-tools` | 打印全部工具 schema（JSON）后退出，便于调试与客户端自检 |
| `--version` | 打印版本 |

`--list-tools` 输出结构：`{"server","version","dataset","tools":[{name,title,description,inputSchema}...]}`，
其中 `inputSchema` 为标准 JSON Schema（`type/properties/required/additionalProperties:false`）。`[实跑]`

### 3.4 工具清单（8 个，`[实跑]` 自 `--list-tools`）

| 工具 | 用途 | 入参（`*`=必填；`=`默认值；`[a..b]`=范围） | 返回 |
|---|---|---|---|
| `kg_search` | 按标准号/名称/机构/起草单位/起草人/ICS 子串搜索；空 `q` = 按类型列热门 | `q:string=""`、`type:(standard\|organization\|draft_unit\|person\|ics)`、`limit:int=30[1..100]`、`dataset` | `{dataset,query,type,count,items[]}` |
| `kg_node` | 节点全量属性 + 按边类型分组的上下游关联（每组 ≤24） | `id*:string`、`dataset` | 属性 + 分组关联 |
| `kg_expand` | 中心节点一跳子图（nodes+edges），自动补 ICS 祖先链 | `id*:string`、`limit:int=160[1..600]`、`dataset` | `{center,nodes[],edges[]}` |
| `kg_neighbors` | 扁平邻居列表，可按边类型/方向过滤，适合计数与遍历 | `id*:string`、`edge_type:(8 种)`、`direction:(both\|in\|out)="both"`、`limit:int=80[1..600]`、`dataset` | 邻居列表 |
| `kg_path` | 两节点最短关联路径（无向、按边数、最多 6 跳） | `src*:string`、`dst*:string`、`max_hops:int=4[1..6]`、`dataset` | 节点链 + 边链 |
| `kg_stats` | 全局统计：节点/边计数、质量指标、构建信息、Top 机构/起草单位/起草人/ICS | `dataset` | 统计对象 |
| `kg_overview` | 聚合网络：`org-ics`=机构×ICS 一级领域权重；`org`=机构协作网络 | `mode:(org-ics\|org)="org-ics"`、`min_weight:int=2[1..100]`、`limit:int=240[1..600]`、`dataset` | 聚合节点/边 |
| `kg_sql` | 只读 SQL（仅 `SELECT`/`WITH`，单语句），自动强制外层 `LIMIT` | `sql*:string`、`limit:int=100[1..1000]`、`dataset` | `columns/rows/row_count` |

`edge_type` 枚举（MCP 与 CLI 一致）：`ADMINISTERED_BY`、`OVERSEEN_BY`、`DRAFTED_BY_UNIT`、
`DRAFTED_BY_PERSON`、`CLASSIFIED_AS`、`ICS_CHILD_OF`、`ORG_ICS`、`ORG_ORG`。`[实跑]`

`dataset` 枚举（所有工具共有，可选）：`compulsory` | `recommended` | `guidance`；
缺省取服务端 `--dataset`（默认 `compulsory`）。`[实跑]`

**推荐调用链**（取自 server `initialize.instructions`）：`kg_search` 找 ID → `kg_node` 看属性与
分组关联 → `kg_expand` 取子图 → `kg_neighbors` / `kg_path` 关系推理 → `kg_stats` / `kg_overview`
全局分析 → `kg_sql` 自定义分析。

节点 ID 形态：`std:GB1002-2024`、`org:工业和信息化部`、`ics:29`、`unit:<单位名称>`、`person:<哈希ID>`。
其中 `std:`/`org:`/`ics:` 已实跑；`unit:`/`person:` 前缀以 server instructions 为准，未逐条实跑 `[未实跑]`。

### 3.5 错误码约定

**JSON-RPC 层**（`error` 对象，`[实跑]`）：

| code | 触发 | 实例 |
|---:|---|---|
| `-32700` | 行不是合法 JSON | `Parse error: ...` |
| `-32600` | 批量数组 / 非对象 / 缺 `method` | `不支持批量请求（每行必须是单条 JSON-RPC 消息）` |
| `-32601` | 未知方法 | `Method not found: ...` |
| `-32602` | 参数非法、**未知工具名** | `Unknown tool: kg_nope（可用：kg_search, kg_node, ...）` |
| `-32603` | 工具内部未预期异常（stderr 附带 traceback） | `Internal error: ...` |

**工具层**（JSON-RPC 成功，但结果 `isError: true`，`content[0].text` 是 `{"error":..., "tool":...}`；`[实跑]`）：

```json
{"isError": true, "content": [{"type":"text","text":"{\"error\": \"未知数据集: nope（可选：compulsory / recommended / guidance）\", \"tool\": \"kg_stats\"}"}]}
```

已实跑的三个工具层错误：

| 请求 | `error` 文本 |
|---|---|
| `kg_node {"id":"std:GB999999-1999"}` | `节点不存在: std:GB999999-1999` |
| `kg_stats {"dataset":"nope"}` | `未知数据集: nope（可选：compulsory / recommended / guidance）` |
| `kg_sql {"sql":"DELETE FROM nodes"}` | `只允许只读查询（必须以 SELECT / WITH 开头），收到: DELETE` |

**HTTP `/api/*` 口径**（`serve.py`，供网页/HTTP 客户端对齐，`[源码]`）：未知 dataset → **400**；
dataset 已声明但库未构建 → **404**；未知节点 → **404**；未知 API 路径 → **404**。
即「未知 dataset」是**参数错(400)**，「未构建」是**资源不存在(404)**。

---

## 4. 只读保证（安全边界）

| 保证 | 实现 | 证据 |
|---|---|---|
| 连接一律只读 | `sqlite3.connect("file:<path>?mode=ro", uri=True)`，`kg_core.db()` 与 `kg_core.sql()` 同源 | `kg_core.py` |
| 不写 `data*/graph.sqlite` | CLI/MCP 无任何 `INSERT/UPDATE/DELETE/ATTACH/PRAGMA` 代码路径；写操作在 SQL 白名单处即被拒 | `DELETE FROM nodes` → `rc=2`，MCP → `isError:true` `[实跑]` |
| SQL 白名单 | 仅 `SELECT`/`WITH`，单语句（多分号拒绝），禁 PRAGMA 写、禁非只读关键字；外层强制 `LIMIT`；执行有步数(2e7)/墙钟(5s)预算 | `kg_core.py` |
| 未知 dataset | CLI `rc=3` + stderr `错误：`；MCP `isError:true`；HTTP 400 | `[实跑]` |
| 未构建 dataset | CLI `rc=3`（`数据集 X 尚未构建图数据库（path），请先运行 build_graph.py`）；HTTP 404 | `[源码 + CLI 实跑]` |
| 无网络 | CLI/MCP 不发起任何网络请求；无凭据、无 `.env` 依赖 | 设计约束 |

> 写入类需求（抓取、建库）必须走 `fetch_gb.py` / `build_json.sh` / `build_graph.py`，
> **不得**通过 MCP/CLI 的 SQL 通道绕过。

---

## 5. 给其他 Agent 的 3 个可直接复制的调用范例

全部用 `--json`（Agent 友好），`dataset` 显式传入（不要依赖服务端默认值）。

### 范例 1：按 ICS 找强制性标准 → 沿 `DRAFTED_BY_UNIT` 扩展 → 找共同起草单位 `[①②③④ 全部实跑 2026-12-31]`

```bash
# ① ICS 节点：13.020 环境保护（直接挂 18 项，含下级 22 项）
uv run python kg_cli.py node ics:13.020 --json

# ② 该 ICS 下的标准（反向 CLASSIFIED_AS：标准 -> ICS，故 direction=in）
uv run python kg_cli.py neighbors ics:13.020 --edge-type CLASSIFIED_AS --direction in --limit 30 --json

# ③ 取其中两个标准 → 各自起草单位
uv run python kg_cli.py neighbors std:GB45670.1-2025 --edge-type DRAFTED_BY_UNIT --limit 50 --json
uv run python kg_cli.py neighbors std:GB45670.2-2025 --edge-type DRAFTED_BY_UNIT --limit 50 --json

# ④ 共同起草单位（集合交集，一条只读 SQL 搞定）
uv run python kg_cli.py sql "SELECT n.label AS unit, n.id AS unit_id FROM edges e1 JOIN edges e2 ON e1.dst = e2.dst AND e2.type = 'DRAFTED_BY_UNIT' JOIN nodes n ON n.id = e1.dst WHERE e1.type = 'DRAFTED_BY_UNIT' AND e1.src = 'std:GB45670.1-2025' AND e2.src = 'std:GB45670.2-2025' ORDER BY unit" --json
```

④ 实跑输出（GB 45670.1 与 GB 45670.2 的共同起草单位，4 家）：

```
数据集 compulsory｜4 行（上限 100）｜完整
unit
----------------------
中国标准化研究院
中国水利水电科学研究院
水利部节约用水促进中心
水利部黄河水利委员会
```

> ③ 的实跑结果（`std:GB45670.1-2025`，6 家）：中国标准化研究院 / 中国水利水电科学研究院 /
> 中国饭店协会 / 水利部节约用水促进中心 / 水利部黄河水利委员会 / 黄河水利科学研究院。

### 范例 2：查某标准的关系网并求到主管单位的路径 `[实跑]`

```bash
uv run python kg_cli.py node std:GB1002-2024 --json            # 属性 + 分组关联
uv run python kg_cli.py path std:GB45670.1-2025 org:水利部 --max-hops 4 --json
```

实跑输出（人读形态）：`std:GB45670.1-2025 → org:水利部｜1 跳`，
`0. GB 45670.1-2025 --主管部门(ADMINISTERED_BY)--> 水利部  (org:水利部)`。

### 范例 3：生态格局（机构 × ICS 聚合）+ 自定义 SQL 画像 `[实跑]`

```bash
uv run python kg_cli.py stats --json
uv run python kg_cli.py overview --mode org --min-weight 50 --limit 30 --json
uv run python kg_cli.py sql "SELECT type AS t, COUNT(*) c FROM nodes GROUP BY type ORDER BY c DESC" --limit 5 --json
```

注意：换数据集只需加 `--dataset recommended|guidance`（MCP 侧是工具入参 `dataset`），
**不要**用 `--db` 混指其它数据集的库来做「跨集 JOIN」——三套图库彼此独立，跨集比较请在应用层做。

---

## 6. 实跑记录（末次回归，2026-12-31）

> 本环境 `~/.cache/uv` 不可写，所有命令实际以 `UV_CACHE_DIR="$PWD/.uvcache" uv run --no-sync python ...`
> 执行；命令语义与 `uv run python ...` 完全等价。输出为原样摘录，仅把机器绝对路径替换为 `<REPO_ROOT>`。

### 6.1 CLI（最关键的一条）

```
$ uv run python kg_cli.py search GB1002 --limit 3
数据集 compulsory｜关键词 GB1002｜类型 全部｜命中 1 条
ID               类型      标签          摘要                      度
---------------  --------  ------------  ------------------------  ---
std:GB1002-2024  standard  GB 1002-2024  2024-07-24 · 安全 · 现行  146
rc=0
```

### 6.2 MCP `tools/call`（最关键的一条）

```
$ printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"demo","version":"0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"kg_search","arguments":{"q":"GB1002","limit":2}}}' \
  | uv run python mcp_server.py

# stderr（日志，不污染协议流）：
[gb-standards-kg] mining 包已加载，暴露 0 个 kg_mine_* 工具
[gb-standards-kg] MCP stdio server 就绪：dataset=compulsory db=<REPO_ROOT>/data/compulsory/graph.sqlite tools=8

# stdout（每行一条消息，紧凑 JSON）：
{"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {"listChanged": false}}, "serverInfo": {"name": "gb-standards-kg", "version": "1.0.0", "title": "国家标准知识图谱（只读）"}, "instructions": "...(略)..."}}
{"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": "{\n  \"dataset\": \"compulsory\",\n  \"query\": \"GB1002\",\n  \"type\": \"\",\n  \"count\": 1,\n  \"items\": [\n    {\n      \"id\": \"std:GB1002-2024\",\n ... \"degree\": 146\n    }\n  ]\n}"}], "isError": false, "structuredContent": {"dataset": "compulsory", "query": "GB1002", "type": "", "count": 1, "items": [{"id": "std:GB1002-2024", "type": "standard", "type_label": "国家标准", "label": "GB 1002-2024", "subtitle": "2024-07-24 · 安全 · 现行", "degree": 146}]}}}
```

要点：结果 JSON 走 `content[0].text`（字符串）**且**在 `structuredContent` 里再给一份；
文本与结构化副本内容一致，Agent 取其一即可。

### 6.3 已实跑清单

| 检查 | 结果 |
|---|---|
| `kg_cli.py --help` + 9 个子命令 `--help` | 通过，参数已逐字录入 §2 |
| `mcp_server.py --list-tools` | 通过，8 个工具 schema 已录入 §3.4 |
| `initialize` / `tools/list` / `tools/call` | 通过（8 个工具名与 `--list-tools` 一致） |
| 退出码 0/2/3（含 SQL 写拒绝、未知 dataset、节点不存在） | 通过 |
| MCP 三类工具层错误 + `-32602` 未知工具 | 通过 |
| §5 范例 1 的 ①②③④、范例 2、范例 3 的 `stats`/`sql` | 通过（④ 命中 4 家共同起草单位） |
| `stats --dataset guidance` | 通过：`数据集 guidance（指导性技术文件）｜构建于 2026-12-25T22:57:32` |
| `stats --db ./nope.sqlite`（`--db` 指向不存在文件） | `rc=3`，`错误：数据集 compulsory 尚未构建图数据库（nope.sqlite），请先运行 ... build_graph.py` |

---

## 7. 未验证项与已知边界

1. **`-32603 Internal error` 未实跑**：需构造工具内部崩溃，未在本环境触发。
2. **退出码 1 未实跑**：兜底分支，本次所有错误都先被 `2`/`3` 捕获。
3. **`unit:` / `person:` 节点 ID 前缀**取自 server `instructions`，未逐条实跑 `node`.
4. **`mine` 子命令无实际工具**：`mining/` 包存在但暴露 0 个 `kg_mine_*` 工具，故 `mine`、
   `mine --list` 均返回空表且 `rc=0`，MCP 侧同样 0 个挖掘工具 —— 属「功能未就绪」而非「调用错误」，
   下游 Agent 请先探测再依赖。
5. **数据集**：`compulsory` 全量实跑；`guidance` 仅实跑 `stats`（可用）；`recommended`（46,036 条）
   仅参数结构确认，重查询耗时未测 —— 建议显式收紧 `--limit`。
6. **批量请求**、`shutdown`、`ping` 仅按源码描述，未实跑。
7. **`bin/ops.sh start`** 起的 HTTP 服务本次未重启验证；`/api/*` 的 400/404 口径来自 `serve.py` 源码，
   未逐条 curl 复验。

---

## 8. 维护约定（改能力面时必须同步本文件）

- 新增/改参数字段 → 同步 §2.2 表与 §3.4 工具表（以 `--help` / `--list-tools` 实跑输出为准）。
- 新增工具 → 工具名统一 `kg_*`（挖掘类 `kg_mine_*`），并补 `inputSchema` 的 `required`/范围。
- 错误消息文案变更 → 同步 §3.5 与 §2.3。
- 本文不改 `/api/*` 契约、不写凭据、不记录真实绝对路径。
