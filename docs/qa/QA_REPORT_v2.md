# QA_REPORT_v2 — 组件风格 v2「色块优先 / Tonal Surfaces」独立复核

- **mode**: smoke（覆盖 v2 新增门禁 C/D/E/F/G + 运行时 computed-style）
- **Verdict**: **PASS-with-Minor**
- **计数**: Blocker 0 / Major 0 / Minor 3
- **范围**: 只读验收。未改 `web/`（`git status` 中 `web/*` 变更均为 coder 本轮改动）。证据落盘 `logs/qa/qa-v2/`、`docs/audit/uiux8/`、`.qa-tmp/qa-v2/`。
- **时间**: 2027-01-01（服务 8765 运行中，PID 12094，`/api/health` → `{"ok":true,"dataset":"compulsory",...}`）

---

## 1. 实跑结果（全部由 QA 自行复跑，未采信 coder 自验数字）

| 门禁 / 探针 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 服务可用性 | `bin/ops.sh status` + `/api/health` | 运行中，health OK | — |
| 对比度审计 A–G | `.venv/bin/python tests/contrast_audit.py --json` | **exit 0**；A 文本 94/FAIL 0；B 非文本下界 26/0；C 上限 20/0；D ΔL* 14/0；F-1 令牌格式 PASS；F-2 字面色值 0 命中；E forced-colors 块 PASS（16 行）；G(N1) 越界 0、G(N8) PASS | `logs/qa/qa-v2/contrast-v2.json`、`contrast-v2.parsed.json` |
| 单元测试 | `.venv/bin/python -m unittest discover -s tests` | **Ran 62 tests, OK**（0.86s） | `logs/qa/qa-v2/unittest-v2.log` |
| 运行时门禁 | `node tests/uiux_runtime_check.mjs --out .qa-tmp/qa-v2` | **exit 0**，`checks.ok=true`（顶栏不换行/无重叠、390 无横向溢出、拖拽 5 场景坐标一致、主题切换 cy 节点色变化） | `logs/qa/qa-v2/runtime-v2.log`、`.qa-tmp/qa-v2/runtime_check.json`、`docs/audit/uiux8/runtime_check.json` |
| 独立 computed-style 探针（QA 从零编写，未复用 coder 探针） | `node .qa-tmp/qa-v2/probe_independent.mjs` | **42/42 PASS**（light+dark 各 21 项） | `logs/qa/qa-v2/probe-independent.log`、`logs/qa/qa-v2/components-v2.json` |
| grep 取证 | 见 §3 | 全部 0 命中 | 本文 §3 |

### 1.1 独立探针断言明细（两主题逐项 PASS）
卡片 6 个 `box-shadow:none` + 四边 `border-width:0px` 且填充=`--surface`；顶栏同；`#searchInput`/`#typeFilter`/`#datasetTabs`(轨道)/次级 `.ui-btn`/`#themeToggle`/`.ui-chip` 填充=`--ctl-bg` 且无边框无阴影；下拉 `:hover`（CDP `CSS.forcePseudoState`）→ `--ctl-bg-hover`；分段激活片 3 处 = `--ctl-active-bg` + `inset 0 0 0 1px` 内描边 + `--shadow-1`（light `rgba(16,24,40,.1) 0 0 0 1px inset, …`，dark `rgba(233,239,249,.12) … inset, …`）；非激活项透明无阴影；`.canvas-dock`/`.hint`/`#tooltip`/`#toast`/`.ui-tip::after` 均有 `--shadow-2`；`.ui-stat` 5 个、透明无边框、`.stat-pill` 0 个；真实 Tab 键盘聚焦 → `outline: 2px solid`（首 4 个可聚焦元素）；h1/卡片标题/dock 标签/eyebrow `letter-spacing: normal`；390px 抽屉阴影存在且右缘无边框；每卡片强调实心块 ≤1。

### 1.2 最小余量项（非缺陷，登记为风险）
| 类别 | 最紧项 | 实测 | 阈值 | 余量 |
|---|---|---|---|---|
| A 文本 | light 选中项副文 vs 选中底（`--text-muted` / `--accent-soft→--bg`） | 4.70:1 | ≥4.5 | 0.20 |
| B 非文本 | light 节点描边 vs 画布（`--node-border` / `--canvas`） | 3.28:1 | ≥3.0 | 0.28 |
| C 上限 | **dark 装饰线 vs `--bg`（`--line-decor` #263146 / #0b1220）** | 1.44:1 | ≤1.5 | **0.06** |
| D ΔL* | light 控件填充 vs 内嵌井（`--ctl-bg` / `--surface-2`） | 3.2 | ≥3.0 | 0.20 |

---

## 2. 负向注入（Proven-Findings：门禁未被削弱）
在隔离副本 `.qa-tmp/qa-v2/neg/<case>/` 中破坏令牌（不触碰 `web/`），日志 `logs/qa/qa-v2/negative-v2.log`：

| 用例 | 注入 | 结果 |
|---|---|---|
| A | light `--line-decor` → `#8fa0b8` | **exit 1**，C 类 4 条 FAIL（2.66/2.48/2.28/2.27:1）✔ |
| B | light `--ctl-bg` → `#f7f9fc` | **exit 1**，D 类 3 条 FAIL（ΔL* 2.1/0.7/2.1）✔ |
| C | light `--ctl-bg` → `color-mix(...)` | **exit 1**（ValueError Traceback，未静默放过）→ 见 Minor-2 |
| D | `ui.css` 追加 `.qa-junk{color:#ff0000}` | **exit 1**，F-2 FAIL（命中 1）✔ |
| E | 删除 `@media (forced-colors: active)` 块 | **exit 1**，E FAIL（缺少块）✔ |
| F | light `--text-subtle` → `#8a97a8` | **exit 1**，A 类 3 条 FAIL（2.97/2.53/2.55:1）✔ |
| G | `ui.css` 追加 `.qa-junk-card{border:1px solid var(--line-decor)}` | **exit 0**（N1 白名单 2→3，越界 0）→ Minor-1 |
| G2 | 追加 `border:1px solid var(--line-strong)` | **exit 0**（N1 WARN 越界 1，但不影响退出码）→ Minor-1 |
| G3 | 追加 `border:1px solid rgba(16,24,40,.5)` | exit 1（由 F-2 字面色值拦截，非 N1） |

---

## 3. grep 取证
| 检查 | 结果 |
|---|---|
| `grep -nE '#[0-9a-fA-F]{3,8}\b\|rgba?\(' web/ui.css web/style.css` | **0 命中**（与审计 F-2 一致） |
| `--border*` / `--surface-3` / `--shadow-topbar` / `--btn-bd` / `ui-elev` / `stat-pill` 残留（css/html/js） | **0 命中**；运行时旧令牌解析值全部为空串 |
| `letter-spacing` | 仅 3 条且全为 `0`；`text-transform` 0 命中 |
| `--line-strong` 在 `ui.css` 出现次数（N3） | **0** |
| `--focus` | 仅 `:focus-visible` 规则（ui.css:24、ui.css:247、style.css:228） |
| `--shadow-1` | 仅 `ui.css:191`（`.ui-segmented__item.active`）（N7） |
| `--shadow-2` | `.ui-tip::after`(103)、`.ui-toast`(290)、`.ui-tooltip`(295)、`.ui-dock`(306)、`.ui-hint`(311)、窄屏 `.sidebar`(style.css:357)（N7 白名单内） |

---

## 4. 视觉走查（亲眼看图）
- `docs/audit/uiux7/shot-{light,dark,narrow-390}.png` 与 QA 重拍 `docs/audit/uiux8/shot-{light,dark,narrow-390}.png` **逐像素级一致**（可复现）。
- 结论：**「边框套边框」已消除**。卡片/顶栏/浮层无描边；左侧 4 张卡片靠 `--surface` 与 `--bg` 的色阶 + 圆角 + 留白分离，层级清晰（light 卡片 `#ffffff` / 页面底 `#e9edf3`；dark `#111a2b` / `#0b1220`）；控件（输入框、下拉、分段、次级按钮）为 `--ctl-bg` 色块，无可辨描边；dock/hint 以 `--shadow-2` 浮起，在画布上可分离；`.ui-callout`（`--surface-2`）在卡片内以淡一阶区分，无嵌套线；顶栏统计为纯数据读数，顶栏仅 1 个强调块（logo）。
- 窄屏 390：顶栏两行（品牌 / 分段），无横向溢出；`#hint` 底 760px 与 `.canvas-dock` 顶 765px，**间隙 5px，无重叠**（`.qa-tmp/qa-v2/narrow_rects.mjs`，`logs/qa/qa-v2/narrow-rects.log`）；dock/hint 阴影在窄屏可分离。
- 未发现新的可读性/溢出问题。

---

## 5. 对照 `docs/DESIGN.md` 抽查
- §2 令牌表：`--line-decor/-inset/-strong`、`--focus`、`--ctl-bg*`、`--text-muted/subtle`、`--accent-soft-hover`、`--scroll-thumb`、`--r-xs`、`--dur-fast/-panel`、`--ctl-h*`、`--fs-*`(17/15/13.5/12.5/12/11) 值与规范逐条一致；`--ctl-bg-on-page` 如规范所述保留未用。
- §3 组件规范：`.ui-stat` 结构/字号/无填充与 §3.13 一致（`app.js:1244`）；`--ghost`/`--icon`/`--sm`/`:disabled opacity .45`/`.ui-kbd`（`--r-xs` + `--surface` 反向）均落地；分段激活片 = `--ctl-active-bg` + inset 1px `--line-inset` + `--shadow-1`（书面豁免项）一致。
- §1.3 噪声预算 N1–N8：N2/N3/N6/N7/N8 可由脚本+探针断言；**N1 仅信息项且白名单按值匹配**（Minor-1）；N4/N5 由我的探针覆盖（42 项含每卡片强调块 ≤1）。
- §5.1 断言覆盖度：A/B/C/D 四类场景与规范表格一一对应（B 13 场景×2=26、C 10×2=20、D 7×2=14、A 含规范全部行并多出 `--accent-contrast` 等冗余行，共 94）；E/F 存在且可拦。
- §6 迁移清单：`.ui-elev-*`/`--btn-bd`/`--surface-3`/`--shadow-topbar` 已删；`style.css` 滚动条改 `--scroll-thumb`、`.legend-swatch` 改 `--line-inset`；`index.html` 无需改类名；`app.js` 仅 `renderStats` 改为 `.ui-stat`，契约令牌未动。
- v1 冲突声明：`docs/DESIGN_SYSTEM.md` 顶部有废弃横幅（"已被 docs/DESIGN.md 取代…仅作历史留档"）✔；但 `web/index.html:11` 注释仍写「见 docs/DESIGN.md 与 docs/DESIGN_SYSTEM.md」→ Minor-3。

---

## 6. 发现（全部 Minor，均为门禁/文档层面，无实现行为缺陷）

**Minor-1 · N1「容器边框数=0」不可由门禁失败，且白名单按值而非按选择器匹配**
- 复现：`cp -r tests web` 到隔离目录后，在 `web/ui.css` 追加 `.qa-junk-card { border: 1px solid var(--line-strong); }`，运行 `.venv/bin/python tests/contrast_audit.py` → `exit=0`，仅输出 `G(N1) … WARN … 越界 1 条`；追加 `border: 1px solid var(--line-decor)` 的任意选择器 → 越界 0（`tests/contrast_audit.py:459` 按 `"var(--line-decor)" in value` 放行，不看选择器）。
- 违反：`docs/DESIGN.md §1.3 N1`（列为「可断言验收条款：容器边框数=0」）与 §5.3（标为可选/非阻塞）自相矛盾；本轮用户诉求正是「消除边框套边框」，其核心断言目前不可失败。
- 影响：未来回归若把容器边框加回（用 `--line-strong`），对比度门禁不会报警（只能靠运行时探针）。当前实现已由运行时 computed-style 断言兜住（我的 42 项探针含卡片/顶栏 border=0），故不是行为缺陷。
- 建议（owner: coder）：把 N1 升格为硬门禁（进 `hard_fail`），白名单改为「选择器 + 值」双条件（仅 `.ui-section` / `.ui-loading::before` / forced-colors 块内）。

**Minor-2 · `color-mix()` 写入令牌时脚本以 Traceback 退出而非结构化 F-1 FAIL**
- 复现：隔离副本中 `--ctl-bg: color-mix(in srgb, #ffffff 90%, #000000)` → `exit=1`，stderr `ValueError: 无法解析颜色`（`tests/contrast_audit.py:89`，在 `palette_stats` 阶段抛出），stdout 只有表头，无 F-1 FAIL 行、无汇总。
- 判定：未静默放过（退出码 1 阻断），但 `docs/DESIGN.md §5.1-F` 要求「必须报错」——当前是未捕获异常，诊断信息退化，且 F-1 的 `token_format_problems` 检查（预期应产出该条）实际未执行到。
- 建议：`palette_stats` 前先过滤/跳过无法解析的令牌，或把 `ValueError` 捕获为 `format` 行。

**Minor-3 · `web/index.html` 头部注释仍指向已废弃的 v1 文档**
- `web/index.html:11`：「见 docs/DESIGN.md 与 docs/DESIGN_SYSTEM.md」；`docs/DESIGN_SYSTEM.md` 已声明「已被取代…仅作历史留档」。
- 建议：注释改为仅指向 `docs/DESIGN.md`（或注明 v1 为历史留档）。

---

## 7. 未验证项（诚实声明）
1. `@media (forced-colors: active)` 的**真实渲染**（无头浏览器不模拟；仅断言代码块存在 + 选择器白名单）。
2. `--shadow-2` 浮层在 `--canvas` 上的**可分离性**（仅人工看 light/dark/390 三张截图；未量化）。
3. **原生 checkbox** 未勾选边界 3:1（UA 绘制，无令牌；截图仅覆盖 1440 首屏与 390 首屏）。
4. `color-mix()` 派生值（加载遮罩 `--canvas 74%`、scrim）的实际合成结果——不在门禁口径内（§5.4 已声明）。
5. 分段激活片「像一个拇指」的观感——仅截图人工确认，未做像素/感知实验。
6. 状态视觉未逐一截图：hover / pressed / disabled / 骨架 / 错误 toast / tooltip 气泡 / 抽屉打开态（仅用 `CSS.forcePseudoState` 验证下拉 hover 与键盘 Tab 聚焦）。
7. 浏览器覆盖：仅 `chrome-headless-shell 1248`（macOS arm64）；未测 Firefox / Safari / Windows。
8. 性能与动效（`--dur-fast/-panel`、`prefers-reduced-motion`）未实测。
