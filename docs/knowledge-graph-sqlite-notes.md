# 知识图谱存储与展示：SQLite 属性图 + Cytoscape.js 实践笔记

> 案例：全国标准信息公共服务平台「强制性 / 现行」国家标准数据（1,971 条标准，最终 24,956 节点 / 40,053 条边）。
> 目标：沉淀一套“拿到结构化数据后，一天内完成轻量图数据库 + 交互式网页”的可复现方法。

---

## 0. 结论先行（TL;DR）

- **中小规模知识图谱（万级节点 / 十万级边以内）不需要独立图数据库。**
  用 **SQLite 属性图**（`nodes` / `edges` / `meta` 三张表 + JSON 属性）就能做到零部署、单文件、可 SQL 查询、易备份。
- **图数据库负责“关系可查询”，前端负责“关系可探索”。**
  不要一次性把全图塞进浏览器：用 **聚合全景图 + 搜索 + 按需展开邻居（ego network）** 三段式。
- **建模质量取决于实体消歧和字段清洗，不取决于图引擎。**
  先扫描真实数据再写分隔符规则；为每个实体设计稳定 ID；保留别名和清洗日志。
- **技术栈最小组合：**
  - 存储/查询：Python `sqlite3`（JSON1、递归 CTE、索引）
  - 服务：Python 标准库 `ThreadingHTTPServer`（只读、无第三方 Web 框架也可）
  - 可视化：本地打包的 **Cytoscape.js**（Canvas 渲染，交互开箱即用）
  - 预处理：Python 脚本 + `jq`（JSONL 去重合并）

---

## 1. 选型与取舍

| 维度 | 选择 | 理由 | 什么时候换 |
|---|---|---|---|
| 图存储 | **SQLite 属性图** | 单文件、零运维；本案例 2.5 万节点 / 4 万边约 18MB；SQL + 递归 CTE 足够 | 需要 Cypher / 图算法库（PageRank、社区发现、最短路大规模）→ **Kùzu**（嵌入式、Cypher）；需要多用户并发写/事务 → Neo4j / PostgreSQL+AGE |
| 数据模型 | **属性图 Property Graph**（节点+有向边+JSON 属性） | 比 RDF 三元组直观、开发成本低；关系类型可枚举；属性灵活 | 需要本体推理 / 标准本体交换 → RDF/SPARQL |
| 查询层 | 只读 SQL + 小型 HTTP API | 页面按需取子图，数据永远以 SQLite 为准；改数据无需重新打包前端 | 纯静态展示/无后端 → 构建时导出 JSON；复杂鉴权/多租户 → FastAPI |
| 前端图库 | **Cytoscape.js**（本地 350KB 单文件） | 内置 `cose` 力导向、节点样式/事件/缩放拖拽；无需构建；中文资料多 | 千级以上同屏节点或超大数据集 → Sigma.js(WebGL) / 自研 Canvas / 服务端布局；简单图表 → ECharts |
| 页面形态 | 单页 HTML + 原生 JS | 无 npm、无打包、无 CDN 依赖（离线可用）；改完刷新即生效 | 团队已有 React/Vue 工程时按团队栈替换，API 不变 |

**核心取舍：**
1. **通用图模型 vs 领域宽表**：宽表查询简单但难表达多跳/异构关系；属性图牺牲一点类型约束，换来统一查询和扩展性。中小项目选属性图。
2. **预计算 vs 查询时聚合**：节点度、`standard_count`、ICS 子树计数等常用指标在 ETL 时算好存入 `props`；宏观全景的“机构×领域”“机构协作”关系**不落库**，由 API 聚合生成，避免派生边与原始边不一致。
3. **全量渲染 vs 渐进展开**：全量 2.5 万节点浏览器必然卡；采用“宏观聚合（约 100 节点）+ 单节点 ego 子图（100~200 节点）+ 双击合并展开”。超级节点（如工信部关联 529 项标准）必须有 `limit` 和截断提示。
4. **物理表 vs 纯 JSON 文件**：纯 JSON 也能前端过滤，但难以做递归层级、聚合统计、稳定查询；SQLite 保留了“图数据库”的查询价值。

---

## 2. SQLite 属性图设计

### 2.1 表结构

```sql
CREATE TABLE nodes (
  id    TEXT PRIMARY KEY,   -- 带类型前缀的稳定 ID
  type  TEXT NOT NULL,      -- standard | organization | draft_unit | person | ics
  label TEXT NOT NULL,      -- 用于展示/搜索的短标签
  props TEXT NOT NULL DEFAULT '{}'  -- JSON 属性
);
CREATE TABLE edges (
  src   TEXT NOT NULL,
  dst   TEXT NOT NULL,
  type  TEXT NOT NULL,      -- 关系类型枚举
  props TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (src, dst, type)
);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE INDEX idx_nodes_type  ON nodes(type);
CREATE INDEX idx_nodes_label ON nodes(label);
CREATE INDEX idx_edges_src   ON edges(src);
CREATE INDEX idx_edges_dst   ON edges(dst);
CREATE INDEX idx_edges_type  ON edges(type);
```

要点：
- **ID 带类型前缀**：`std:GB1002-2024`、`org:工业和信息化部`、`unit:XXX`、`person:<哈希>`、`ics:29.120.30`。避免不同类型同名冲突；URL/调试可读。
- **节点类型/关系类型用固定枚举**，在 `meta` 中记录 schema 版本、构建时间、数据质量统计、解析 warning。
- `PRIMARY KEY (src, dst, type)` 天然去重；需要同一对节点多种关系（如标准→机构同时有“主管”和“归口”）时用不同 `type`。
- 插入完成后再建索引（批量导入更快）；写临时文件后原子替换 `graph.sqlite`，失败不污染旧库。
- 构建结束运行 `PRAGMA integrity_check` 和悬空边检查。

### 2.2 实体消歧与身份设计（最值钱的部分）

- **同一实体跨字段合并**：`CD_NAME`（主管部门）与 `TA_NAME`（归口单位）很多是同名机构（如工信部）。按**规范化名称**合并为 `org` 节点，用 `props.roles` 记录双重角色，用不同边类型 `ADMINISTERED_BY` / `OVERSEEN_BY` 区分语义。
  - 不要只按 code 合并：案例中有同一 code 对应“国家标准委”和联合部门名称的情况；名称优先，code 作为属性保留。
  - 联合部门按分隔符拆为多个机构；但**属于机构正式名称的顿号绝不能拆**（如“全国测量、控制和实验室电器设备安全标准化技术委员会”）。
- **人员用稳定外部 ID 做主键**：源数据是 `姓名 -> 哈希ID`。同名不同 ID 是不同人；以 ID 为节点键，姓名只做 `label`，并保存 `aliases`（如 `张  琦` 与 `张琦` 合并）。
  - 没有稳定 ID、只有姓名文本的数据，不要为了“多连一些”硬并入：会制造不可逆的同名混淆。宁可在质量统计里记录缺口。
- **层级实体独立建节点**：ICS 按 `代码_名称` 解析出 1/2/3 级，建立 `ICS_CHILD_OF` 子→父边；标准只连最深分类节点。同时物化 `root_code`、`level`、`subtree_standard_count`，方便聚合与展示。
- **冗余指标物化**：`standard_count`（去重标准数）、`degree`（边数）、`subtree_standard_count` 在构建时算好。注意两者不同：某机构可能既是主管又是归口，`standard_count` 去重，`degree` 计两条边。
- **节点属性分层**：
  - 列表/搜索用 `label` + 少量 subtitle 字段；
  - 画布子图只需 `brief props`（degree、count、roles、issue_date 等），减小响应；
  - 右侧详情再请求完整 `props`。

### 2.3 异构关系的统一建模

标准是天然的超边（hub）：连接机构、起草单位、起草人、ICS。把“标准-实体”关系拆成多条二部图边后，任意实体间可通过标准形成多跳路径（标准 ↔ 起草单位 ↔ 标准、机构 ↔ ICS 领域等）。

**派生关系不要落库**：例如“机构×ICS 领域权重”“机构共同参与标准数”，在 API 查询时用 SQL 聚合（`COUNT(DISTINCT standard)`），保证与原始边一致；数据量变大后再考虑物化视图/缓存。

---

## 3. 数据清洗与 ETL 经验

### 3.1 先扫描，再定规则（不要凭直觉写 `split('、')`）

上线前先统计每个待拆字段的真实分隔符与异常模式：

```python
# 扫描分隔符种类/频次、括号平衡、空值、重复、别名
```

本案例的坑：
1. `DRAFT_UNIT` 看起来是 `、`，实际还存在 `/`（机构双重名称，**不拆**）、`\t`、分号；还有括号内顿号（`林德集团（苏州、宁波、厦门）公司`，**不拆**）和 2 条括号不平衡的记录（回退全拆 + 补右括号）。
2. 同一字段两种语义：`CD_NAME` 的顿号是联合部门（拆）；`TA_NAME` 的顿号是机构名一部分（不拆）。规则必须字段级配置，不能全局套用。
3. 名称变体：全角/半角括号、末尾“等”、多余空白 → 统一规范化后再做实体合并，能显著减少重复节点（本案例单位从 7,987 归并到 7,948）。
4. JSON 字段中的重名：宁可按稳定 ID 去重，不能按姓名去重。
5. 空值分类统计：`DRAFT_UNIT` 空（32）、`ICS` 空（110）、`DRAFT_STAFF_INFO` 空（1,008，其中 748 有纯文本姓名但无 ID）。把 `stats` 和 `warnings` 写入 `meta` 并打印，便于交付时说明数据边界。

### 3.2 清洗函数设计原则

- 纯函数、可单测：`split_units(raw) -> (list, balanced_flag)`、`parse_ics_path(raw) -> [(code,name)]`、`normalize_person_name(raw)`。
- 解析失败或异常模式**记录 warning**，不要静默丢数据。
- 一次性构建幂等：相同输入重建得到相同图；先写临时库再替换。
- 构建日志输出节点/边分类计数 + 数据质量统计 + 前几条 warning。

### 3.3 构建后校验清单

- 主键实体数 = 源数据去重数（如 `STD_CODE4` 1,971/1,971）
- 每类节点/边计数与预期一致
- 无悬空边（`edges` 的 `src/dst` 均存在于 `nodes`）
- `PRAGMA integrity_check = ok`
- 抽查特殊实体：括号单位、同名人员、联合部门、带 `、` 的委员会、空 ICS 占位

---

## 4. 图查询与 API 设计

### 4.1 常用 SQL 模式

```sql
-- 1) 统计
SELECT type, COUNT(*) FROM nodes GROUP BY type;

-- 2) 搜索：参数化 + JSON1 + 转义 LIKE 通配符；q/type 空值用 (?='' OR ...) 避免动态拼 SQL
SELECT id,type,label,props FROM nodes n
WHERE (? = '' OR type = ?)
  AND (? = '' OR label LIKE ? ESCAPE '\' OR id LIKE ? ESCAPE '\')
ORDER BY CASE WHEN label = ? THEN 0 ELSE 1 END,
         CAST(json_extract(props,'$.degree') AS INTEGER) DESC
LIMIT ?;

-- 3) 节点详情：入射边 UNION 视角，JOIN 邻居
SELECT e.type AS etype,
       CASE WHEN e.src = ? THEN 'out' ELSE 'in' END AS direction,
       n.id, n.type, n.label, n.props
FROM edges e
JOIN nodes n ON n.id = CASE WHEN e.src = ? THEN e.dst ELSE e.src END
WHERE e.src = ? OR e.dst = ?;

-- 4) 递归 CTE：ICS 子树
WITH RECURSIVE sub(id) AS (
  SELECT ?  -- 根节点 id，如 'ics:29'
  UNION ALL
  SELECT e.src FROM edges e JOIN sub ON e.dst = sub.id
  WHERE e.type = 'ICS_CHILD_OF'
)
SELECT COUNT(DISTINCT e.src)
FROM edges e JOIN sub ON e.dst = sub.id
WHERE e.type = 'CLASSIFIED_AS';

-- 5) 宏观聚合：机构 × ICS 一级领域权重
SELECT e_org.dst AS org_id,
       json_extract(ics.props,'$.root_code') AS root_code,
       COUNT(DISTINCT e_org.src) AS weight
FROM edges e_org
JOIN edges e_ics ON e_ics.src = e_org.src AND e_ics.type = 'CLASSIFIED_AS'
JOIN nodes ics ON ics.id = e_ics.dst
WHERE e_org.type IN ('ADMINISTERED_BY','OVERSEEN_BY')
GROUP BY 1,2
HAVING weight >= ?
ORDER BY weight DESC
LIMIT ?;

-- 6) 机构协作：共同参与标准数（先按 (标准,机构) 去重再自连接）
WITH so AS (
  SELECT DISTINCT src AS std, dst AS org FROM edges
  WHERE type IN ('ADMINISTERED_BY','OVERSEEN_BY')
)
SELECT a.org, b.org, COUNT(DISTINCT a.std) AS weight
FROM so a JOIN so b ON a.std = b.std AND a.org < b.org
GROUP BY a.org, b.org
HAVING weight >= ?
ORDER BY weight DESC
LIMIT ?;
```

### 4.2 API 端点（按用途拆分）

| 端点 | 返回 | 要点 |
|---|---|---|
| `/api/stats` | 节点/边计数、数据质量、top 入口 | 首屏侧栏/头部一次拿全 |
| `/api/search?q=&type=&limit=` | 节点摘要列表 | 支持 label/id/标准号；精确匹配优先 |
| `/api/node?id=` | 完整 props + 分组关系（每组前 24 个邻居 + 总数） | 详情面板；组内按标准日期/关联数排序 |
| `/api/expand?id=&limit=` | 中心 + 邻居子图 + 边，`truncated` 标记 | 画布用 brief props；自动补 ICS 祖先链 |
| `/api/overview?mode=org-ics\|org&min_weight=&limit=` | 宏观聚合图 | 不落库，按权重过滤降低密度 |

**关键实现细节：**
- 只读连接 `sqlite3.connect("file:graph.sqlite?mode=ro", uri=True)`，每个请求短连接。
- SQL 全部参数化；不要拼接用户输入；`type`/`mode` 用白名单枚举。
- `expand` 的高阶节点排序：标准节点优先展示机构/ICS，再单位/人员（按关联数降序）；机构/单位/人员优先按标准发布日期倒序；超出 `limit` 截断并返回 `total_incident`、`truncated`。
- 邻居/详情接口限制每组返回数量，避免超大 JSON（如工信部 529 个标准）。
- 错误统一 JSON，HTTP 400/404/500；静态文件解析后校验必须位于 `web/` 目录内（防路径穿越）。

### 4.3 性能经验

- 本案例：搜索/详情/展开均为毫秒级；18MB SQLite 全量加载内存无压力。
- 没有 FTS 时 `LIKE '%q%'` 对 2.5 万节点足够；数据到百万级再上 FTS5 trigram。
- 递归只用于浅层（3 层 ICS）；更深路径查询给深度上限。
- 浏览器端性能瓶颈远早于 SQLite：**同屏 > 300 节点** 力导向布局开始变慢，> 1,000 节点交互明显卡顿。因此 API 与 UI 必须默认限流/截断。

---

## 5. 前端可视化经验（Cytoscape.js）

### 5.1 交互模式（可复用）

1. **默认全景**：聚合网络（约 80~150 节点），一眼看到生态；边粗细映射权重，仅显示权重 ≥ 3 的边，标签只显示重要机构 + 领域节点，次要机构 hover/选中才显示名称。
2. **搜索即聚焦**：点搜索结果 → 请求 `/api/expand` → 替换画布为中心 ego 子图。
3. **单击看详情**：右侧属性表 + 按关系类型分组的邻居 chips；chips 可跳转。
4. **双击展开**：合并新邻居到现有画布（不丢上下文），已存在节点不重复添加。
5. **类型过滤 / 清空 / 适应画布 / hover tooltip**。

### 5.2 Cytoscape 实战要点

- 节点按 `type` 加 CSS class，形状/颜色区分：标准（蓝圆角矩形）、机构（橙六边形）、起草单位（绿）、人员（紫圆点）、ICS（青菱形）。
- 边颜色映射关系类型；聚合边有 `weight` 时宽度 `1.2 + log2(weight+1)*1.35`，权重 ≥ 3 才显示数字标签。
- 尺寸用 `data(size)` 映射：由 degree / standard_count 的平方根决定，封顶避免超大节点。
- **标签减负**：
  - 探索视图默认隐藏起草单位/人员标签，hover/选中时显示；
  - 全景视图中 `standard_count < 25` 的机构加 `minor` class 隐藏标签，hover/选中显示。
- **初始位置预设**：
  - 全景图：黄金角螺旋 `angle=i*2.39996, radius=90+sqrt(i)*58`，避免所有节点从 (0,0) 开始导致 Cytoscape 报 “Edge has invalid endpoints” 警告，也加快收敛。
  - 单中心展开：中心 (0,0)，邻居按圆环分布；合并展开时新节点放在锚点节点周围。
  - 布局用 `cose`，`randomize:false` 保留已有心理地图；规模 100~200 节点动画 480ms 体验合适。
- **合并图谱逻辑**：维护已有 node/edge id 集合；只加入不存在元素；过滤掉端点缺失的边；ICS 节点自动补祖先链（`ICS_CHILD_OF`）。
- **竞态与反馈**：加载 token（`loadSeq`/`detailSeq`/`searchSeq`）防止快速点击时旧响应覆盖新状态；loading 遮罩、toast、截断提示；布局动画期间不阻塞。
- **安全与可维护**：
  - 前端不用 `innerHTML` 拼用户/数据文本，统一用 DOM 构造小工具 `h(tag, attrs, ...children)` + `textContent`（既防 XSS 又干净）。
  - 搜索/过滤输入做 debounce（260ms）。
  - 暴露 `window.GBGraph.getCy()` 等调试接口，便于自动化验证。
- 前端依赖本地打包（`web/vendor/cytoscape.min.js`），离线可用，不依赖 CDN。

### 5.3 前端何时需要升级

| 场景 | 升级路径 |
|---|---|
| 同屏 300~1,000 节点 | 关闭动画、降低 `numIter`、按需渲染；或预计算布局坐标 |
| 同屏 > 1,000 节点 | Sigma.js(WebGL) / 自研 Canvas 空间索引；或服务端布局 + 前端只读坐标 |
| 需要复杂图分析 | 后端引入 Kùzu/Neo4j，前端保持子图 API 不变 |
| 需要筛选/时间轴/导出 | 在 API 增加查询参数，前端加控件，不要改变图模型 |

---

## 6. 交付与验证流程（SOP）

1. **数据探查**：字段清单、空值率、唯一性、分隔符/JSON 结构扫描、异常样本。
2. **确定图模型**：实体表、边表、关系方向、实体消歧规则、派生指标。
3. **ETL 建模**：清洗函数 + 质量统计 + warning；写 SQLite 临时库并原子替换；跑校验 SQL。
4. **API**：`/api/stats`、`/api/search`、`/api/node`、`/api/expand`、`/api/overview`；curl 验证 JSON 形状与截断标记。
5. **前端**：先全景 → 搜索聚焦 → 详情 → 合并展开 → 过滤；用浏览器实际点击验证 + 控制台清零。
6. **文档**：记录字段清洗规则、数据缺口、SQL 示例、启动命令与取舍。

**验收底线：**
- `PRAGMA integrity_check` 通过、无悬空边、核心实体数对得上源数据；
- 页面加载后控制台无 error/warning（第三方库提示除外）；
- 搜索、点击详情、双击展开、类型过滤、清空、全景切换全部可用；
- 数据缺口（空值、无 ID 人员等）在 `meta` 与文档中明确说明。

---

## 7. 本案例可复用文件骨架

```
src/gbkg/pipeline/fetch.py        # 采集：分页 JSONL、并发限速、重试、断点续跑、失败日志
build_json.sh      # jq 合并去重为全量 JSON
src/gbkg/pipeline/build_graph.py     # 清洗 + 实体消歧 + SQLite 属性图 + 质量统计
src/gbkg/serve.py           # stdlib HTTP API + 静态文件服务
web/
  index.html       # 三栏布局：探索/过滤 | 画布 | 详情
  style.css        # 深色主题、面板、chip、tooltip
  app.js           # Cytoscape 初始化、API 封装、子图合并、详情渲染
  vendor/cytoscape.min.js
data/
  pages/*.jsonl    # 分页原始数据
  graph.sqlite     # 图数据库
docs/
  knowledge-graph-sqlite-notes.md
```

---

## 8. 给 Agent 的 Prompt（快速复现模板）

> 把下面整段直接交给 coding agent，可根据具体数据替换 `【】` 中的内容。

```text
你要帮我做一个“知识图谱存储 + 交互式网页展示”项目。请先阅读/扫描真实数据，再实现，不要凭假设写清洗规则。

【目标数据】
- 输入：`data/【source】.json`（或 JSONL/CSV），核心实体键是 `【STD_CODE4】`，共约【1971】条。
- 需要抽取的实体/字段：【机构字段、单位字段（需拆分隔符）、人员字段（若是 JSON 姓名->稳定ID，用 ID 去重并处理同名）、层级分类字段】。

【技术栈约定（默认不换，除非有明确理由）】
1. 存储：SQLite 属性图，单文件 `data/compulsory/graph.sqlite`，三张表：
   nodes(id TEXT PK, type, label, props JSON) / edges(src, dst, type, props JSON, PK(src,dst,type)) / meta(key, value)
   - 节点/边类型固定枚举；节点 id 带类型前缀（如 `std:`、`person:`、`ics:`）。
   - JSON 属性存 props；批量写完再建索引；写临时库后原子替换。
   - 只读查询用 `file:...?...mode=ro`，SQL 全部参数化。
2. 服务：Python 标准库 `ThreadingHTTPServer` + `sqlite3`，无需 Flask/FastAPI。
3. 前端：单页 HTML + 原生 JS + 本地打包的 Cytoscape.js（放 `web/vendor/`，不要依赖 CDN），无构建步骤。
4. 图查询 API 至少包含：
   - GET /api/stats（节点/边统计、数据质量统计、top 入口）
   - GET /api/search?q=&type=&limit=
   - GET /api/node?id=（完整属性 + 分组邻居，每组截断并返回总数）
   - GET /api/expand?id=&limit=（中心 + 邻居子图，返回 truncated/total_incident；ICS 等层级节点自动补祖先链）
   - GET /api/overview?mode=...&min_weight=&limit=（宏观聚合图，不落库，现场聚合）

【建模与清洗要求】
- 实体消歧优先于多连边：稳定 ID 为主键；同名不同 ID 必须分开；同 ID 不同空白写法合并并保留 aliases。没有稳定 ID 的纯文本姓名不要强行并入，要记录数据缺口。
- 跨字段同名机构按规范化名称合并，用 roles 属性和不同边类型区分角色（主管/归口等）。
- 拆分字段前先扫描真实分隔符（如顿号、逗号、分号、斜杠、制表符）和括号结构：
  - 括号内分隔符是否应保留要按语义决定；括号不平衡时要有回退策略并修复截断括号；
  - 属于正式名称的分隔符不能误拆（例如某机构名自带顿号）；
  - 统一全角/半角括号、去末尾“等”、合并空白；规则字段级配置，不能全局一套。
- 层级分类（如 ICS）解析成父子节点和边，标准连到最深节点；物化 level、parent、root、子树计数。
- 把常用指标（degree、去重关联数、子树计数）在 ETL 时算好写入 props；宏观聚合边不落库。
- 构建结束输出并写入 meta：分类计数、空值缺口、解析 warning；校验 integrity_check、无悬空边、主键唯一数。

【前端要求】
- 三栏布局：左侧搜索/类型过滤/视图切换/图例，中间 Cytoscape 画布，右侧节点详情。
- 默认显示宏观聚合全景（约 80~150 节点，边权重视觉映射，过滤低权重边，次要节点默认隐藏标签、hover/选中显示）。
- 搜索定位：点结果 → `/api/expand` 呈现标准中心 ego 子图；单击节点看详情；双击节点合并展开邻居；已有节点/边不重复添加。
- 节点类型用颜色+形状区分；边按关系类型着色；尺寸映射 degree/count；hover tooltip；类型过滤；适应画布/清空；显示截断提示。
- 用加载 token 防止竞态；前端用 DOM API 构造内容（不要用 innerHTML 拼数据文本）；搜索做 debounce；暴露 `window.GBGraph.getCy()` 便于调试。
- 初始位置预设（黄金角螺旋/圆环）避免所有节点在 (0,0) 导致 Cytoscape 边告警；`cose` 布局 `randomize:false` 保留心理地图。

【交付物】
1. `src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py`：清洗+建库+质量统计+校验；
2. `src/gbkg/serve.py`：API + 静态文件服务（防路径穿越）；
3. `web/index.html`、`web/style.css`、`web/app.js`、本地 `cytoscape.min.js`；
4. `README.md` + 本实践笔记式文档（图模型、字段清洗策略、数据缺口、SQL/API 说明、启动命令）；
5. 实际运行构建与页面验证（浏览器点击测试、控制台无 error），并汇报节点/边数量、清洗异常与取舍。

【取舍原则】
- 万级节点/十万级边以内坚持 SQLite 属性图 + Cytoscape，不引入重图库；只有需要 Cypher/图算法或大规模同屏渲染时才升级到 Kùzu/Neo4j/Sigma。
- 不要为“看起来关系多”而牺牲实体准确性；数据缺口透明记录。
- 优先可复现、零部署、离线可用、易调试。
```
