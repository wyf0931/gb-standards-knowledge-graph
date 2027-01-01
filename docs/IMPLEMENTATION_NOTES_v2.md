# IMPLEMENTATION_NOTES_v2 — 色块优先 / Tonal Surfaces 落地记录

规范：`docs/DESIGN.md`（v2，取代 `docs/DESIGN_SYSTEM.md` v1 的「控件必须有 3:1 边框」红线）
日期：2026-12-31　证据目录：`logs/qa/`、`docs/audit/uiux7*`

## 1. 逐文件改动

| 文件 | 改动 |
|---|---|
| `web/tokens.css` | 按设计附录 A.1 整体替换：新增 `--ctl-bg / -hover / -on-page`、`--ctl-active-bg`、`--accent-soft-hover`、`--scroll-thumb`、`--line-decor/inset/strong`、`--r-xs`、`--dur-fast`、`--dur-panel`、`--ctl-h/sm`、`--lh-body/tight`；**删除** `--border*`、`--surface-3`、`--shadow-topbar`；改值：`--surface-2` `#f5f7fa`、`--text-muted` `#4f6079`、`--accent-soft` .10/.16、`--danger-soft` .14、`--ease` M3 emphasized、`--fs-xs` 12、`--fs-2xs` 11、`--shadow-1/2`。 |
| `web/ui.css` | 附录 A.2 结构整体替换：所有控件 `border: 0` + 填充 `--ctl-bg`；卡片/顶栏无阴影；`.ui-elev-1/2/3` 删除；`.ui-hint` 改 `--shadow-2`；骨架渐变 `--surface-3 → --ctl-bg`；新增 `.ui-stat`；末尾 `@media (forced-colors: active)` 兜底块；去 CJK 字距与 `uppercase`。N1 白名单只剩 3 处（`.ui-section` 顶线、`.ui-loading::before` 指示环、forced-colors 块）。 |
| `web/style.css` | `.topbar` 去掉 `--shadow-topbar`；`h1/h2/h3` 去负字距；`.stats` gap `--sp-3`；`.dock-label` 去 `letter-spacing/.06em` + `uppercase`；滚动条滑块 `--border-strong → --scroll-thumb`；`.legend-swatch` 内描边 `--border-soft → --line-inset`、圆角 `--r-xs`；`.legend-line` 圆角 `--r-xs`；`.legend-shape-diamond` 去圆角；`body` 行高 `--lh-body`。 |
| `web/index.html` | 仅样式层说明注释（改动类名 = 0）。 |
| `web/app.js` | `renderStats()`：`span.ui-chip.stat-pill` → `span.ui-stat`（顶栏 5 个读数）。其余不变；`readToken()` 读取的 25 个契约令牌名全部未动。 |
| `tests/contrast_audit.py` | v2 门禁重写：A 文本 ≥4.5 / B 非文本 ≥3 / **C 非承重线 ≤1.5（新增上限）** / **D 控件填充 vs 父表面 ΔL\*（新增）** / E forced-colors 块存在性 / F 令牌格式与零字面色值 / G N1+N8 噪声预算（信息项）。删除 v1 的 4 条 `--border-strong` 边框项（§5.2）。 |

## 2. 与规范的偏差（均不改变设计决策）

1. **注释**：`tokens.css / ui.css / style.css` 增加了解释性注释（N1 白名单标注、v2 理由），附录 A 是"结构"版，注释不影响任何声明。
2. **`contrast_audit.py` 新增 `kind="format"` 行**：令牌写成 `color-mix()` 等不可解析格式时，输出一条明确 FAIL 行并以退出码 1 结束（§5.1-F 要求"报错而不是静默跳过"；原先会抛 traceback）。
3. **F-2（`ui.css/style.css` 零字面色值）与 E 为阻塞项，G（N1/N8）按 §5.3「可选」处理为信息项**——实测两者本就 PASS（N1 越界 0、letter-spacing 全部 0）。
4. 设计值全部按规范采纳、**无任何值因审计失败而改动**（附录 B 的预期比值与实测一致，例如 `--text-muted / --ctl-bg` 5.49、`--line-decor / --surface` 1.27）。

## 3. 验证结果

| # | 命令 | 退出码 | 关键数字 |
|---|---|---:|---|
| 1 | `.venv/bin/python tests/contrast_audit.py --json`（`logs/qa/contrast-v2.json`） | 0 | 文本 94 条 / FAIL 0；非文本下界 26 / 0；**上限 20 / 0**；**ΔL\* 14 / 0**；forced-colors PASS；字面色值 0；N1 越界 0（白名单 2 + forced-colors 2）；letter-spacing 仅 0 |
| 2 | 故障注入 5 项（中间带线、浅文字、`color-mix` 令牌、ΔL\* 不足、删兜底块）（`logs/qa/contrast-v2-negative.log`） | **1** | 5 类违规各自产出 FAIL 行（如 `--line-decor/--surface` 2.47 > 1.5、`ΔL* 3.2 < 4.0`），证明门禁未被削弱 |
| 3 | `.venv/bin/python -m unittest discover -s tests`（`logs/qa/unittest-v2.log`） | 0 | Ran 62 tests, OK, 0.82s |
| 4 | `node tests/uiux_runtime_check.mjs --out docs/audit/uiux7`（`logs/qa/runtime-v2.log`） | 0 | 顶栏 66px、overlaps `[]`、390px 无横向溢出、抽屉按钮 36px、cy 标签 12px、面板标题 12px、拖拽跟随 3 模式坐标一致 |
| 5 | `.qa-tmp/probe_components.mjs`（computed style 取证，`logs/qa/runtime-components-v2.json`） | 0 | 23 断言 × 2 主题全 PASS：卡片/顶栏 shadow=none 且 border=0px；输入/下拉/分段/次级按钮背景 = `rgb(233,238,245)`/`rgb(28,40,68)`；激活片 = `--ctl-active-bg` + `inset 1px --line-inset` + shadow-1；dock/hint/tooltip/toast 有 shadow-2；`.ui-stat` ×5、旧 `.stat-pill` 0；Tab 聚焦 outline 2px solid；`--border*`/`--surface-3`/`--shadow-topbar` 解析值全空 |
| 6 | grep 取证（`logs/qa/greps-v2.log`） | 0 | `#hex/rgba` in `ui.css/style.css` = **0**；`--border*` / `--surface-3` / `--shadow-topbar` / `--btn-bd` / `stat-pill` / `ui-elev-*` 残留 = **0**；`--line-strong` 在 `ui.css` 出现 0 次 |

截图：`docs/audit/uiux7/shot-light.png`、`shot-dark.png`、`shot-narrow-390.png`；`docs/audit/uiux7-runtime_check.json`。

## 4. 未验证 / 残余风险

1. **forced-colors 实际渲染**：无头浏览器不模拟高对比模式，仅验证了兜底块存在且选择器白名单完整（§5.1-E）。
2. **浮层在画布上的可分离性**：`--surface` vs `--canvas` 仅 1.03:1，靠 `--shadow-2` 分层——阴影不可用对比度度量，仅截图人工确认。
3. **原生 checkbox 未勾选边界的 3:1**：由 UA 绘制（Windows/macOS 均满足），无令牌可测；`accent-color: var(--accent)` 已保留。
4. **`color-mix()` 派生叠加层**（`.ui-loading` 遮罩、`.ui-scrim`）：审计脚本只读令牌，不评估合成结果（规范 §5.4 同口径）。
5. **分段激活片"拇指感"**：内描边 + `--shadow-1` 的合成观感无法度量，见 `shot-light/dark.png` 人工走查。
6. `docs/DESIGN_SYSTEM.md`（v1）**已标注废弃**（文件顶部横幅：由 `docs/DESIGN.md` 取代，仅作历史留档），**以 `docs/DESIGN.md` 为准**；其 3:1 边框红线不再适用。

---

## 5. 收口修复（QA v2 Minor ①–③，2027-01-01）

依据 `docs/qa/QA_REPORT_v2.md`（PASS-with-Minor，0 Blocker / 0 Major / 3 Minor），S 级小修，未扩大范围。

| 改动 | 文件 | 内容 |
|---|---|---|
| Minor ① | `tests/contrast_audit.py` | N1 由「信息项」升格为**硬门禁**（计入 `hard_fail`）：越界输出 `FAIL kind="N1"`（行号 + 选择器 + 声明 + 原因）并退出码 1。白名单改为**显式选择器列表、不按值匹配**（`N1_WHITELIST`：`.ui-section` 仅 `border-top*`、`.ui-loading::before` 任意方向、`@media (forced-colors: active)` 块内任意 `border`）；新增 `_rule_index` / `_scope_for` 做选择器级定位，删除旧的行文本 + `"var(--line-decor)" in value` 放行逻辑。N8（letter-spacing）同步升格为硬门禁（§1.3 优先）。 |
| Minor ① | `docs/DESIGN.md` | §1.3 N1/N8 行改述为硬门禁 + 选择器级白名单，并加注记（2027-01-01，依据 QA v2 Minor ①）；§5.3 原「可选，非阻塞」条目改写为硬门禁条目（消除与 §1.3 的矛盾）+ 注记。 |
| Minor ② | `tests/contrast_audit.py` | `color-mix()` 等不可解析令牌不再抛 Traceback：`palette_stats` 跳过并登记（仅颜色型值）、`audit` 的 overlay 解析纳入 try、`main` 兜底捕获 → 输出 `FAIL kind="format"` 结构化行（`tokens.css` 侧 token + 审计表侧行）→ 退出码 1。 |
| Minor ② | `docs/DESIGN.md` | §5.1-F 补充「报错形式：结构化 FAIL、禁止 Traceback」+ 注记（QA v2 Minor ②）。 |
| Minor ③ | `web/index.html:11` | 头部注释改指 `docs/DESIGN.md`（v2 唯一事实源），去掉已废弃的 `docs/DESIGN_SYSTEM.md`；类名/结构零改动。 |

### 自验（日志 `logs/qa/qa-v2-fix/`）
| # | 命令 | 退出码 | 关键数字 |
|---|---|---:|---|
| 1 | `.venv/bin/python tests/contrast_audit.py --json`（`contrast-v2-fix.log`） | 0 | A 94/0、B 26/0、C 20/0、D 14/0、F-1/F-2 PASS、E PASS、`PASS kind="format"`、N1 越界 0（白名单 3 + forced-colors 2）、N8 PASS（3 条声明）。最紧余量：A 4.70（+0.20）、B 3.28（+0.28）、C 1.44（−0.06）、D ΔL\* 2.8（+0.8） |
| 2 | 注入 ①：`.qa-junk-card{border:1px solid var(--line-decor)}` + `{var(--line-strong)}`（`neg-case1-border.log`） | **1** | `FAIL kind="N1"` ×2（行号 + 选择器 `.qa-junk-card`/`.qa-junk-card2`） |
| 3 | 注入 ②：`--ctl-bg: color-mix(...)`（`neg-case2-colormix.log`） | **1** | 29 条 `kind="format"` FAIL 行，**Traceback 0** |
| 4 | 注入 ③：原样副本（`neg-case3-clean.log`） | 0 | N1/N8/format 全 PASS |
| 5 | 注入 ④：`.ui-section{border:1px solid …}`（四边）+ `letter-spacing:.1em`（`neg-case4-extra.log`） | **1** | N1 仅允许 `border-top*` 的 reason 生效；N8 `FAIL kind="N8"` |
| 6 | `.venv/bin/python -m unittest discover -s tests`（`unittest.log`） | 0 | Ran 62 tests, OK, 0.89s |
| 7 | `node tests/uiux_runtime_check.mjs --out .qa-tmp/qa-v2-fix`（`runtime.log`） | 0 | `ok:true`；顶栏不换行/无重叠、390 无横向溢出、拖拽 5 场景一致 |
| 8 | grep 取证（`grep.log`） | — | `ui.css`/`style.css` 字面色值 0；旧令牌残留 0；`letter-spacing` 3 条全 0；`text-transform` 0；`index.html` 中 `DESIGN_SYSTEM` 0 |

残余风险：N1 只覆盖 `web/ui.css`（与 §1.3 口径一致，`style.css` 不在扫描面）；`text-transform: uppercase` 未纳入脚本断言（当前 grep 0 命中）；N8 升格后，未来若给拉丁眉标加非 0 字距会被门禁拦下，需先改 §1.3。

---

## 6. 收口修复 2（QA v2 第 2 轮 O1 / O3，2027-01-01）

依据 `docs/qa/QA_REPORT_v2_round2.md`（PASS，0/0/0）的 3 条非阻塞观察，本轮只处理 O1 + O3（+ O2 记注），S 级小修。

| 观察 | 文件 | 内容 |
|---|---|---|
| O1（必须修） | `tests/contrast_audit.py` | N1 由「整串选择器任一命中即放行」改为**选择器级判定**：逗号选择器按 `,` 拆分后要求**全部片段**都被白名单放行，任一片段越界 → 整条声明计入 N1 越界（`FAIL kind="N1"` + 行号 + 选择器 + 声明 + 逐片段原因），exit 1。白名单语义不变（`.ui-section` 仅 `border-top*`、`.ui-loading::before` 任意、`@media (forced-colors: active)` 块内任意）；顺带把多行选择器折成单行输出，避免 FAIL 行被换行截断。 |
| O2（只记不扩） | `docs/DESIGN.md` §5.3 | 加注记：N1 扫描范围为 `web/ui.css`，`web/style.css` 不在扫描范围内（已知覆盖边界，代码评审兜底）。 |
| O3 | `docs/IMPLEMENTATION_NOTES_v2.md:44` | 本条改为「`docs/DESIGN_SYSTEM.md`（v1）已标注废弃（顶部横幅），以 `docs/DESIGN.md` 为准」。 |

### 自验（日志 `logs/qa/qa-v2-fix2/`，注入用 `.qa-tmp/qa-v2-fix2/iso/` 隔离副本）
| # | 用例 | 退出码 | 结果 |
|---|---|---:|---|
| 1 | 注入 `.ui-card, .ui-section{border-top:1px solid var(--line-decor)}`（`neg1-multiselector.log`） | **1** | `FAIL kind="N1" ui.css:359 选择器 ".ui-card, .ui-section"`（`.ui-card` 不在白名单） |
| 2 | 注入 `.qa-junk-card{border:1px solid var(--line-decor)}`（`neg2-container-border.log`） | **1** | `FAIL kind="N1"`（单选择器容器边框） |
| 3 | 注入 `.ui-section{border-top:1px solid var(--line-decor)}`（`case3-legal-section-top.log`） | 0 | N1 白名单 4 条，合法 |
| 4 | 注入 `.ui-section{border-right:1px solid var(--line-decor)}`（`neg4-section-border-right.log`） | **1** | `FAIL kind="N1"`（仅允许 `border-top*`） |
| 5 | 注入 `letter-spacing:.1em`（`neg5-letterspacing.log`） | **1** | `FAIL kind="N8"` |
| 6 | 干净代码（`case6-clean.log`） | 0 | N1/N8 全 PASS |
| 7 | `.venv/bin/python tests/contrast_audit.py --json`（`clean-contrast.json`） | 0 | A 94/0、B 26/0、C 20/0、D 14/0、F-1/F-2 PASS、E PASS、N1 越界 0、N8 PASS；最紧余量 A 4.70(+0.20)、B 3.28(+0.28)、C 1.44(−0.06)、D ΔL\* 3.2(+0.2) |
| 8 | `.venv/bin/python -m unittest discover -s tests`（`unittest.log`） | 0 | Ran 62 tests, OK, 0.86s |
| 9 | `node tests/uiux_runtime_check.mjs --out .qa-tmp/qa-v2-fix2`（`runtime.log`） | 0 | `ok:true` |

残余风险：沿用 §5 末段（N1 不覆盖 `style.css`、`text-transform: uppercase` 无脚本断言）。
