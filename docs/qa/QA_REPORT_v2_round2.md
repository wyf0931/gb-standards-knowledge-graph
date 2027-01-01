# QA_REPORT_v2_round2 — v2 Minor 收口修复的第 2 轮独立 smoke 复核

- **mode**: smoke（仅复核 3 条 Minor 是否闭环 + 无回归；不做 full 回归）
- **Verdict**: **PASS**（3 条 Minor 全部 **CLOSED**）
- **计数**: Blocker 0 / Major 0 / Minor 0（未闭环）；新发现 3 条非阻塞观察（O1–O3）
- **范围**: 只读验收。未改 `web/` 与 `tests/` 源码（注入全部在隔离镜像副本内完成）。
- **证据落盘**: `logs/qa/qa-v2-round2/`、`.qa-tmp/qa-v2-round2/`
- **时间**: 2027-01-01（服务 8765 运行中，PID 12094，`bin/ops.sh status` → health OK，未 stop）

---

## 1. 3 条 Minor 闭环状态

| # | 上轮 Minor | 独立复现结果 | 状态 |
|---|---|---|---|
| Minor-1 | N1「容器边框数=0」不可失败 + 白名单按值匹配 | ① `.ui-card` 加 `border:1px solid var(--line-decor)` → **exit 1** + `FAIL kind="N1" ui.css:111 选择器 .ui-card`；② `.ui-section` 改 `border:` 四边 → **exit 1**（白名单仅允许 `border-top*`，输出 reason）；③ `.ui-section` 追加 `border-right` → **exit 1**；④ 合法代码 → **exit 0**。白名单改为显式选择器列表（`.ui-section` / `.ui-loading::before` / forced-colors 块内），`"var(--line-decor)" in value` 值匹配已删除 | **CLOSED** |
| Minor-2 | `color-mix()` 令牌 → Traceback 而非结构化 FAIL | `--accent: color-mix(in srgb, #1c4fd6 80%, #ffffff)` → **exit 1**，`FAIL kind="format" [tokens.css·light]` + 9 条审计行 `kind="format"`，**stderr 无 Traceback**，汇总与 `F-1 FAIL` 正常输出 | **CLOSED** |
| Minor-3 | `web/index.html:11` 注释仍指向 `DESIGN_SYSTEM.md` | `web/index.html` 头部注释已改为「见 `docs/DESIGN.md`（v2，风格规范唯一事实源）」；`web/index.html` 中 `DESIGN_SYSTEM` **0 命中** | **CLOSED** |

> Minor-2 附带观察：`color-mix` 注入后审计行由 94 降为 88（依赖 `--accent` 的 6 行无法计算），但这 6 行全部以 `kind="format"` FAIL 显式报告并进「未通过清单」——**无静默跳过**，符合 `docs/DESIGN.md §5.1-F`。

---

## 2. 实跑证据（全部由 QA 自行复跑）

| # | 命令 | 结果 | 日志 |
|---|---|---|---|
| 1 | `.venv/bin/python tests/contrast_audit.py --json` | **exit 0**；A 文本 94/FAIL 0；B 非文本下界 26/0；C 上限 20/0；D ΔL* 14/0；信息项 6；`kind="format"` PASS（0 条）；F-1 PASS；F-2 字面色值 0；E forced-colors PASS；G(N1) PASS（白名单 3 条 + forced-colors 2 条，越界 0）；G(N8) PASS（3 条声明全为 `0`） | `logs/qa/qa-v2-round2/contrast-r2.log` |
| 2 | 负向注入 6 例（隔离镜像 `.qa-tmp/qa-v2-round2/inj-*`） | 见 §3 | `logs/qa/qa-v2-round2/neg-injection.log`、`neg-*.log` |
| 3 | `.venv/bin/python -m unittest discover -s tests` | **Ran 62 tests, OK**（exit 0） | `logs/qa/qa-v2-round2/unittest-r2.log` |
| 4 | `CHROME=<chrome-headless-shell-1248> node tests/uiux_runtime_check.mjs --out .qa-tmp/qa-v2-round2` | **exit 0**，`runtime_check.json` `ok:true`（顶栏不换行/无重叠、390 无横向溢出、拖拽 5 场景坐标一致、主题切换 cy 节点色变化） | `logs/qa/qa-v2-round2/runtime-r2.log`、`.qa-tmp/qa-v2-round2/runtime_check.json`、3 张截图 |
| 5 | grep 取证 | `web/ui.css` + `web/style.css` 字面色值 **0 命中**；上轮旧令牌/旧类名清单（`--border*`/`--surface-3`/`--shadow-topbar`/`--btn-bd`/`ui-elev`/`stat-pill`）**0 命中**；`letter-spacing` 3 条全为 `0`；`text-transform` 0；`--line-strong` 在 `ui.css` **0 次**；`index.html` 无 `DESIGN_SYSTEM` | §4 |
| 6 | 规范一致性抽查 | 见 §5 | — |

### 2.1 最紧余量（与第 1 轮一致，无漂移）

| 类别 | 最紧项 | 实测 | 阈值 | 余量 |
|---|---|---|---|---|
| A 文本 | light 选中项副文 vs 选中底（`--text-muted` / `--accent-soft→--bg`） | 4.70:1 | ≥4.5 | 0.20 |
| B 非文本下界 | light 节点描边 vs 画布（`--node-border` / `--canvas`） | 3.28:1 | ≥3.0 | 0.28 |
| C 上限 | dark 装饰线 vs `--bg`（`--line-decor` `#263146` / `#0b1220`） | **1.44:1** | ≤1.5 | **0.06** |
| D ΔL* | light 控件填充 vs 内嵌井（`--ctl-bg` / `--surface-2`） | 3.2 | ≥3.0 | 0.20 |

---

## 3. 负向注入矩阵（隔离副本，工作区零残留）

| 用例 | 注入（副本内） | 期望 | 实测 |
|---|---|---|---|
| clean | 无（基线镜像） | exit 0 | **exit 0** ✔ |
| container-border | `ui.css` `.ui-card` 加 `border:1px solid var(--line-decor)` | exit 1 + `kind="N1"` | **exit 1**，`FAIL kind="N1" ui.css:111 .ui-card` ✔ |
| color-mix-token | `tokens.css` `--accent` → `color-mix(...)` | exit 1 + `kind="format"` + 无 Traceback | **exit 1**，format FAIL ×10，无 Traceback ✔ |
| section-4sides | `.ui-section` 改 `border: 1px solid var(--line-decor)` | exit 1 | **exit 1**（`kind="N1"`，reason 列白名单仅允许 `border-top*`）✔ |
| section-right | `.ui-section` 追加 `border-right` | exit 1 | **exit 1** ✔ |
| letter-spacing | `.ui-card__title` 改 `letter-spacing: .1em` | exit 1 + `kind="N8"` | **exit 1**，`FAIL kind="N8" ui.css:116` ✔ |
| 边界 O1（见 §6） | `.ui-card, .ui-section { border-top: 1px solid var(--line-strong) }` | — | **exit 0**（白名单按选择器列表任一命中放行）⚠ 见 O1 |
| 边界 O2（见 §6） | `style.css` 加容器边框 | — | **exit 0**（N1 只扫 `ui.css`）⚠ 见 O2 |

**无残留证明**：`logs/qa/qa-v2-round2/hashes-before.txt` vs 运行后逐文件 sha256 比对 → `web/` 与 `tests/` 源码 **0 差异**（仅 `tests/__pycache__/*.pyc` 因 QA 自身 `py_compile` 重写，属缓存产物）；`git status --porcelain web tests` 与开工前一致。

---

## 4. grep 取证明细

| 检查 | 结果 |
|---|---|
| `#[0-9a-fA-F]{3,8}\b\|rgba?\(` in `web/ui.css` `web/style.css` | 0 / 0（与审计 F-2 一致） |
| 旧令牌/旧类名（`--border*`/`--surface-3`/`--shadow-topbar`/`--btn-bd`/`ui-elev`/`stat-pill`）in `web/` | **0 命中** |
| `letter-spacing` in `web/*.css` | 3 条（`ui.css:116`、`ui.css:117`、`ui.css:220`）全为 `0` |
| `text-transform` in `web/*.css` | 0 |
| `--line-strong` in `web/ui.css`（N3） | 0 |
| `docs/` 中 `DESIGN_SYSTEM.md` 引用 | 6 处，**全为「取代/历史/研究背景/QA 报告」性质**，无一处是「现行规范」活引用（见下） |

`docs/` 中剩余 `DESIGN_SYSTEM` 命中及性质：
1. `docs/DESIGN_SYSTEM.md:1-3` — 文档自身顶部的**废弃横幅**（「已被 docs/DESIGN.md 取代…仅作历史留档」）✔ 历史性质
2. `docs/DESIGN.md:3` — 声明「取代 `DESIGN_SYSTEM.md`（v1）」✔ 取代声明
3. `docs/IMPLEMENTATION_NOTES_v2.md:3,44,58` — 迁移说明/历史记录（第 44 行内容已过期，见 O3）
4. `docs/research/2026-ui-component-philosophy.md:13,192` — 研究背景（批评 v1 红线，非现行规范）
5. `PROGRESS.md:28,137`、`docs/qa/QA_REPORT_v2.md:79,97` — 历史记录 / QA 报告

**结论：`docs/` 无指向 v1 的活引用**（规范唯一事实源 = `docs/DESIGN.md`）。

---

## 5. 规范 ↔ 实现一致性（`docs/DESIGN.md` §1.3 / §5.1-F / §5.3 vs `tests/contrast_audit.py`）

| 检查 | 结果 |
|---|---|
| §1.3 N1 与 §5.3 是否已无矛盾 | ✔ 已统一：§1.3 标「**硬门禁**…越界 → `FAIL kind="N1"` + 退出码 1」，§5.3 标「**硬门禁，非可选**（计入 `hard_fail`）」，两处白名单表述一致，并各有 2027-01-01 注记说明上轮矛盾已修复 |
| §1.3 N8 与 §5.3 | ✔ 一致（只允许 `0/0px/0em/0rem`；实现正则 `0(?:\.0+)?(?:px|em|rem)?` 与之等价，另容忍 `0.0` 写法，属更宽容但无害） |
| §5.1-F 结构化报错 | ✔ 实现与规范逐条对上：`tokens.css` 侧 token 名+值+原因、审计行侧 `status=FAIL` 类别=格式错误、入「未通过清单」、退出码 1、`palette_stats` 跳过不可解析令牌 |
| N1 白名单规范 vs 实现 `N1_WHITELIST` | ✔ **一一对应，无宽窄差**：`.ui-section` → `{border-top, border-top-width, border-top-color, border-top-style}`；`.ui-loading::before` → 任意；`@media (forced-colors: active)` 链上任意（实现按 `chain` 判定）。值匹配已删除 |
| `hard_fail` 组成 | ✔ 含 `not noise["n1_ok"]` 与 `not noise["n8_ok"]`（`tests/contrast_audit.py` 汇总段） |
| 规范范围 | N1 只扫 `web/ui.css`（§1.3/§5.3 均如此写明）→ 与 O2 一致，非实现擅改范围 |

---

## 6. 新发现（非阻塞观察，不阻断发布）

**O1 · N1 白名单按「选择器列表任一部分命中」放行（门禁健壮性）**
- 复现：隔离副本 `ui.css` 追加 `.ui-card, .ui-section { border-top: 1px solid var(--line-strong); }` → `.venv/bin/python tests/contrast_audit.py` **exit 0**，`G(N1) PASS（白名单 4 条）`。
- 原因：`check_noise_budget()` 把 `selector` 按逗号切分后取首个命中 `N1_WHITELIST` 的片段判定，未要求**全部片段**都在白名单内。
- 影响：需刻意写出「白名单选择器 + 容器」的逗号组合才能绕过；当前 `web/ui.css` 无此类规则（白名单 3 条均单选择器），**不是现有缺陷**。
- 建议（owner: coder，可延后）：白名单判定改为「选择器列表全部片段均命中」或先对逗号规则报 `kind="N1"`。证据：`logs/qa/qa-v2-round2/neg-edge-multiselector.log`

**O2 · N1 不覆盖 `web/style.css`（外壳层）**
- 复现：隔离副本 `style.css` 追加 `.qa-junk-panel { border: 1px solid var(--line-strong); }` → **exit 0**。
- 说明：`docs/DESIGN.md §1.3/§5.3` 明确把 N1 范围定为 `web/ui.css`，故**与规范一致**；且 `style.css:198` 现有 `.sidebar::-webkit-scrollbar-thumb { border: 2px solid transparent; }`（滚动条留白技巧）若纳入范围会被判越界，因此不建议在收口轮改动。登记为覆盖盲区，供后续迭代决策。

**O3 · `docs/IMPLEMENTATION_NOTES_v2.md:44` 内容过期（文档）**
- 该行写「`docs/DESIGN_SYSTEM.md`（v1）未删除也未加废弃横幅」，但该文件顶部**已有**废弃横幅（见 §4 第 1 条）。属历史笔记过期，不影响任何门禁。

---

## 7. 未验证清单（诚实声明，沿用第 1 轮并说明未覆盖项）

1. `@media (forced-colors: active)` 的**真实渲染**（无头浏览器不模拟，仅断言代码块存在 + 选择器白名单 + N1 豁免）。
2. `--shadow-2` 浮层在 `--canvas` 上的**可分离性**（仅截图人工确认，未量化）。
3. 原生 checkbox 未勾选边界 3:1（UA 绘制，无令牌）。
4. `color-mix()` 派生值（加载遮罩 `--canvas 74%`、scrim）实际合成结果——不在门禁口径内（§5.4 已声明）。
5. 状态视觉未逐一截图：hover / pressed / disabled / 骨架 / 错误 toast / tooltip 气泡 / 抽屉打开态（本轮未重跑第 1 轮 42 项独立探针，属 smoke 范围裁剪）。
6. 浏览器覆盖：仅 `chrome-headless-shell 1248`（macOS arm64），未测 Firefox / Safari / Windows。
7. 性能与动效（`--dur-*`、`prefers-reduced-motion`）未实测。
8. O1/O2 为门禁健壮性观察，未作为缺陷计入计数，也未要求 coder 返工（预算内最后一轮）。

---

## 8. 结论

- 3 条 Minor **全部 CLOSED**（独立复现，未采信 coder 日志）。
- 无 Blocker / 无 Major / 无新 Minor；A–G 全部门禁 PASS，62 单测 OK，运行时 `ok:true`，`web/`+`tests/` 零脏改动。
- **Verdict: PASS**。可发布；O1/O2/O3 作为后续迭代的可选改进项登记。

---

## 9. O1 回归 smoke（第 3 轮，仅复核 O1 修复；2027-01-01）

- **mode**: smoke（只验 O1 逗号选择器绕过修复 + 正向豁免不回归 + 干净代码基线；不做 full 回归）
- **Verdict**: **PASS** — **O1 CLOSED**（Blocker 0 / Major 0 / Minor 0；无新发现）
- **范围**: 只读验收。所有注入在隔离镜像副本 `.qa-tmp/qa-v2-round3/iso/`（`tests/`+`web/` 完整拷贝）内完成，工作区 `web/`、`tests/` 零改动。
- **证据落盘**: `logs/qa/qa-v2-round3/`（`injection-summary.log`、`case*-*.log`、`clean-contrast.json`、`contrast-exit.log`、`unittest.log`、`hashes-before/after.txt`、`git-status-before/after.txt`）
- **服务**: 8765 未 stop，`/health` → HTTP 200，`bin/ops.sh status` → OK

### 9.1 O1 复现用例（上轮绕过的原始组合，本轮改用 `--line-decor`）

| # | 注入（副本 `web/ui.css` 追加） | 期望 | 实测 exit | 关键输出 |
|---|---|---|---:|---|
| 1 | `.ui-card, .ui-section { border-top: 1px solid var(--line-decor); }` | exit 1 + `kind="N1"` | **1** ✔ | `FAIL kind="N1" ui.css:361 选择器 .ui-card, .ui-section …（.ui-card 不在 N1 白名单内（容器边框数必须为 0））` |
| 1b（附加） | 多行逗号选择器 `.ui-section,\n.ui-card { border-top: … }` | exit 1 + `kind="N1"` | **1** ✔ | `FAIL kind="N1" ui.css:362 选择器 .ui-section, .ui-card …（.ui-card 不在 N1 白名单内）`（选择器已折成单行，未被换行截断） |
| 1c（附加） | 三片段 `.ui-card, .ui-section, .ui-loading::before { border-top: … }` | exit 1 + `kind="N1"` | **1** ✔ | `FAIL kind="N1"`（白名单片段在后也不能掩护容器） |

### 9.2 正向豁免不回归 / 既有负向不回归

| # | 注入 | 期望 | 实测 exit | 关键输出 |
|---|---|---|---:|---|
| 2 | `.ui-section { border-top: 1px solid var(--line-decor); }` | exit 0 | **0** ✔ | G(N1) PASS（白名单 4 条，无越界） |
| 3 | `.ui-section { border-right: 1px solid var(--line-decor); }` | exit 1 | **1** ✔ | `FAIL kind="N1"`（`.ui-section` 白名单仅允许 `border-top*`） |
| 4 | `.ui-card__title { letter-spacing: .1em; }` | exit 1 | **1** ✔ | `FAIL kind="N8" ui.css:361 letter-spacing: .1em` |
| — | clean（无注入，隔离基线） | exit 0 | **0** ✔ | 与工作区基线一致 |

### 9.3 干净代码基线（工作区实跑）

| 命令 | 结果 |
|---|---|
| `.venv/bin/python tests/contrast_audit.py --json` | **exit 0**，stderr 0 字节；A 文本 94/FAIL 0、B 非文本下界 26/0、C 上限 20/0、D ΔL\* 14/0、信息项 6；`kind="format"` PASS（0 条）；F-1 PASS、F-2 字面色值命中 0；E forced-colors PASS；G(N1) PASS（白名单 3 条：`.ui-loading::before`×2 @279/280、`.ui-section` @321 + forced-colors 2 条，越界 0）；G(N8) PASS（3 条声明全为 `0`：`ui.css:116/117/220`） |
| `.venv/bin/python -m unittest discover -s tests` | **exit 0**，`Ran 62 tests in 0.824s` / `OK` |

**最紧余量（与第 2 轮逐项一致，无漂移）**

| 类别 | 最紧项 | 实测 | 阈值 | 余量 |
|---|---|---|---|---|
| A 文本 | light 选中项副文 vs 选中底（`--text-muted` / `--accent-soft→--bg`） | 4.70:1 | ≥4.5 | +0.20 |
| B 非文本下界 | light 节点描边 vs 画布（`--node-border` / `--canvas`） | 3.28:1 | ≥3.0 | +0.28 |
| C 上限 | dark 装饰线 vs `--bg`（`--line-decor` `#263146` / `#0b1220`） | 1.44:1 | ≤1.5 | +0.06 |
| D ΔL\* | light 控件填充 vs 内嵌井（`--ctl-bg` / `--surface-2`） | 3.2 | ≥3.0 | +0.20 |

### 9.4 无残留与文档核验

| 检查 | 结果 |
|---|---|
| `web/`+`tests/` 源码 sha256（12 个文件）运行前后比对 | **0 差异**（`hashes-before.txt` vs `hashes-after.txt` 空 diff） |
| `git status --porcelain web tests` 运行前后 | 一致（`M web/app.js`、`M web/index.html`、`M web/style.css`、`?? tests/`、`?? web/tokens.css`、`?? web/ui.css`，与 coder 交付态相同） |
| 工作区 `web/*.css` 注入残留 grep（`ui-card, .ui-section` / `qa-junk` / `letter-spacing: .1em`） | **0 命中** |
| `docs/DESIGN.md §5.3` | ✔ 已含 O1 注记：「**逗号选择器按片段逐个判定**（2027-01-01，QA v2 第 2 轮 O1）…每个片段都必须被白名单放行，任一片段越界则整条声明计入 N1 越界」；✔ 同时含 O2 覆盖边界注记（N1 只扫 `web/ui.css`，`web/style.css` 不在扫描面） |
| `docs/IMPLEMENTATION_NOTES_v2.md:44`（O3） | ✔ 已改为「`docs/DESIGN_SYSTEM.md`（v1）**已标注废弃**（顶部横幅），以 `docs/DESIGN.md` 为准」；与 `docs/DESIGN_SYSTEM.md:1-3` 实际废弃横幅一致 |
| `tests/contrast_audit.py` 实现 ↔ §5.3 口径 | ✔ `check_noise_budget()` 按 `,` 拆分、逐片段查 `N1_WHITELIST`，任一片段越界即整条计入 `n1_violations`（并附 `selectors`/`reason`）；`n1_ok=False` 计入 `hard_fail` → exit 1（已由 9.1 三条用例实证） |

### 9.5 未验证 / 残余（沿用，不扩面）

1. O2 仍为已知边界：`web/style.css` 不在 N1 扫描面（已记注 §5.3，代码评审兜底）。
2. 未重跑 `node tests/uiux_runtime_check.mjs`（本轮只动审计脚本选择器判定与文档，运行时 UI 无改动，属 smoke 裁剪）。
3. 未做 full 回归、未重跑 42 项视觉探针、未测多浏览器。

### 9.6 结论

- **O1 CLOSED**：上轮可绕过的 `.ui-card, .ui-section{border-top:…}` 现稳定 **exit 1 + `FAIL kind="N1"`**（含多行 / 三片段变体）；正向豁免（`.ui-section` 顶线）仍 **exit 0**，`border-right` 与 `letter-spacing:.1em` 仍 **exit 1**；干净代码 exit 0、A–G 全 PASS、62 单测 OK；工作区零残留。
- **Verdict: PASS**（Blocker 0 / Major 0 / Minor 0，无新发现）。O2 作为已知覆盖边界保留登记，不阻断发布。
