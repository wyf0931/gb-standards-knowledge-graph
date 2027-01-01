# PROGRESS — 国家标准知识图谱

> **单一写入者：Project Manager（本 Agent）**。其他角色只读；状态变更由本文件记录，证据落盘于仓库。
> 更新原则：只记已验证交付物，不写「快好了 / 90%」。

## FinOps 项目会话白名单（sessionIds）

- **状态**：✅ 已登记（2027-01-01 扩容）
- **白名单**：`[44504, 63226]`
  - `#44504`：根会话，`team` / Engineering Squad，kind=team（启动 → 设计系统重构轮）
  - `#63226`：根会话，`team` / Product Delivery Studio，kind=team（2027-01-01 UI 组件风格 v2 轮；经 `get_project_cost_report` 复核，本轮会话即归属该根 session）
- **说明**：工作区内另有 `#36439`（chat，「给我介绍一下这个项目的技术栈」，profile=coder）为无关杂项会话，**不计入本项目账本**。
- 汇报成本统一调用 `get_project_cost_report(scope="sessions", sessionIds=[44504, 63226])`；`workspace` 口径仅在需要对比「工作区噪声占比」时参考。

---

## 1. 当前状态（截至 2027-01-01，含 UI 组件风格 v2 轮）

| 项目 | 状态 | 证据 / 说明 |
|---|---|---|
| 启动与账本建立 | ✅ 已完成 | `HANDBOOK.md`、`USER_STORIES.md`、`PROGRESS.md` |
| UI/UX 审查（full） | ✅ 已完成 | `docs/UIUX_AUDIT.md`：评分 **34/50**，结论「**否**（未达国际顶尖，接近一线可用）」；2 条实证 Major |
| UI 打磨（续作轮） | ✅ 已完成并复测 | `hintDockOverlap true→false`；390px 画布 `144px→390px`；边标签 `8px→12px` 且默认 `text-opacity:0`（hover/选中点亮）；节点标签 `9px→12px`（令牌 `--node-label-fs`）；light `--bg: #e6ecf5`；**顶栏修复轮追加**：品牌徽标 emoji `⚛` → 内联 SVG 六边形节点标记 + 内联 data-URI favicon；≤900px 顶栏两行响应式（品牌+抽屉按钮+主题按钮 / 数据集胶囊整行 `overflow-x:auto`）；`tests/uiux_runtime_check.mjs` 新增 4 个顶栏断言（`topbarToggleWrapped` / `topbarOverlaps` / `narrowHorizontalOverflow` / `narrowDrawerBtnWrapped`） |
| 主题切换图标换行修复 | ✅ 已修复 | 根因：`.topbar-right` 此前无任何 CSS 规则 → 块级容器 → 主题按钮被挤到第二行；`web/style.css` 新增 `.topbar-right { display:flex; align-items:center; gap:var(--sp-3); flex:0 0 auto; min-width:0; margin-left:auto }` + `.theme-toggle` 固定 36×36 不收缩；证据 `docs/audit/uiux5-light.png`、`docs/audit/uiux5-runtime_check.json`（`toggleStatsTopDelta:0`、`topbarToggleWrapped:false`、`ok:true`） |
| 390px 顶栏重叠（R-7） | ✅ 已修复 | 证据 `docs/audit/uiux5-narrow-390.png`、`docs/audit/uiux5-runtime_check.json`：`topbarOverlaps:[]`（1440 与 390 两处均空）、`narrowDrawerBtnWrapped:false`、`narrowHorizontalOverflow:false`、`docScrollWidth:390`、`drawerBtnClientHeights:[34,34]`、`ok:true` |
| 对比度审计（v1 口径，已被 v2 取代） | ✅ PASS | `tests/contrast_audit.py --json`（v1 口径）：文本 **66/66**、非文本 **16/16**，最小文本余量 **4.79:1**（light `--text-subtle`/`--bg`，基线 4.62:1），最小非文本余量 **3.09:1**（light `--border-strong`/`--bg`）。**2027-01-01：v2 门禁改为 A/B/C/D/E/F/G，见下「UI 组件风格 v2 门禁实测」行** |
| 拖拽跟随 | ✅ PASS | 运行时 5 组坐标断言误差 **0**（`.qa-tmp/uiux4/runtime_check.json`，原始件 `docs/audit/uiux4-runtime_check.json`）；`draggingClassLeft:0` |
| 单元测试 | ✅ 全绿 | `unittest discover -s tests`：**Ran 62 tests, OK**（日志 `.qa-tmp/logs/unittest.log`） |
| 设计系统三层重构（tokens/ui/style） | ✅ 已完成，QA PASS | `web/tokens.css`（令牌唯一事实源，light/dark 成对；light `--bg #e9edf3`、`--accent #1c4fd6`、`--border-strong #71829a`）＋ `web/ui.css`（`ui-` 前缀组件库，零字面色值）＋ `web/style.css`（仅应用外壳布局，零字面色值）；`web/index.html` 按 tokens→ui→style 引入并挂 `ui-` 类，`web/app.js` 类名迁移、令牌名未改。证据：`docs/qa/QA_REPORT.md`「设计系统重构核验（uiux6）」Verdict **PASS**（0 Blocker / 0 Major）、`docs/audit/uiux6-{light,dark,narrow-390}.png`、`docs/audit/uiux6-runtime_check.json`（`ok:true`，顶栏单行/两行 + 390 无溢出 + 拖拽 5 组坐标全对齐）、`logs/qa/{contrast.json,unittest.log,hex.log,runtime.log}`：对比度 文本 **66/66**、非文本 **16/16**（最小文本 **4.80:1**、最小非文本 **3.28:1**，均高于前值 4.79 / 3.09）、`Ran 62 tests OK`、硬编码色值 grep **0 命中**；**未引入 daisyUI**（项目无 npm 构建链）。残余 Minor：`ui.css:536-537` / `style.css:290` 字面圆角 6/4/2px（见 §2）；未验证：键盘/读屏 a11y、390 深色、交互 E2E、recommended 37 万节点性能 |
| 设计规范文档 DESIGN_SYSTEM.md（v1） | ⚠️ 已被取代（历史留档） | `docs/DESIGN_SYSTEM.md`：理念三原则 + 令牌表 + 组件目录（btn/card/field/select/segmented/chip/badge/kbd/list/row/empty/skeleton/loading/toast/tooltip/scrim/dock/hint/props/actions/section/callout）+ Do/Don't + 新增组件 checklist + 门禁命令（`tests/contrast_audit.py`、`tests/uiux_runtime_check.mjs`）；`tests/contrast_audit.py` 令牌路径改为 `tokens.css` 优先 / `style.css` 回退。**2027-01-01：已被 `docs/DESIGN.md`（v2）取代；文件顶部废弃横幅已存在（QA 第 1 轮 §5 核验），正文未改；「交互控件必须有 3:1 边框」红线作废** |
| **UI 组件风格 v2 · 研究** | ✅ 已完成 | `docs/research/2026-ui-component-philosophy.md`（2026-12-31，第一手证据版）：2025–2026 主流是「**边框降级为 1.1–1.5:1 发丝线 + 色调色块 + 状态层**」；W3C 1.4.11 明确「不要求控件有指示点击区的视觉边界」→ v1「交互控件必须有 3:1 边框」属**过度合规、噪声的制度性来源**；顺带定位 light `--surface-3`（L*92.8）比 `--bg`（L*93.6）更暗的非单调 bug |
| **UI 组件风格 v2 · 设计规范** | ✅ 已交付 | `docs/DESIGN.md`（v2「色块优先 / Tonal Surfaces」，取代 `docs/DESIGN_SYSTEM.md` v1）：五原则（P1 单重边界 / P2 容器零边框 / P3 线只有两档：装饰 ≤1.5:1、承重 ≥3:1、禁 1.5–3:1 中间带 / P4 承重线白名单 / P5 一区一强调块）、Do/Don't、令牌表、组件规范、噪声预算 N1–N8、门禁 A–G、迁移清单 |
| **UI 组件风格 v2 · 实现** | ✅ 已完成（QA 三轮复核通过） | `web/tokens.css`（新增 `--ctl-bg/-hover/-on-page`、`--ctl-active-bg`、`--accent-soft-hover`、`--scroll-thumb`、`--line-decor/-inset/-strong`、`--r-xs`、`--dur-fast/-panel`、`--ctl-h*`、`--lh-body/-tight`；**删除** `--border*`、`--surface-3`、`--shadow-topbar`）、`web/ui.css`（控件零边框 + 单一填充、卡片/顶栏无阴影、删除 `.ui-elev-*`、新增 `.ui-stat`、末尾 forced-colors 兜底块、去 CJK 字距/uppercase）、`web/style.css`（顶栏去阴影、滚动条/图例改令牌）、`web/index.html`（仅注释）、`web/app.js`（`renderStats` 改 `.ui-stat`，25 个契约令牌未动）、`tests/contrast_audit.py`（v2 门禁重写：新增 C 上限 / D ΔL\* / E / F / G 噪声预算）；记录 `docs/IMPLEMENTATION_NOTES_v2.md` |
| **UI 组件风格 v2 · 提案页与截图** | ✅ 已落盘 | 提案页 `docs/audit/style-tile-v2.html`（亮/暗可切换）；截图 `docs/audit/uiux7/shot-{light,dark,narrow-390}.png`（coder 交付）与 QA 重拍 `docs/audit/uiux8/shot-{light,dark,narrow-390}.png`（与 uiux7 **逐像素一致**，可复现）；运行时 `docs/audit/uiux7/runtime_check.json`、`docs/audit/uiux8/runtime_check.json` |
| **UI 组件风格 v2 · QA 独立复核（三轮）** | ✅ PASS | **第 1 轮** `docs/qa/QA_REPORT_v2.md`：**PASS-with-Minor**（0 Blocker / 0 Major / 3 Minor）；**第 2 轮** `docs/qa/QA_REPORT_v2_round2.md`：**PASS**（3 Minor 全部 **CLOSED**；新观察 O1/O2/O3 非阻塞）；**第 3 轮**（O1 回归 smoke）`docs/qa/QA_REPORT_v2_round2.md §9`：**PASS**，**O1 CLOSED**（逗号选择器多行/三片段变体均 exit 1 + `FAIL kind="N1"`）；残余仅 O2 已知边界（N1 不扫 `web/style.css`，代码评审兜底） |
| **UI 组件风格 v2 · 门禁实测（QA 独立实跑）** | ✅ PASS | `tests/contrast_audit.py --json` **exit 0**：A 文本 **94/0**、B 非文本下界 **26/0**、C 上限 **20/0**、D ΔL\* **14/0**、E/F/G 全 PASS（F-1 令牌格式 PASS、F-2 字面色值 0、E forced-colors 块 PASS、G N1 越界 0 / N8 全为 0）；最紧余量：C `--line-decor`（dark `#263146` / `--bg #0b1220`）**1.44:1**（阈值 ≤1.5，余 **0.06**）、A **4.70:1**（余 0.20）、B **3.28:1**（余 0.28）、D ΔL\* **3.2**（余 0.20）；`unittest` **Ran 62 tests, OK**；`node tests/uiux_runtime_check.mjs` **exit 0 / `ok:true`**；`web/ui.css`+`style.css` 字面色值 **0 命中**、旧令牌/旧类名（`--border*`/`--surface-3`/`--shadow-topbar`/`--btn-bd`/`ui-elev`/`stat-pill`）残留 **0 命中**；QA 独立 computed-style 探针 **42/42 PASS**（第 1 轮）。证据：`logs/qa/contrast-v2.json`、`logs/qa/qa-v2/`、`logs/qa/qa-v2-fix/`、`logs/qa/qa-v2-round2/`、`logs/qa/qa-v2-fix2/`、`logs/qa/qa-v2-round3/` |
| 独立核验（QA） | ✅ PASS（smoke） | `docs/qa/QA_REPORT.md`：Verdict **PASS**，3 条指定命令 exit 0；追补核验（节点字号）亦 **PASS**；Blocker/Major = 0 |
| 挖掘口径修复 | ✅ 已完成 | `src/gbkg/src/gbkg/mining/queries.py` 新增 `STATE_CURRENT` 过滤（`oldest` 只取 `state=现行`）；`src/gbkg/src/gbkg/mining/report.py` §发现2 补口径脚注；`docs/BUSINESS_INSIGHTS.md` 已重生成（17:54:55）并与源库 COUNT 对账一致 |
| 对外能力面（CLI + MCP） | ✅ 已交付 | `src/gbkg/core.py` / `gbkg`（CLI）（9 子命令）/ `src/gbkg/mcp.py`（8 工具，stdio JSON-RPC 2.0）＋ `docs/MCP_CLI.md`（实跑标注） |
| 自动化分析管线 | ✅ 已交付 | `src/gbkg/src/gbkg/mining/queries.py` + `src/gbkg/src/gbkg/mining/report.py`；产物 `analysis/{all,compulsory,guidance,recommended}.json` + `docs/BUSINESS_INSIGHTS.md` |
| 性能基线 | ⛔ 未测 | 首屏/展开/拖拽耗时与 37 万节点数据集未测；`FOLLOW_MAX_FOLLOWERS=8000` 上限分支未触发 |

### Epic / Story 状态总览

| Epic | 状态 | 已完成 | 待收口 | 阻塞 |
|---|---|---|---|---|
| EPIC-1 UI/UX 重设计 | 🔄 基本完成 | US-1.1、US-1.2 主体；**组件风格 v2 横切**（✅ QA 三轮 PASS） | US-1.3 加载骨架、US-1.4 键盘/读屏运行时、US-1.5 三数据集切换 | 无 |
| EPIC-2 节点拖拽跟随 | ✅ 已完成 | US-2.1、US-2.2、US-2.3 | 无（大图上限分支见 §5） | 无 |
| EPIC-3 MCP + CLI | ✅ 已完成 | US-3.1、US-3.2、US-3.3、US-3.4 | 无 | 无 |
| EPIC-4 数据挖掘与商业价值 | ✅ 已完成 | US-4.1、US-4.2、US-4.3 | 无（口径选项见 §5） | 无 |

图例：📋 待开始 · 🔄 进行中 · ✅ 已完成 · ⛔ 阻塞

| Story | 状态 | 证据 |
|---|---|---|
| US-1.1 主题系统与设计令牌 | ✅ | `docs/UIUX_AUDIT.md` §1（对比度 0 FAIL）、§2.1（主题切换 + 持久化）；`tests/contrast_audit.py` |
| US-1.2 视觉层级与信息密度 | ✅ 主体 | `docs/UIUX_AUDIT.md` §4 评分 34/50；2 条 Major（hint/dock 重叠、390px 画布）已修复并经 uiux3/uiux4 复测 |
| US-1.3 空态 / 加载态 / 错误态 | 🔄 部分 | 空态/错误 toast 已有；**加载骨架未实现**（审计 §4 维度 7 = 3 分） |
| US-1.4 微交互与可访问性 | 🔄 部分 | `focus-visible` 覆盖 6 类控件、`prefers-reduced-motion` 令牌存在；**键盘遍历 / 读屏运行时未验证** |
| US-1.5 三数据集与全景一致性 | 🔄 部分 | 仅 compulsory 实跑；recommended / guidance 未做运行时截图与切换回归 |
| US-2.1 拖拽一阶邻居跟随 | ✅ | 5 组坐标断言误差 0（`docs/audit/uiux4-runtime_check.json`） |
| US-2.2 跟随范围可配置 | ✅ | 一阶 / 全部可见 / 关闭三档均坐标断言 PASS |
| US-2.3 附属属性跟随 | ✅ | 选中态排除逻辑双向验证（`draggingClassLeft:0`）；标签随节点渲染 |
| US-3.1 只读查询核心 | ✅ | `src/gbkg/core.py` + `tests/test_src/gbkg/core.py`（62 条中） |
| US-3.2 CLI | ✅ | `gbkg`（CLI） 9 子命令，`docs/MCP_CLI.md` §6 实跑输出 |
| US-3.3 MCP Server | ✅ | `src/gbkg/mcp.py` 8 工具；`tests/test_mcp_server.py` 含 `test_readonly_db_not_mutated` |
| US-3.4 对外文档 | ✅ | `docs/MCP_CLI.md`（每段标注 `[实跑 2026-12-31]`） |
| US-4.1 可复跑分析管线 | ✅ | `src/gbkg/src/gbkg/mining/queries.py`、`src/gbkg/src/gbkg/mining/report.py`；`analysis/*.json` |
| US-4.2 商业价值洞察报告 | ✅ | `docs/BUSINESS_INSIGHTS.md`（17:54:55 重生成，含口径脚注与置信度） |
| US-4.3 洞察→机会映射 | ✅ | 同报告 §4 商业价值机会矩阵（O1–O6，含优先级与置信度） |

## 2. 待办（Backlog，按关键路径排序）

> 已出队（2026-12-31 顶栏修复轮，证据见 §1 / §4 R-7）：`390px 顶栏重叠`、`主题切换图标换行`。
> 已出队（2026-12-31 设计系统重构轮）：**无** —— 本轮未闭环任何既有 backlog 条目（`ui-skeleton` 组件已入组件库，但 US-1.3 加载态接线仍未验证，保留在列）。
> 已出队（2027-01-01 UI 组件风格 v2 轮）：① **字面圆角收敛**（`web/ui.css` / `web/style.css` 已无 6/4/2px 字面圆角，全部走 `--r-*`，仅剩 `0` / `50%` / `var(--r-*)`；QA 第 2 轮 §4 grep + 第 3 轮零残留佐证）；② **设计规范 v1 → v2 迁移**（`docs/DESIGN.md` 为唯一事实源，`docs/DESIGN_SYSTEM.md` 顶部废弃横幅、`docs/` 无指向 v1 的活引用，QA 第 2 轮 §4）；③ **令牌改名** `--border* → --line-decor/-inset/-strong`、`--surface-3`/`--shadow-topbar`/`--btn-bd` 删除（`web/` 残留 **0 命中**，QA 第 2 轮 §4）。

1. **US-1.3 加载态骨架 / 进度反馈** — 当前仅 `--accent` 文字。Owner: coder
2. **US-1.4 键盘遍历（Tab 顺序）+ 读屏 + `prefers-reduced-motion` 运行时验证** — Owner: QA
3. **抽屉交互运行时验证**（`#toggleLeft` / `#toggleRight` / `#drawerScrim` / 焦点转移 / `aria-expanded` 翻转）— Owner: QA
4. **边标签点亮时机运行时断言**（hover/选中 `.lit` → `text-opacity`）— 目前仅源码确认（`app.js:280/283/791/796/1341/1347`）。Owner: QA
5. **US-1.5 三数据集切换回归**（recommended / guidance 截图 + 切换 ≥2 次无 console error）— Owner: QA
6. **性能基线**（首屏可交互、展开、拖拽帧率；recommended 37 万节点）— Owner: QA；校准所有 `[Hypothesis / 待校准]` 阈值
7. **`FOLLOW_MAX_FOLLOWERS=8000` 上限分支验证** — Owner: QA
8. **「超龄现行」口径决策**：`aged_10y=936`（全量，含 119 项即将废止）vs 纯现行 `817` — 已由脚注声明，是否切换为默认口径待 Product Manager 确认
9. **`data/raw/iso/iso_deliverables_metadata.csv|jsonl` 来源与归属**确认（非本项目 Story 范围）
10. **视觉打磨（非阻断）**：品牌辨识度 2/5（徽标已换 SVG，评分待重评，v2 未重评）、右栏空态后约 500px 空白无引导 — 归 EPIC-1 后续迭代。（浅色「层次偏平」在 v2 已由 QA 视觉走查确认「层级清晰」：卡片 `--surface` vs 页面 `--bg` + 圆角 + 留白，见 `docs/qa/QA_REPORT_v2.md §4`）
11. **新文件入版本控制**：`web/tokens.css`、`web/ui.css`、`tests/` 当前为 git 未跟踪，需 `git add` 后随本轮提交（否则他人/CI 拉取缺令牌、组件库与门禁脚本）；QA 第 3 轮 `git status --porcelain web tests` 记录：`M web/app.js`、`M web/index.html`、`M web/style.css`、`?? tests/`、`?? web/tokens.css`、`?? web/ui.css` — Owner: coder
12. **N1 噪声门禁覆盖盲区（O2，已知边界）**：`tests/contrast_audit.py` 的 N1（容器边框数=0）只扫描 `web/ui.css`，**不扫描 `web/style.css`（外壳层）**；与 `docs/DESIGN.md §5.3` 口径一致，且 `web/style.css:198` 的 `.sidebar::-webkit-scrollbar-thumb { border: 2px solid transparent }`（滚动条留白技巧）若纳入会被误判，故本轮不改 — **代码评审兜底**，是否扩面待后续迭代决策 — Owner: QA/coder

## 3. 已完成

- [x] `HANDBOOK.md`：项目定位、启动方式、关键路径、三数据集、API 面、角色分工、约定。
- [x] `USER_STORIES.md`：4 Epic / 15 Story，INVEST + Given/When/Then，无故事点。
- [x] `PROGRESS.md`：本文件（单一写入）。
- [x] `docs/UIUX_AUDIT.md`：full 模式审查（对比度实测 + 运行时截图 + 拖拽断言 + 评分卡 34/50，结论「否」）。
- [x] `docs/audit/uiux2|uiux3|uiux4-{light,dark,narrow-390}.png` + 对应 `*-runtime_check.json`（三轮截图与断言留档）。
- [x] UI 打磨（续作轮）：`hintDockOverlap true→false`；390px 画布 `144→390px`；边标签 `8px→12px` + 默认 `text-opacity:0`；节点标签 `9px→12px`（`--node-label-fs`）；light `--bg` 加深至 `#e6ecf5`。
- [x] `tests/contrast_audit.py`：文本 66/66、非文本 16/16 PASS（0 FAIL）。
- [x] `docs/qa/QA_REPORT.md`：smoke PASS + 追补（节点字号）PASS；Blocker/Major = 0；62 条单测全绿。
- [x] `src/gbkg/core.py` / `gbkg`（CLI） / `src/gbkg/mcp.py` + `tests/test_src/gbkg/core.py` / `test_kg_cli.py` / `test_mcp_server.py`。
- [x] `docs/MCP_CLI.md`：CLI 9 子命令 + MCP 8 工具对外契约（实跑标注）。
- [x] `src/gbkg/src/gbkg/mining/queries.py`（含 `STATE_CURRENT` 过滤）+ `src/gbkg/src/gbkg/mining/report.py`（§发现2 口径脚注）。
- [x] `docs/BUSINESS_INSIGHTS.md` 重生成并与源库 COUNT 对账一致；`analysis/*.json`。
- [x] **UI 组件风格 v2**：研究 `docs/research/2026-ui-component-philosophy.md`、规范 `docs/DESIGN.md`、实现（`web/tokens.css` / `ui.css` / `style.css` / `index.html` / `app.js` / `tests/contrast_audit.py`）、提案页 `docs/audit/style-tile-v2.html`、截图 `docs/audit/uiux7|uiux8/`；QA 三轮 PASS（`docs/qa/QA_REPORT_v2.md`、`docs/qa/QA_REPORT_v2_round2.md` §9）。

## 4. 阻塞与风险（RAID 摘要，详表见 `RAID.md`，待创建）

| ID | 类型 | 描述 | Owner | 影响 | 状态 | 缓解 / 升级触发点 |
|---|---|---|---|---|---|---|
| R-1 | 风险 | 无改动前性能基线（首屏可交互、37 万节点拖拽帧率） | QA & Eval Engineer | 无法验证性能不回退 | 🔴 开放 | 先测基线再改；US-1.5 / US-2.1 大图验收前必须落盘 |
| R-2 | 风险 | 对比度审计依赖人工走查 | QA & Eval Engineer | US-1.1 验收延期 | 🟢 已缓解 | `tests/contrast_audit.py` 令牌级自动计算（v1 口径 66/66 + 16/16 PASS；v2 改为 A–G 门禁，A 94/0、B 26/0、C 20/0、D 14/0）；残余：**再调令牌前须复跑本脚本** |
| R-3 | 风险 | recommended 37 万节点 / 99 万边查询与渲染可能慢 | coder | US-1.5 / US-2.2 体验 | 🔴 开放 | 先测 `overview`/`expand` 基线；必要时加索引或缓存；`FOLLOW_MAX_FOLLOWERS=8000` 上限分支未验证 |
| R-4 | 风险 | MCP 协议版本与传输方式未定 | coder + 集成方 | US-3.3 返工 | 🟢 已关闭 | 已定 stdio / JSON-RPC 2.0（protocolVersion `2024-11-05`）、8 工具 schema 落盘于 `docs/MCP_CLI.md`；残余：未对接真实外部 MCP 客户端 |
| R-5 | 风险 | 商业洞察被误读为「预测结论」 | Product Manager | 误导决策 | 🟢 已缓解 | 报告含口径脚注、`[已核实]` 标注、§局限声明「无外部校验」 |
| R-6 | 风险 | light `--border-strong`/`--bg` 余量降至 **3.09:1**（离 3.0 仅 0.09） | coder | 后续调色易击穿 WCAG 1.4.11 | 🟢 已关闭（v2 取代） | v2 令牌重构后 `--border*` 已删除（残留 0 命中）；新最紧余量项见 R-10 |
| R-7 | 缺陷 | 390px 顶栏数据集胶囊与统计数字视觉重叠/截断（QA Minor） | coder | 窄屏可用性 | 🟢 已关闭 | 已修复：`web/style.css` 新增 `.topbar-right` 规则 + ≤900px 顶栏两行（数据集胶囊整行 `overflow-x:auto`）；证据 `docs/audit/uiux5-narrow-390.png`、`docs/audit/uiux5-runtime_check.json`（`topbarOverlaps:[]`、`narrowHorizontalOverflow:false`、`narrowDrawerBtnWrapped:false`、`docScrollWidth:390`、`ok:true`）；断言已补入 `tests/uiux_runtime_check.mjs` |
| R-9 | 风险 | 窄屏断点隐藏 `.stats`（`display:none`）后，顶栏信息密度与统计数字可发现性需复查；390 暗色主题无截图 | coder / QA | 窄屏信息可发现性 | 🟡 观察 [待验证] | 证据缺 390 暗色截图；若产品要求窄屏可见统计，需另设入口（如抽屉内）。升级触发点：下一轮 UI 评审 |
| R-10 | 风险 | v2 最紧余量：C 类上限 dark `--line-decor`（`#263146`）/ `--bg`（`#0b1220`）= **1.44:1**，离上限 1.5 仅 **0.06** | coder / QA | 调深装饰线即触发 C 类门禁 FAIL（退出码 1） | 🟡 观察 | 任何 `--line-decor` / `--bg` 调整前必跑 `tests/contrast_audit.py`；证据 `logs/qa/qa-v2-round2/contrast-r2.log`、`logs/qa/qa-v2-round3/clean-contrast.json` |
| R-11 | 风险 | N1 噪声门禁不覆盖 `web/style.css`（O2）：外壳层若加回容器边框，对比度脚本不报警 | QA / coder | 「消除边框套边框」在 `style.css` 层无自动门禁 | 🟡 观察（已知边界） | 与 `docs/DESIGN.md §5.3` 口径一致；代码评审兜底；运行时 computed-style 探针可兜（`docs/qa/QA_REPORT_v2.md §1.1`）；扩面决策待后续迭代 |
| R-8 | 风险 | 「超龄标准」口径 `aged_10y=936` 含 119 项即将废止，纯现行 817 | Product Manager | 对外数字被质疑 | 🟢 已声明 | `docs/BUSINESS_INSIGHTS.md` §发现2 脚注已声明；是否切换默认口径待 PM 决策 |

图例：🔴 开放 · 🟡 观察/部分 · 🟢 已缓解/关闭

## 5. 未验证条件（待 QA / coder 证据）

- [ ] 抽屉交互行为：`#toggleLeft`/`#toggleRight` 展开收起、`#drawerScrim` 遮罩关闭、焦点转移、`aria-expanded` 翻转（仅布局快照，未点击）。
- [ ] 边标签点亮时机：`.lit` 类在 hover / 选中时点亮仅源码确认，未做运行时 `text-opacity` 断言。
- [ ] 真实键盘遍历 Tab 顺序、读屏器、`prefers-reduced-motion` 运行时实测。
- [ ] `FOLLOW_MAX_FOLLOWERS=8000` 上限分支（首屏仅 111 节点，未触发）。
- [ ] 并发 / 长时拖拽性能与内存。
- [ ] recommended / guidance 数据集上的运行时截图与切换回归（所有运行时证据均在 compulsory / 8765 共享实例）。
- [ ] 首屏 / 展开 / 拖拽性能基线（所有 `[Hypothesis / 待校准]` 阈值未校准）。
- [ ] 对比度脚本的「装饰/信息」项为脚本信息项、不计门禁（v1 口径 8 条，1.05–1.46:1；**v2 口径 6 条信息项**，QA 第 2/3 轮一致）；若未来纳入门禁需先定义口径。
- [x] `src/gbkg/core.py`、`data/raw/iso/iso_deliverables_metadata.csv|jsonl` 归属 — `src/gbkg/core.py` 已确认为 CLI/MCP 共享只读查询核心；`data/raw/iso/iso_deliverables_metadata.*` 仍未纳入任何 Story（非本项目交付物）。
- [x] `src/gbkg/serve.py` 只读模式 / 数据集校验 — 已由 `tests/test_src/gbkg/core.py`、`test_mcp_server.py` 覆盖只读不变量。

### 5.1 UI 组件风格 v2 未验证清单（2027-01-01，QA 三轮一致口径，未扩面）

- [ ] `@media (forced-colors: active)` 的**真实渲染**（无头浏览器不模拟高对比模式；仅断言兜底块存在 + 选择器白名单 + N1 豁免）。
- [ ] `--shadow-2` 浮层（dock / hint / tooltip / toast）在 `--canvas` 上的**可分离性量化**（`--surface` vs `--canvas` 仅 1.03:1，仅 light/dark/390 三张截图人工确认，未量化）。
- [ ] **原生 checkbox** 未勾选边界的 3:1（UA 绘制，无令牌可测；`accent-color: var(--accent)` 已保留）。
- [ ] `color-mix()` 派生叠加层（加载遮罩 `--canvas 74%`、scrim）的**实际合成结果**（审计脚本只读令牌，不在门禁口径内，`DESIGN.md §5.4` 已声明）。
- [ ] **分段激活片「拇指感」观感**（内描边 + `--shadow-1` 合成观感仅截图人工确认，未做像素/感知实验）。
- [ ] **状态视觉未逐一截图**：hover / pressed / disabled / 骨架 / 错误 toast / tooltip 气泡 / 抽屉打开态（仅 `CSS.forcePseudoState` 验证下拉 hover 与键盘 Tab 聚焦）。
- [ ] **非 Chromium 浏览器**：仅 `chrome-headless-shell 1248`（macOS arm64），未测 Firefox / Safari / Windows。
- [ ] **动效性能**（`--dur-fast/-panel`、`prefers-reduced-motion`）未实测。
- [ ] **37 万节点性能**（recommended 数据集）— 与 §5 既有性能基线项同口径，未测。
- [ ] O2：`web/style.css` 不在 N1 扫描面（已知边界，见 §2 第 12 条 / R-11）。

## 6. 变更记录

| 日期 | 变更 | 原因 |
|---|---|---|
| 2026-12-31 | 建立 `HANDBOOK.md` / `USER_STORIES.md` / `PROGRESS.md` | L 级项目启动 |
| 2026-12-31 | 首次 FinOps 建账：登记白名单 `[44504]`，剔除无关会话 `#36439` | FinOps 分账要求 |
| 2026-12-31（续作） | 重写 §1/§2/§3/§5/§6：状态从「代码改动未开始」更新为磁盘真实状态（4 个 Epic 全部落地，EPIC-1 剩 3 条收口） | 依据 `docs/qa/QA_REPORT.md`、`docs/UIUX_AUDIT.md`、`docs/MCP_CLI.md`、`docs/BUSINESS_INSIGHTS.md`、`docs/audit/*` 落盘证据 |
| 2026-12-31（续作） | 记录 UI 打磨复测结果：`hintDockOverlap true→false`、390px 画布 144→390px、边标签 8→12px + 默认隐藏、节点标签 9→12px、light `--bg` 加深后最小文本余量 4.62→4.79:1 | QA uiux3 / uiux4 两次 smoke PASS |
| 2026-12-31（续作） | RAID 更新：R-2 / R-4 / R-5 关闭或缓解；新增 R-6（3.09:1 余量）、R-7（390px 顶栏 Minor）、R-8（aged_10y 口径） | 审查与 QA 实测发现 |
| 2026-12-31（续作） | 追加 `## FinOps 成本复盘（2026-12-31）` | 成本透明与效率复盘要求 |
| 2026-12-31（顶栏修复轮） | ① `web/style.css` 新增 `.topbar-right` 规则（根因：该类无 CSS → 块级容器 → 主题按钮换行）+ `.theme-toggle` 固定 36×36 + ≤900px 顶栏两行；② `web/index.html` 品牌徽标 emoji `⚛` → 内联 SVG 六边形节点标记 + 内联 data-URI favicon；③ `tests/uiux_runtime_check.mjs` 新增 4 个顶栏断言（任一命中退出码非 0）；④ 落盘 `docs/audit/uiux5-{light,dark,narrow-390}.png` 与 `uiux5-runtime_check.json`（`ok:true`）；QA smoke PASS（对比度 66/66 + 16/16、`Ran 62 tests OK`） | 用户点名修复 light/dark 图标换行与 390px 顶栏重叠，并替换品牌徽标 |
| 2026-12-31（设计系统轮） | ① 拆分 `web/tokens.css`（令牌唯一事实源）+ `web/ui.css`（`ui-` 组件库）+ `web/style.css`（仅外壳布局），`index.html` 按 tokens→ui→style 引入、`app.js` 类名迁移到 `ui-*`；② 新增 `docs/DESIGN_SYSTEM.md`（三原则/令牌表/组件目录/Do-Don't/新增组件 checklist/门禁命令）；③ `tests/contrast_audit.py` 令牌路径改为 `tokens.css` 优先；④ 配色微调 light `--bg #e9edf3`、`--accent #1c4fd6`、`--border-strong #71829a`；⑤ QA 实测 PASS：对比度 66/66 + 16/16（最小文本 4.80:1、最小非文本 3.28:1）、62 单测 OK、uiux6 运行时 `ok:true`、硬编码色值 0 命中；**未引入 daisyUI，理由：项目无 npm 构建链**（无前端打包工具，外链 CDN 会带来离线/内网可用性风险） | 用户要求把 WebUI 从「只有令牌、组件随手写」升级为自研零构建设计系统，统一视觉与可维护性 |
| 2026-12-31（v2 研究） | `docs/research/2026-ui-component-philosophy.md`：2025–2026 主流 = 发丝线（1.1–1.5:1）+ 色调色块 + 状态层；W3C 1.4.11 不要求控件有视觉边界 → v1「控件必须 3:1 边框」红线判为过度合规（噪声制度来源）；发现 light `--surface-3`（L*92.8）比 `--bg`（L*93.6）更暗的非单调 bug | 用户要求「去掉边框套边框的视觉噪音」 |
| 2026-12-31（v2 设计 + 实现） | `docs/DESIGN.md`（v2「色块优先 / Tonal Surfaces」取代 `docs/DESIGN_SYSTEM.md` v1，v1 顶部废弃横幅）；`web/tokens.css` / `ui.css` / `style.css` / `index.html` / `app.js` / `tests/contrast_audit.py` 落地（新增 C 上限 / D ΔL\* / E / F / G 门禁）；提案页 `docs/audit/style-tile-v2.html`、截图 `docs/audit/uiux7/`；记录 `docs/IMPLEMENTATION_NOTES_v2.md` | 同上 |
| 2027-01-01（v2 QA 第 1 轮） | `docs/qa/QA_REPORT_v2.md`：**PASS-with-Minor**（0 Blocker / 0 Major / 3 Minor）；A 94/0、B 26/0、C 20/0、D 14/0、E/F/G PASS；独立探针 42/42；负向注入 8 例中 7 例拦截（G 类 N1 可绕过 → Minor-1） | QA 独立复跑，未采信 coder 自验数字 |
| 2027-01-01（v2 收口修复 1） | 修 3 Minor：N1 升格硬门禁 + 选择器级白名单（Minor-1）、`color-mix()` 令牌改为结构化 `FAIL kind="format"` 且不抛 Traceback（Minor-2）、`web/index.html:11` 注释改指 `docs/DESIGN.md`（Minor-3）；证据 `logs/qa/qa-v2-fix/` | 同上 |
| 2027-01-01（v2 QA 第 2 轮） | `docs/qa/QA_REPORT_v2_round2.md`：**PASS**（3 Minor 全部 **CLOSED**）；新观察 O1（N1 逗号选择器可绕过）/ O2（N1 不扫 `style.css`）/ O3（笔记过期）非阻塞 | 同上 |
| 2027-01-01（v2 收口修复 2） | 修 **O1**（N1 白名单改为按逗号拆分逐片段判定，任一片段越界即整条计入并进 `hard_fail`）+ **O3**（`docs/IMPLEMENTATION_NOTES_v2.md:44` 改述），**O2 记注不改**；证据 `logs/qa/qa-v2-fix2/` | 同上 |
| 2027-01-01（v2 QA 第 3 轮） | `docs/qa/QA_REPORT_v2_round2.md §9`：**PASS**，**O1 CLOSED**（多行 / 三片段逗号选择器均 exit 1 + `FAIL kind="N1"`）；干净代码 `contrast_audit.py` exit 0 + `Ran 62 tests OK`；工作区 `web/`+`tests/` 零残留 | 仅 O1 回归 smoke |
| 2027-01-01（PM 收口记账） | 本文件：§1 新增 v2 六行、§2 出队「字面圆角收敛 / v1→v2 迁移 / 令牌改名」并登记 O2 已知边界、§4 关闭 R-6 并增 R-10/R-11、§5 增 v2 未验证清单、FinOps 白名单扩为 `[44504, 63226]` 并补 2027-01-01 成本复盘 | 只记账，不跑测试、不改代码 |

---

## FinOps 成本复盘（2026-12-31）

- **口径**：`get_project_cost_report(scope="sessions", sessionIds=[44504])`（单项目精准分账；`workspace` 口径含无关会话 `#36439`，不作主口径）
- **采样时点**：2026-12-31T10:04:19Z（UTC，对应 18:04 CST）
- **工作区噪声对比**：workspace 口径 25,436,706 tokens / 2 sessions / 命中率 87.2%；本项目 18,993,201 tokens / 1 session / 命中率 90.0% —— 剔除的 `#36439` 占 6,443,505 tokens（25.3%），**证明白名单分账必要**。

### 总量

| 指标 | 数值 |
|---|---:|
| Sessions | 1 |
| User Turns | 4 |
| Steps | 1,181（model 505 / tool 676） |
| Delegations | 18 |
| **总 Token** | **18,993,201** |
| Input | 1,857,066 |
| Output | 414,983 |
| CacheRead | 16,721,152 |
| CacheWrite | 0 |
| **缓存命中率** | **90.0%** |
| 记录耗时 | model 60m28.7s · tool 214m17.1s |

### 按 Agent 角色

| Agent | Runs | Steps (M/T) | 总 Token | 占比 | Input | Output | CacheRead | 命中率 | Model Time | Tool Time |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| coder | 10 | 722 (312/410) | 13,721,711 | 72.2% | 765,844 | 271,323 | 12,684,544 | 94.3% | 22m54.7s | 83m32.4s |
| QA & Eval Engineer | 6 | 264 (114/150) | 3,367,373 | 17.7% | 612,481 | 69,452 | 2,685,440 | 81.4% | 17m58.3s | 1m52.3s |
| Chief of Staff | 4 | 159 (67/92) | 1,680,113 | 8.8% | 394,892 | 63,589 | 1,221,632 | 75.6% | 16m51.2s | 128m51.6s |
| Project Manager | 2 | 36 (12/24) | 224,004 | 1.2% | 83,849 | 10,619 | 129,536 | 60.7% | 2m44.5s | 0.9s |

### 按 Model

| Model | Calls | 总 Token | Input | Output | CacheRead | 命中率 | Model Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| `deepseek-v4-1-flash-261017` | 312 | 13,721,711 | 765,844 | 271,323 | 12,684,544 | 94.3% | 22m54.7s |
| `sensenova-6.9-flash` | 193 | 5,271,490 | 1,091,222 | 143,660 | 4,036,608 | 78.7% | 37m33.9s |

### 慢点诊断与返工根因

1. **Chief of Staff tool time 128m51.6s，占总 tool 耗时 60.0%** —— 该会话为 team 根会话，工具时间主要由**等待 2 次 QA 委派超时** + 多轮环境核验构成，不是模型推理慢（其 model time 仅 16m51.2s）。→ 已改「小步落盘」策略，本轮 2 次 QA 均在 4 分钟内拿到证据。
2. **QA & Eval Engineer 命中率 81.4% / model time 17m58.3s（6 runs ≈ 3m/run）** —— 两次超时的直接成本体现在该角色重复起跑；小步化后单次委派收敛。
3. **PM 命中率 60.7%（最低）** —— 上下文短、每次读取少量片段，缓存复用空间有限；属正常，非异常。
4. **CacheWrite = 0** —— 该模型/通道无缓存写入记账，命中率口径为 `cacheRead / (input + cacheRead)`，90.0% 属健康区间。
5. **总成本结构**：coder 72.2% 为绝对主体（代码 + 验证 + 回归），QA 17.7%，CoS 8.8%，PM 1.2%。

### 提速 / 降本建议

- 委派粒度：单个委派 ≤ 3 条命令 + 每步落盘，避免整段超时重跑（本轮已验证有效）。
- 文档读取用 `offset/limit` 或 grep 定位，避免整篇吞入（`docs/BUSINESS_INSIGHTS.md` 700+ 行、`docs/MCP_CLI.md` 400 行）。
- 长会话的 `cacheRead` 已占 88% token，继续在**同一根会话**内推进比新开会话更省。
- 剩余未验证项（键盘/读屏、大图性能）建议合并为 **1 次** QA 委派，一次性产出 4 条证据，避免第 3 次超时。


---

## FinOps 成本复盘（2026-12-31 顶栏修复轮）

- **状态**：✅ 已补录（Hub 于 2026-12-31T12:31:49Z 调用 `get_project_cost_report(scope="sessions", sessionIds=[44504], persist=false)`）
- **口径**：与上一轮一致，单项目白名单 `sessionIds=[44504]`（不含无关会话 `#36439`）；下表为**会话累计值**（含前几轮），非单轮增量。

| 指标 | 数值 |
|---|---:|
| 总 Token | 21,470,681 |
| Input / Output / CacheRead | 2,230,460 / 466,973 / 18,773,248 |
| 缓存命中率 | 89.4% |
| 步数（模型 / 工具） | 590 / 775（共 1,365） |
| 委派次数 | 21 |
| 模型耗时 / 工具耗时 | 70m39s / 222m35s |

| Agent | 运行 | 总 Token | 缓存命中率 | 模型耗时 |
|---|---:|---:|---:|---:|
| coder | 11 | 15,124,671 | 94.4% | 24m52s |
| QA & Eval Engineer | 7 | 3,536,552 | 80.5% | 19m31s |
| Chief of Staff | 5 | 2,270,704 | 74.3% | 20m21s |
| Project Manager | 3 | 538,754 | 68.7% | 5m55s |

- **慢点诊断**：Chief of Staff 工具耗时 136m31s（占会话工具耗时 61%），主因是委派等待（含 1 次 `unanswered` 超时）；PM 缓存命中率最低（68.7%），因上下文短、复用率低，属结构性特征而非异常。
- **本轮（顶栏修复轮）实际消耗**：2 次委派（coder 1 次未返回但产物已落盘、QA smoke 1 次）+ 1 次 PM 账本更新；未做独立增量分账（报告仅提供会话累计口径），**不推算单轮增量**。

---

## FinOps 成本复盘（2027-01-01 UI 组件风格 v2 轮）

- **状态**：✅ 已补录
- **口径**：`get_project_cost_report(scope="sessions", sessionIds=[44504, 63226], persist=false)`。**白名单本轮扩容**：经 `workspace` 口径核对，v2 轮全部工作发生在新的根会话 `#63226`（`team` / Product Delivery Studio，kind=team），`#44504` 为历史轮次；无关杂项会话 `#36439`（chat）仍剔除。
- **采样时点**：2027-01-01T04:30:09Z（UTC，对应 12:30 CST）。`#63226` 为**仍在运行的会话**（两次调用间 22,623,111 → 22,665,013 tokens），下表为采样时点快照。
- **工作区噪声对比**（同一时点）：workspace 口径 3 sessions / 53,713,467 tokens / 命中率 89.5%；白名单 2 sessions / 47,289,173 tokens / 91.0%；剔除的 `#36439` 占 6,466,196 tokens（12.0%）。

### 累计（#44504 + #63226）

| 指标 | 数值 |
|---|---:|
| Sessions | 2 |
| User Turns | 8 |
| Steps | 2,362（model 1,045 / tool 1,317） |
| Delegations | 33 |
| **总 Token** | **47,289,173** |
| Input | 4,185,691 |
| Output | 850,426 |
| CacheRead | 42,253,056 |
| CacheWrite | 0 |
| **缓存命中率** | **91.0%** |
| 记录耗时 | model 130m47.5s · tool 281m2.3s |

### 按 Agent 角色（累计）

| Agent | Runs | Steps (M/T) | 总 Token | 占比 | Input | Output | CacheRead | 命中率 | Model Time | Tool Time |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| coder | 15 | 1,204 (536/668) | 27,720,043 | 58.6% | 1,185,699 | 432,200 | 26,102,144 | 95.7% | 36m14.6s | 86m52.5s |
| QA & Eval Engineer | 11 | 546 (238/308) | 6,917,234 | 14.6% | 1,394,605 | 133,317 | 5,389,312 | 79.4% | 33m2.9s | 2m41.3s |
| UI/UX Designer | 1 | 104 (46/58) | 5,669,343 | 12.0% | 304,844 | 97,555 | 5,266,944 | 94.5% | 18m45.9s | 4.9s |
| Chief of Staff | 8 | 308 (144/164) | 4,002,699 | 8.5% | 906,188 | 118,719 | 2,977,792 | 76.7% | 31m33.9s | 189m48.1s |
| Researcher | 1 | 93 (41/52) | 2,125,167 | 4.5% | 96,930 | 37,709 | 1,990,528 | 95.4% | 3m38.6s | 1m32.8s |
| Project Manager | 5 | 107 (40/67) | 854,687 | 1.8% | 297,425 | 30,926 | 526,336 | 63.9% | 7m31.6s | 2.7s |

### 本轮单会话（#63226）

| 指标 | 数值 |
|---|---:|
| User Turns | 2 |
| Steps | 799（model 363 / tool 436） |
| Delegations | 9 |
| **总 Token** | **22,665,013** |
| Input / Output / CacheRead / CacheWrite | 1,559,644 / 314,201 / 20,791,168 / 0 |
| **缓存命中率** | **93.0%** |
| 记录耗时 | model 48m40.8s · tool 51m2.8s |

| Agent（本轮） | Runs | Steps (M/T) | 总 Token | 占比 | 命中率 | Model Time | Tool Time |
|---|---:|---|---:|---:|---:|---:|---:|
| coder | 3 | 328 (154/174) | 10,816,462 | 47.7% | 97.5% | 8m37.3s | 2m29.4s |
| UI/UX Designer | 1 | 104 (46/58) | 5,669,343 | 25.0% | 94.5% | 18m45.9s | 4.9s |
| QA & Eval Engineer | 3 | 193 (87/106) | 2,973,006 | 13.1% | 79.1% | 10m41.4s | 35.9s |
| Researcher | 1 | 93 (41/52) | 2,125,167 | 9.4% | 95.4% | 3m38.6s | 1m32.8s |
| Chief of Staff | 2 | 55 (28/27) | 879,782 | 3.9% | 78.9% | 6m15.0s | 46m19.1s |
| Project Manager | 1 | 26 (7/19) | 201,253 | 0.9% | 52.0% | 42.5s | 723ms |

### 按 Model（累计 / 本轮）

| Model | Calls（累计） | 总 Token（累计） | 命中率 | Model Time | 本轮 Token | 本轮命中率 | 本轮 Model Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| `deepseek-v4-1-flash-261017` | 577 | 29,845,210 | 95.6% | 39m53.2s | 12,941,629 | 97.1% | 12m15.9s |
| `sensenova-6.9-flash` | 468 | 17,443,963 | 83.0% | 90m54.3s | 9,723,384 | 87.5% | 36m24.9s |

### 慢点诊断与返工根因

1. **Chief of Staff 工具耗时 189m48.1s（累计）/ 46m19.1s（本轮），占本轮 tool 耗时 91%** —— team 根会话等待 9 次委派（Researcher 1 / UI/UX 1 / coder 3 / QA 3 / PM 1）的累计等待，非模型推理慢（本轮 CoS model time 仅 6m15.0s）。
2. **UI/UX Designer 单次 5,669,343 tokens（本轮 25.0%，1 run）** —— 设计规范 `docs/DESIGN.md` 1,000+ 行 + 提案页 + 设计系统推演属高上下文一次性产出；命中率 94.5%，单次成本高但无返工（1 run）。
3. **QA 命中率 79.1%（本轮 3 runs）** —— 三轮均为独立只读复核（隔离镜像 + 负向注入），上下文复用低；三轮合计 2,973,006 tokens。其中第 2 轮 Minor 全部落在**门禁脚本层**（N1 可绕过 / `color-mix` Traceback / 注释），属第 1 轮即可自检的项。
4. **PM 命中率 52.0%（本轮 1 run，26 steps）** —— 上下文短、单次读取为主，属结构性特征。
5. **CacheWrite = 0**，命中率口径 `cacheRead / (input + cacheRead)`；累计 91.0% / 本轮 93.0%，较上一快照（89.4%）上升，属健康区间。
6. **成本结构**：coder 58.6% 为最大项；UI/UX Designer 12.0% 首次进入前三；QA 14.6%。

### 结论与下一轮可省项

- **一句结论**：缓存命中率健康（累计 91.0% / 本轮 93.0%）；最贵角色是 **coder**（累计 27.7M / 58.6%；本轮 10.8M / 47.7%），本轮第二贵为 **UI/UX Designer**（5.7M / 25.0%）；下一轮可省：① 设计/研究长文档按章节 `offset/limit` 读取，避免 coder 与 QA 重复吞入全文；② 把「门禁可失败性（负向注入）」纳入第 1 轮 QA 的必查项，可把三轮 smoke 压到两轮；③ 继续在**同一根会话**内续作（本轮 93.0% 命中率即收益），新开根会话会切断缓存复用。

---

## 本轮变更日志（UI 组件风格 v2，2026-12-31 → 2027-01-01）

1. **研究**：`docs/research/2026-ui-component-philosophy.md` —— 2025–2026 主流是「边框降级为发丝线 + 色调色块 + 状态层」；W3C 1.4.11 不要求控件有视觉边界，v1「控件必须 3:1 边框」红线为过度合规（噪声制度来源）；顺带发现 light `--surface-3` 比 `--bg` 更暗的 bug。
2. **设计规范**：`docs/DESIGN.md`（v2「色块优先 / Tonal Surfaces」，取代 `docs/DESIGN_SYSTEM.md` v1）。
3. **实现**：`web/tokens.css`、`web/ui.css`、`web/style.css`、`web/index.html`、`web/app.js`、`tests/contrast_audit.py`；落地记录 `docs/IMPLEMENTATION_NOTES_v2.md`。
4. **提案页与截图**：`docs/audit/style-tile-v2.html`；`docs/audit/uiux7/shot-{light,dark,narrow-390}.png`；QA 重拍 `docs/audit/uiux8/shot-{light,dark,narrow-390}.png`（逐像素一致）。
5. **QA 第 1 轮**（`docs/qa/QA_REPORT_v2.md`）：**PASS-with-Minor** —— 0 Blocker / 0 Major / 3 Minor（Minor-1 N1 不可失败且白名单按值匹配；Minor-2 `color-mix()` 抛 Traceback；Minor-3 `web/index.html:11` 注释仍指 v1）。实测：A 94/0、B 26/0、C 20/0、D 14/0、E/F/G PASS；最紧余量 C 1.44（余 0.06）、A 4.70、B 3.28、D ΔL\* 3.2；`Ran 62 tests OK`；运行时 `ok:true`；字面色值 0、旧令牌/旧类名残留 0。
6. **收口修复 1**（`logs/qa/qa-v2-fix/`）：3 Minor 全部修复 —— N1 升格硬门禁 + 选择器级白名单；`color-mix()` 令牌改结构化 `FAIL kind="format"`（无 Traceback）；`web/index.html:11` 注释改指 `docs/DESIGN.md`。
7. **QA 第 2 轮**（`docs/qa/QA_REPORT_v2_round2.md`）：**PASS** —— 3 Minor 全部 **CLOSED**（独立复现，未采信 coder 日志）；新观察 O1/O2/O3 非阻塞；`web/`+`tests/` 零脏改动。
8. **收口修复 2**（`logs/qa/qa-v2-fix2/`）：修 **O1**（N1 白名单按逗号拆分逐片段判定，任一片段越界即整条计入 `n1_violations` → `hard_fail` → exit 1）+ **O3**（笔记改述）；**O2 记注不改**（与 `DESIGN.md §5.3` 口径一致，且 `style.css:198` 滚动条 `border: 2px solid transparent` 会被误判）。
9. **QA 第 3 轮**（`docs/qa/QA_REPORT_v2_round2.md §9`，O1 回归 smoke）：**PASS**，**O1 CLOSED** —— 逗号选择器单行 / 多行 / 三片段变体均 exit 1 + `FAIL kind="N1"`；`.ui-section` 顶线豁免仍 exit 0；`border-right` 与 `letter-spacing:.1em` 仍 exit 1；干净代码 A–G 全 PASS、`Ran 62 tests OK`、工作区零残留。
10. **文档卫生**：`docs/DESIGN_SYSTEM.md`（v1）顶部废弃横幅 —— **本轮开工前已存在**（QA 第 1 轮 §5 核验，第 2 轮 §4 复核「`docs/` 无指向 v1 的活引用」），本次记账未重复改动、正文未改。
11. **记账（本文件）**：§1 新增 v2 六行 + v1 行标注取代；§2 出队 3 项 + 新增 O2 已知边界（第 12 条）+ 第 11 条补 `tests/` 未跟踪；§4 关闭 R-6、新增 R-10（C 类余量 0.06）/ R-11（N1 覆盖盲区）；§5 新增 §5.1 v2 未验证清单；§6 追加变更记录；FinOps 白名单扩为 `[44504, 63226]` 并补 2027-01-01 成本复盘。
12. **未验证 / 风险**：见 §5.1、§4 R-10 / R-11、§2 第 12 条；`tests/` 目录与 `web/tokens.css`、`web/ui.css` 仍为 git 未跟踪（§2 第 11 条）。
