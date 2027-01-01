# QA_REPORT — UI 打磨轮（hint 避让 / 边标签默认隐藏 / 窄屏抽屉 / light `--bg` 加深）

> 状态：**已完成（smoke）** — Verdict: **PASS**
> 模式：smoke（3 条指定命令，未做 full 回归）
> 核验对象：`web/style.css`、`web/index.html`、`web/app.js`（coder 改动，未自验）
> 基线：`.qa-tmp/uiux2/runtime_check.json` + `docs/UIUX_AUDIT.md`
> 服务：共享 8765 实例（未 stop），`/api/health` → `{"ok":true,"dataset":"compulsory",...}`
> 证据日期：2026-12-31

## 0. Verdict

| # | 命令 | 结论 |
|---|---|---|
| 1 | `.venv/bin/python tests/contrast_audit.py --json` | **PASS**（exit 0，文本 66/66、非文本 16/16） |
| 2 | `CHROME=… node tests/uiux_runtime_check.mjs --out .qa-tmp/uiux3 --url http://127.0.0.1:8765/` | **PASS**（exit 0，`"ok": true`，10 步全执行） |
| 3 | `.venv/bin/python -m unittest discover -s tests -v` | **PASS**（exit 0，Ran 62 tests，OK） |

三条全 PASS → 本轮改动可验收。遗留 2 条 Minor 观察 + 3 项 UNVERIFIED（见 §4/§5），不阻断。

## 1. 对比度审计（`tests/contrast_audit.py --json`）

- exit code：**0**（输出落盘 `.qa-tmp/contrast3.json`，含 markdown + ```json 块）
- 文本项（阈值 4.5:1）：**66 / 66 PASS**，0 FAIL（light 33/33、dark 33/33）
- 非文本项（阈值 3.0:1）：**16 / 16 PASS**，0 FAIL（light 8/8、dark 8/8）
- 装饰/信息项（不计门禁）：8 FAIL（light 4 / dark 4，1.05–1.46:1，与基线同口径，属背景层次分离）

### 1.1 最小余量项（实测）

| 类别 | 场景 | 实测 | 阈值 | 基线 | 判定 |
|---|---|---:|---:|---:|---|
| 文本（最紧） | light `--text-subtle` / `--bg`（`#57687f` / `#e6ecf5`） | **4.79:1** | 4.5 | 4.62:1 | PASS（余量 **+0.17**，`--bg` 加深后仍 ≥4.5 ✅） |
| 文本 | light `--text-inverse` / `--node-organization` | 4.80:1 | 4.5 | 4.80 | PASS |
| 文本 | light `--text-muted` / `--bg` | 4.99:1 | 4.5 | — | PASS |
| 文本 | light `--warn` / `--surface` | 5.02:1 | 4.5 | 5.02 | PASS |
| 非文本（最紧） | light `--border-strong` / `--bg` | **3.09:1** | 3.0 | 3.27:1 | PASS（余量 -0.18，`--bg` 加深所致，仍 ≥3.0） |
| 非文本 | light `--node-border` / `--canvas` | 3.28:1 | 3.0 | 3.28 | PASS |

结论：light `--bg: #e6ecf5` 加深未击穿任何门禁；`--text-subtle` 余量反而从 4.62 升到 4.79，但 `--border-strong`/`--bg` 余量降到 3.09（离 3.0 仅 0.09，**后续再调浅色底前需先跑本脚本**）。

## 2. 运行时核验（`tests/uiux_runtime_check.mjs --out .qa-tmp/uiux3`）

- `/api/health`：`{"ok":true,"dataset":"compulsory",...}`
- Chrome：`/Users/scott/Library/Caches/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-mac-arm64/chrome-headless-shell`
- 结果：exit **0**，`runtime_check.json` → `"ok": true`；日志 `.qa-tmp/uiux3.log`

| 字段 | 基线（uiux2） | 本轮（uiux3） | 判定 |
|---|---:|---:|---|
| `hintDockOverlap` | `true` | **`false`** | ✅ 修复（hint y 749–816 / dock y 840–884，净间距 24px；`--dock-clearance: 68px` 生效） |
| 390px 画布宽度 | 144px | **390px** | ✅ 修复（左栏 x=-291 折叠、右栏 x=393 抽屉化，`horizontalOverflow:false`） |
| 拖拽跟随 5 组误差 | 全 0 | **全 0** | ✅ 无回归（详见下表） |
| 边标签字号 `cyEdgeFontSize` | 8px | **12px** | ✅ 达到 ≥12px 下限（`--edge-label-fs: 12px`） |
| 边标签默认隐藏 | 131/131 全标 | `text-opacity: 0`（`app.js:280`）+ `edge.labeled.lit` 点亮（`app.js:283`） | ✅ 源码 + 截图确认（首屏无可见边标签） |
| light body 背景 | `rgb(238,242,248)` | `rgb(230,236,245)` | ✅ `--bg: #e6ecf5` 生效 |
| 首屏节点/边 | 111 / 131 | 111 / 131 | 一致 |
| 截图 | 3 张 | **3 张生成**（light / dark / narrow-390） | ✅ |

拖拽 5 组（被拖节点位移恒 `[179.76, 89.88]`）：

| 场景 | follower 位移 | 误差 | `draggingClassLeft` | 判定 |
|---|---|---:|---:|---|
| 一阶邻居（无选中） | `[179.76, 89.88]` | 0 | 0 | PASS |
| 关闭 | `[0, 0]` | — | 0 | PASS |
| 全部可见 | `[179.76, 89.88]` | 0 | 0 | PASS |
| 一阶邻居（邻居 `ics:43` 已选中） | `[0, 0]` | — | 0 | PASS |
| 一阶邻居（被拖 + 邻居均选中） | `[179.76, 89.88]` | 0 | 0 | PASS |

390×844 窄屏字段：`canvas {w:390, h:778, x:0}`、`left {w:288, x:-291}`、`right {w:288, x:393}`、`topbarOverflow:false`、`horizontalOverflow:false`；`#toggleLeft`/`#toggleRight` 在顶栏可见（`aria-expanded="false"`，`aria-controls` 指向左右侧栏），`#drawerScrim` 存在。

截图（已复制到 `docs/audit/`）：
- `docs/audit/uiux3-light.png`、`docs/audit/uiux3-dark.png`、`docs/audit/uiux3-narrow-390.png`
- 原始 JSON：`docs/audit/uiux3-runtime_check.json`

## 3. 单元测试（`unittest discover -s tests -v`）

- exit code：**0**
- `Ran 62 tests in 1.248s` → **OK**，62 条全绿（日志 `.qa-tmp/unittest3.log`）
- 含 `test_mcp_server` 全套（`test_readonly_db_not_mutated` 等）均 ok

## 4. Findings（仅记录，未改代码）

| 严重度 | 发现 | 证据 |
|---|---|---|
| Minor | 画布**节点**标签字号仍为 `9px`（`cyNodeFontSize: "9px"`），本轮只把**边**标签抬到 12px；`docs/UIUX_AUDIT.md` §4 评分卡与 Top3 建议同时要求节点 ≥12px，未落地 | `runtime_check.json` step「1440×900 布局与画布排版」`cyNodeFontSize:"9px"` |
| Minor | 390px 顶栏：数据集切换胶囊与右侧统计数字在窄屏发生视觉重叠/截断（截图中可见「…,971」「49」残字），脚本 `topbarOverflow:false` 未覆盖此项 | `docs/audit/uiux3-narrow-390.png` |
| Info | light `--border-strong`/`--bg` 余量降至 3.09:1（离 3.0 仅 0.09）；后续再调浅色底前须复跑对比度脚本 | `.qa-tmp/contrast3.json` |

`Blocker` / `Major`：**0**（无实证缺陷）。

## 5. UNVERIFIED

1. **抽屉交互行为**：`#toggleLeft`/`#toggleRight` 点击展开/收起、`#drawerScrim` 遮罩点击关闭、焦点转移与 `aria-expanded` 翻转均**未实跑**（运行时脚本只测窄屏布局快照，未点击抽屉按钮）。
2. **边标签点亮时机**：`.lit` 类在 hover 节点 / 选中节点时点亮（`app.js:791/796/1341/1347`）仅源码确认，**未做运行时断言**（脚本未采样 `text-opacity`）。
3. 未做：真实键盘遍历 Tab 顺序、读屏器、`prefers-reduced-motion` 运行时、>8000 可见节点的 `FOLLOW_MAX_FOLLOWERS` 上限分支、并发/长时拖拽性能。
4. 服务为共享 8765 实例（compulsory 数据集），未另起端口。

---

# § 追补核验（节点标签字号）

- mode: smoke（增量复核，仅针对 `--node-label-fs` 改动）
- 时间：2026-12-31 18:02–18:04
- 改动范围（Hub 直改，本轮只复核未修改源码）：`web/style.css:95` 新增 `--node-label-fs: 12px`；`web/app.js:167/182` 节点 `font-size` 读令牌（回退 12）、`web/app.js:191` `min-zoomed-font-size: 7 → 9`。

## 1. 对比度审计（`tests/contrast_audit.py --json`）

- exit code：**0**
- 文本项：**66/66 PASS**（FAIL 0）；非文本项：**16/16 PASS**（FAIL 0）
- 最小文本余量：**4.79:1**（light，占位符 `--text-subtle` / `--bg`），阈值 4.5:1
- 最小非文本余量：3.09:1（light，`--border-strong` / `--bg`），与上轮一致
- 另有 8 条 `装饰/信息` 类 FAIL（面板/画布/页面底互相比值 1.05–1.46:1），属脚本信息项、不计入文本/非文本门禁，上轮同口径亦存在
- 日志：`.qa-tmp/logs/contrast.json`（脚本 `--json` 为「Markdown 尾部附 JSON 块」格式，非纯 JSON）

## 2. 运行时 UI 检查（`tests/uiux_runtime_check.mjs`，`docs/audit/uiux4-runtime_check.json`）

- 服务健康：`GET /api/health` → `{"ok":true,"dataset":"compulsory",...}`（共享 8765 实例，未停止）
- `ok`: **true**；`hintDockOverlap`: **false**；`hintToolbarOverlap`: false
- **节点字号实测 `cyNodeFontSize`: `"12px"`**（上轮 Minor「节点 9px」已关闭）；`cyEdgeFontSize: "12px"`；源码 `min-zoomed-font-size: 9` 已生效于 `app.js:191`
- 1440×900 画布：`{w:772, h:834}`；390×844 画布：`{w:390, h:778, x:0}`，`topbarOverflow:false`、`horizontalOverflow:false`
- 拖拽跟随 5 组误差（`nodeDelta` vs `followerDelta`）：

| 场景 | nodeDelta | followerDelta | 误差 |
|---|---|---|---|
| 一阶邻居（无选中） | `[179.76, 89.88]` | `[179.76, 89.88]` | 0 |
| 关闭 | `[179.76, 89.88]` | `[0, 0]` | 0（按预期不跟随） |
| 全部可见 | `[179.76, 89.88]` | `[179.76, 89.88]` | 0 |
| 一阶邻居（邻居已选中） | `[179.76, 89.88]` | `[0, 0]` | 0 |
| 一阶邻居（被拖 + 邻居均选中） | `[181.72, 90.86]` | `[181.72, 90.86]` | 0 |

- 截图：`docs/audit/uiux4-light.png`、`docs/audit/uiux4-dark.png`、`docs/audit/uiux4-narrow-390.png`；原始 JSON：`docs/audit/uiux4-runtime_check.json`

## 3. 单元测试（`unittest discover -s tests -v`）

- exit code：**0**；`Ran 62 tests in 1.195s` → **OK**，**62/62** 全绿（日志 `.qa-tmp/logs/unittest.log`）

## 4. 结论

| 项 | 结论 |
|---|---|
| 对比度审计 | **PASS**（66/66 + 16/16，最小文本余量 4.79:1） |
| 运行时 UI 检查 | **PASS**（ok=true，节点字号 12px，无重叠，拖拽误差 0） |
| 单元测试 | **PASS**（62/62） |

`Blocker` / `Major`：**0**（No verified findings）。
未验证项沿用上一节 §5（抽屉交互、边标签点亮、读屏/键盘遍历等本轮未复跑）；本轮未新增 UNVERIFIED。

## 顶栏修复轮 smoke 核验（2026-12-31）

`mode: smoke`｜范围：仅核对本轮顶栏 light/dark 切换图标换行修复（web/index.html、web/style.css、tests/uiux_runtime_check.mjs）；按指示**未重跑** `tests/uiux_runtime_check.mjs` 拖拽/CDP 全流程，直接核对已落盘 JSON + 截图。日志落盘于 `.qa-tmp/logs/`（沙箱禁止写 `/tmp`）。

### 1. 对比度审计（门禁）

命令：`.venv/bin/python tests/contrast_audit.py --json > .qa-tmp/logs/contrast-smoke.json`
exit code：**0**

- 文本项：**66/66 PASS**（FAIL 0），最小余量 **4.79:1**（light，占位符 `--text-subtle` / `--bg`，阈值 4.5:1）
- 非文本项：**16/16 PASS**（FAIL 0），最小余量 **3.09:1**（light，`--border-strong` / `--bg`，阈值 3.0:1）——**与上轮一致，未变差**
- 信息类（不计入门禁）：8 条装饰/画布比值 FAIL（1.05–1.46:1），与上轮同口径，无新增
- 结论：**PASS**

### 2. 单元测试

命令：`.venv/bin/python -m unittest discover -s tests -q`
输出：`Ran 62 tests in 1.180s` → **OK**（exit code 0），62/62 全绿。

### 3. 运行时检查 JSON 字段核对

读取 `.qa-tmp/uiux5/runtime_check.json` 与 `docs/audit/uiux5-runtime_check.json`（两份内容一致）：

| 字段 | 实测 | 期望 | 结论 |
|---|---|---|---|
| `ok` | `true` | true | PASS |
| `checks.topbarToggleWrapped` | `false` | false | PASS |
| `checks.topbarOverlaps` | `[]` | 空 | PASS |
| `checks.narrowHorizontalOverflow` | `false` | false | PASS |
| `checks.narrowDrawerBtnWrapped` | `false` | false | PASS |
| `detail.wideToggleStatsTopDelta` | `0`（1440：`toggleTop=14.5`、`statsTop=14.5`） | 0 | PASS |
| `detail.wideOverlaps` / `narrowOverlaps` | `[]` / `[]` | 空 | PASS |
| `detail.wideTopbarHeight` / `narrowTopbarHeight` | `66` / `106` | 单行/两行 | PASS |
| `detail.narrowDocScrollWidth` / `narrowDocClientWidth` | `390` / `390` | 390 | PASS |
| `detail.narrowDrawerBtnClientHeights` | `[34, 34]`（box 36） | 等高 | PASS |

时间序核对：`web/style.css` 20:27:24 → `runtime_check.json` 20:27:33 → 三张截图 20:27:35，截图晚于 CSS 落盘，无陈旧截图风险。源码核对：`web/style.css:334` 存在 `.topbar-right { display:flex; ... }` 规则、`web/index.html:8` 含内联 SVG favicon、`:31` 品牌标记为内联六边形节点 SVG（`⚛` 已无残留）。

### 4. 截图目视（`docs/audit/uiux5-light.png`、`uiux5-dark.png`、`uiux5-narrow-390.png`）

- **1440 light**：顶栏单行，品牌（六边形节点标记）+ 数据集胶囊 + 5 个统计数字 + 主题按钮（月亮图标）**同一行**；主题按钮为 36×36 方块、图标未换行、未挤压统计数字。
- **1440 dark**：同上，主题按钮为太阳图标，与统计数字同排对齐；对比度与亮色观感一致，无换行/错位。
- **390 窄屏**：顶栏为两行——第一行「品牌 + 探索 + 详情 + 主题按钮」，第二行「数据集胶囊（强制性/推荐性/指导性技术文件）整行」；标题与副标题为单行（副标题截断为省略号，非竖排换行）；按钮等高、无相互压盖；页面无横向溢出。

### 5. Verdict

| 项 | 结论 |
|---|---|
| 对比度门禁 | **PASS**（66/66 + 16/16，最小值未变差） |
| 单元测试 | **PASS**（62/62，OK） |
| 运行时 JSON 字段 | **PASS**（ok=true，全部 checks 达标） |
| 截图目视 | **PASS**（1440 单行、390 两行、无压盖/竖排） |

**总 Verdict：PASS**。`Blocker` / `Major`：**0**（No verified findings）。

### 遗留 Minor / 未验证项

- **Minor（观察，不阻塞）**：本轮宣称改动含 `web/app.js`，但该文件 mtime 为 18:02:16（早于本轮 20:26 的 index.html / style.css），即本轮未实际改动 `app.js`；不影响顶栏修复结论。
- **Minor（沿用）**：8 条装饰类对比度信息项 FAIL 为脚本信息口径，不计入门禁。
- **未验证（沿用）**：按指示未重跑拖拽跟随、抽屉交互、键盘/读屏遍历与暗色 390 截图；运行时检查以已落盘 JSON 为准，未做独立复跑。

---

# 设计系统重构核验（uiux6）

> 状态：**已完成（smoke）** — Verdict: **PASS**
> 模式：smoke（仅执行指定 6 项，未跑全量回归 / 未跑交互与 a11y 遍历）
> 核验对象：`web/tokens.css`（新）、`web/ui.css`（新）、`web/style.css`、`web/index.html`、`web/app.js`、`tests/contrast_audit.py`
> 基线：改造前 文本 66/66、非文本 16/16、最小文本 4.79:1、最小非文本 3.09:1、unittest 62 OK、runtime `ok:true`
> 服务：8765 共享实例（`bin/ops.sh status` 运行中，`/api/health` → `{"ok":true,...}`，静态文件均 200 且字节数与磁盘一致）
> 证据日期：2026-12-31 22:30–22:33；日志 `logs/qa/*`（`/tmp` 在本沙箱不可写，改用 `logs/qa/`）

## 0. Verdict

| # | 检查项 | 真实输出摘要 | 结论 |
|---|---|---|---|
| 1 | `python3 tests/contrast_audit.py --json` | exit **0**；文本 **66/66 PASS**、非文本 **16/16 PASS**；装饰/信息项 8 FAIL（不计门禁，与基线同口径） | **PASS** |
| 2 | `python3 -m unittest discover -s tests -q` | exit **0**；`Ran 62 tests in 1.608s` / `OK` | **PASS** |
| 3 | `node tests/uiux_runtime_check.mjs --out docs/audit/uiux6` | exit **0**；`ok: true`；四项门禁全 false/空；拖拽坐标 5 组断言全对齐 | **PASS** |
| 4 | 硬编码色值 `grep -nE "#[0-9a-fA-F]{3,6}\|rgba?\(" web/ui.css web/style.css` | exit **1（无命中）** | **PASS** |
| 5 | `curl -sI` `/tokens.css` `/ui.css` `/style.css` | 200 / 200 / 200 | **PASS** |
| 6 | 截图目视（light / dark / 390） | 无容器描边、圆角明显放大、亮色不刺眼/深色不脏、1440 单行 / 390 两行无压盖 | **PASS** |

**总 Verdict：PASS**，`Blocker` / `Major`：**0**（No verified findings）。

## 1. 对比度审计（`logs/qa/contrast.json`，exit 0）

- 令牌来源：`<!-- 令牌来源：web/tokens.css -->`（已切到 tokens.css 优先）
- 令牌对称性：light 71 / dark 48；`only_dark: []`；`only_light` 23 个均为非颜色令牌（`--fs-*`/`--sp-*`/`--r-*`/`--dur`/`--ease`/`--drawer-w`/`--dock-clearance`/`--node-label-fs`/`--edge-label-fs`），无颜色令牌漏定义
- 文本项：**66 条，FAIL 0 条**（light 33 / dark 33）
- 非文本项：**16 条，FAIL 0 条**（light 8 / dark 8）
- 装饰/信息项：**8 条 FAIL**（不计门禁；light 4 / dark 4，1.05–1.41:1），均为 `--border/--canvas/--bg/--surface` 之间的背景层次分离，与基线同口径：

| 主题 | 场景 | 实测 | 阈值 |
|---|---|---:|---:|
| light | 装饰分隔线 `--border` vs `--surface` | 1.27:1 | 3.0:1 |
| light | 画布 `--canvas` vs 面板 `--surface` | 1.05:1 | 3.0:1 |
| light | 页面底 `--bg` vs 面板 `--surface` | 1.17:1 | 3.0:1 |
| light | 画布 `--canvas` vs 页面底 `--bg` | 1.12:1 | 3.0:1 |
| dark | 装饰分隔线 `--border` vs `--surface` | 1.41:1 | 3.0:1 |
| dark | 画布 `--canvas` vs 面板 `--surface` | 1.08:1 | 3.0:1 |
| dark | 页面底 `--bg` vs 面板 `--surface` | 1.08:1 | 3.0:1 |
| dark | 画布 `--canvas` vs 页面底 `--bg` | 1.16:1 | 3.0:1 |

### 1.1 最小余量项（实测 vs 基线）

| 类别 | 场景 | 实测 | 阈值 | 余量 | 基线 | 判定 |
|---|---|---:|---:|---:|---:|---|
| 文本 | light 类型徽标文字 vs 机构色 `--text-inverse` / `--node-organization` | **4.80:1** | 4.5:1 | +0.30 | 4.79:1 | PASS（未变差） |
| 非文本 | light 节点描边 vs 画布 `--node-border` / `--canvas` | **3.28:1** | 3.0:1 | +0.28 | 3.09:1 | PASS（优于基线） |

本轮微调令牌的实测值（均 PASS）：`--accent #1c4fd6` vs `--surface` 6.69:1、vs `--bg` 5.69:1、主按钮文字 6.39:1；`--bg #e9edf3` 下 `--text-muted` 5.04:1、`--text-subtle` 4.84:1；`--border-strong #71829a` vs `--bg` 3.33:1、vs `--surface` 3.92:1、vs `--surface-2` 3.61:1。

## 2. 单元测试（`logs/qa/unittest.log`，exit 0）

```
Ran 62 tests in 1.608s
OK
```

## 3. 运行时核验（`docs/audit/uiux6/runtime_check.json`，exit 0）

| 字段 | 实测 | 期望 | 结论 |
|---|---|---|---|
| `ok` | `true` | true | PASS |
| `checks.topbarToggleWrapped` | `false` | false | PASS |
| `checks.topbarOverlaps` | `[]` | 空 | PASS |
| `checks.narrowHorizontalOverflow` | `false` | false | PASS |
| `checks.narrowDrawerBtnWrapped` | `false` | false | PASS |
| `detail.wideTopbarHeight` / `narrowTopbarHeight` | `66` / `100` | 单行 / 两行 | PASS |
| `detail.wideTopbarOverflowX` / `narrowTopbarOverflowX` | `false` / `false` | false | PASS |
| `detail.wideToggleStatsTopDelta` | `0`（toggleTop 15 / statsTop 15） | 0 | PASS |
| `detail.narrowDocScrollWidth` / `ClientWidth` | `390` / `390` | 390 | PASS |
| `detail.narrowDrawerBtnClientHeights` | `[34, 34]`（box 36） | 等高 | PASS |

拖拽坐标断言（nodeDelta = followerDelta 即真实跟随，被拖节点位移 179.76/89.88 px）：

| 场景 | nodeDelta | followerDelta | 判定 |
|---|---|---|---|
| 一阶邻居（无选中） | [179.76, 89.88] | [179.76, 89.88] | 跟随 PASS |
| 关闭 | [179.76, 89.88] | [0, 0] | 不跟随 PASS |
| 全部可见 | [179.76, 89.88] | [179.76, 89.88] | 跟随 PASS |
| 一阶邻居（邻居已选中 `ics:43`） | [179.76, 89.88] | [0, 0] | 排除选中 PASS |
| 一阶邻居（双方均选中） | [181.72, 90.86] | [181.72, 90.86] | 跟随 PASS |

首屏与主题：light `bodyBg rgb(233,237,243)` / dark `rgb(11,18,32)`，`accent` light `#1c4fd6` → dark `#6aa9ff`，`storedTheme:"dark"` 持久化正常；图数据 `nodeCount:111 / edgeCount:131`，`labeledEdges 131/131`。

## 4. 硬编码色值检查（`logs/qa/hex.log`）

```
grep -nE "#[0-9a-fA-F]{3,6}|rgba?\(" web/ui.css web/style.css   →  exit 1，0 行命中
```

即 `ui.css` / `style.css` 中 **无任何字面色值**（连注释里也没有），全部走 `var(--*)` 令牌；`ui-` 组件库零字面色值约束成立。

## 5. 静态服务可用性（`curl -sI` + 字节数比对）

| 路径 | 状态 | 响应字节 | 磁盘字节 | 结论 |
|---|---|---:|---:|---|
| `/tokens.css` | 200 | 6002 | 6002 | PASS |
| `/ui.css` | 200 | 19234 | 19234 | PASS |
| `/style.css` | 200 | 9538 | 9538 | PASS |
| `/index.html`（引用顺序 `/tokens.css` → `/ui.css` → `/style.css`） | 200 | 10928 | 10928 | PASS |
| `/app.js` | 200 | 47987 | 47987 | PASS |

类名迁移静态核对：`app.js` + `index.html` 中 35 个 `ui-*` 及状态类（`hidden`/`active`/`error`/`is-active`）在 CSS 中均有定义，缺失 **0**；`ui-relations__head` 为 BEM 元素类（父块无需样式），非遗漏。

## 6. 截图目视（`docs/audit/uiux6-light.png`、`uiux6-dark.png`、`uiux6-narrow-390.png`）

- **(a) 容器无 1px 边框、靠表面分层**：确认。`style.css` 中无容器级 `border`（仅 `legend-swatch` 的 `inset 0 0 0 1px var(--border-soft)` 与滑块用 `--border-strong` 填充）；截图中左侧面板/右侧详情卡/顶栏与画布之间靠 `--bg` / `--surface` / `--surface-2` 的亮度差 + 圆角分离，无描边。仅交互控件（按钮、输入框、分段控件）保留 `1px --border-strong`，属 WCAG 非文本边界要求。
- **(b) 圆角明显变大**：确认。卡片用 `--r-lg: 16px`、控件 `--r-md: 12px`、小元素 `--r-sm: 8px`（基线为 8/10/11/12px 混用）；截图中面板、输入框、按钮、胶囊均为大圆角。
- **(c) 亮色不刺眼、深色不脏**：确认。light `--bg #e9edf3` 为冷灰蓝而非纯白，面板 `#ffffff` 与页面底有可辨层次；dark `--bg #0b1220` / `--surface #111a2b` / `--canvas #14203a` 为同色系深蓝，节点橙/青描边清晰，无发灰发脏。
- **(d) 1440 顶栏单行、390 两行无压盖**：确认。1440 截图中品牌 + 数据集胶囊 + 5 个统计 + 主题按钮同一行；390 截图中第一行「品牌 + 探索 + 详情 + 主题按钮」、第二行数据集胶囊整行，按钮等高无压盖，页面无横向滚动条。

## 7. 遗留观察 / 未验证项

- **Minor（观察，不阻塞）**：`ui.css:536-537` 与 `style.css:290` 仍存在字面圆角 `6px` / `4px` / `2px`（非颜色，不违反「零字面色值」）；`ui.css:461` 胶囊使用 `1px solid var(--border)`（1.27:1），即 8 条装饰类 FAIL 的来源之一。
- **Minor（观察）**：`web/tokens.css`、`web/ui.css` 目前为 git 未跟踪（`??`），提交时需 `git add`。
- **未验证（smoke 边界）**：未做键盘/读屏 a11y 遍历、未测 390 深色、未重跑全量回归、未做抽屉/搜索等交互 E2E；以上不在本轮 smoke 范围。
