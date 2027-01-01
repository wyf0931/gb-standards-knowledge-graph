# DESIGN.md — 组件风格规范 v2「色块优先 / Tonal Surfaces」

> **状态**：生效中，**取代 `docs/DESIGN_SYSTEM.md`（v1）**。v1 的「交互控件必须有 3:1 边框」红线**作废**（属过度合规，见研究 §0-3）。
> **证据**：`docs/research/2026-ui-component-philosophy.md`（一手产物：W3C 1.4.11 解读、Material 3 生成 tokens、Primer、Carbon、shadcn、Geist、Linear）。
> **落地文件**：`web/tokens.css`（附录 A.1）、`web/ui.css`（附录 A.2）、`web/style.css`、`web/index.html`、`web/app.js`。
> **硬约束**：原生 HTML/CSS/JS，零构建链；`/api/*` 不变；`tests/contrast_audit.py` 与 `tests/uiux_runtime_check.mjs` 为门禁。
> **契约（不得改名）**：`--node-*`、`--edge-*`、`--canvas`、`--canvas-2`、`--edge-label-fs`、`--node-label-fs`、`--selection-ring`、`--dock-clearance`、`--drawer-w`（`app.js` 运行时读取）。
> 本文所有对比度均为**预期值**（按 WCAG 2.1 相对亮度公式复算），以 `tests/contrast_audit.py` 实跑为准；脚本无法验证的项在 §5.4 单独列出。

---

## §1 风格声明

**名称**：**色块优先 · Tonal Surfaces**。层级用「色调阶 + 留白 + 尺寸」表达；线是例外，不是默认。

**一句话**：容器永远没有边框；控件只有一种边界（填充）；线只允许两种强度——要么看不见（≤1.5:1），要么承重（≥3:1），中间带是噪声。

### 1.1 五条原则

| # | 原则 | 含义 | 数值锚点 |
|---|---|---|---|
| P1 | **单重边界** | 每个控件只用一种边界机制：填充 **或** 线 **或** 阴影，三选一，不叠加 | 规则 R1 |
| P2 | **容器零边框** | 卡片、面板、浮层、分组一律不描边；层级只靠表面阶与间距（仅 `.ui-section` 顶部一条装饰分隔线） | 规则 R2；`ui.css` 中容器类 `border` 命中数 = 0 |
| P3 | **线只有两档** | 装饰线 ≤1.5:1；承重线 ≥3:1；禁止 1.5–3:1 的「中间带」 | 规则 R3 |
| P4 | **承重线白名单** | ≥3:1 只允许出现在四处：焦点环、状态形状（勾选/单选/开关）、画布图形、无标签图标控件（本项目无） | 规则 R4 |
| P5 | **一个区域一个强调块** | 每张卡片 / 顶栏 / 画布浮层内，`--accent` 实心块 ≤1；其余全部落在表面阶 | 强调预算 |

### 1.2 Do / Don't（杀死「边框套边框」）

**Do**
- 控件静止态 = `--ctl-bg` 填充；悬停 = `--ctl-bg-hover`；状态 = 色调变化（`--accent-soft` / `--ctl-active-bg`），不是加线。
- 层级差取小：表面阶相邻 ΔL\* 2–8；控件填充 vs 父表面 ΔL\* ≥3（可感知，不刺眼）。
- 分隔线只在分隔方向画一次（`.ui-divider` / `.ui-section` 顶部），不画在卡片四边。
- 阴影只给真正浮起的层：dock、tooltip、toast、hint、窄屏抽屉、分段激活片（`--shadow-1`）。
- 中文标签 `letter-spacing: 0`，不套用拉丁系大写眉标的 `+0.1em` 追踪。

**Don't**
- ❌ 给按钮 / 输入框 / 下拉 / 分段容器 / 胶囊 / 键帽加 `border`（v1 的全部 `--border-strong` 用法删除）。
- ❌ 在 `--surface-2` 内嵌井里放交互控件（填充会塌陷；唯一例外是 `.ui-kbd`，它反向取 `--surface`）。
- ❌ 用「填充 + 阴影」叠加表达普通控件（唯一豁免：分段激活片，见 §3.5）。
- ❌ 用 1.5–3:1 的线（既不是结构也不是暗示）。
- ❌ 在 `ui.css` / `style.css` 写 `#hex` / `rgba()`（颜色只在 `tokens.css`，派生一律 `color-mix()`）。
- ❌ 在 `tokens.css` 写 `color-mix()` / `oklch()`（`contrast_audit.py` 只解析 `#hex` / `rgba()`）。

### 1.3 噪声预算（可断言验收条款）

| 编号 | 断言 | 检查方式 |
|---|---|---|
| **N1** | 容器边框数 = 0（**硬门禁**，`tests/contrast_audit.py` G-N1，越界 → `FAIL kind="N1"` + 退出码 1） | `web/ui.css` 中 `border` / `border-{top,right,bottom,left}{,-width,-color,-style}` 除 `0` / `none` 外**只允许**落在显式选择器白名单内：① `.ui-section` 的 `border-top` / `border-top-{width,color,style}`（`border-top: 1px solid var(--line-decor)`，装饰分隔线，≤1.5:1）② `.ui-loading::before`（旋转指示环，图形对象，任意方向）③ `@media (forced-colors: active)` 块内任意 `border`。白名单**按选择器判定，不按值匹配**（写 `var(--line-decor)` 不自动豁免）。其余 `border: 0` / `none` 不计 |
| **N2** | 线只有两档 | `--line-decor` / `--line-inset` / `--scroll-thumb` ≤1.5:1；`--line-strong` / `--focus` / `--node-border` / `--selection-ring` ≥3:1；无中间带（脚本新增上限断言，§5） |
| **N3** | 承重线白名单 | `--line-strong` 在 `ui.css` 出现次数 = 0；`--focus` 只出现在 `:focus-visible` 规则；`--node-border` / `--selection-ring` 只由 `app.js` 读取 |
| **N4** | 单重边界 | 任一交互控件规则内，`border` / 非 `transparent` 的 `background` / `box-shadow` 三者最多命中一种（书面豁免：`.ui-segmented__item.active`） |
| **N5** | 强调块预算 | 每张 `.ui-card` 内 `--accent` 实心块 ≤1；顶栏 ≤1（仅 logo）；画布浮层 = 0；1440×900 全屏 ≤3 |
| **N6** | 表面阶单调 | light：`--surface`(100) > `--surface-2`(97.2) > `--ctl-bg`(93.9) > `--bg`(93.6)；dark 反向（5.5 < 9.3 < 13.1 < 16.4）；相邻 ΔL\* ∈ [2, 8] |
| **N7** | 阴影只给浮起层 | `--shadow-2` 只出现在 `.ui-dock` / `.ui-tooltip` / `.ui-toast` / `.ui-hint` / 窄屏 `.sidebar` / `.ui-tip::after`；`--shadow-1` 只出现在 `.ui-segmented__item.active` |
| **N8** | CJK 字距 = 0（**硬门禁**，G-N8） | `web/*.css` 的 `letter-spacing` 只允许 `0` / `0px` / `0em` / `0rem`，越界 → `FAIL kind="N8"` + 退出码 1；中文标签禁止 `text-transform: uppercase` |

> **注记（2027-01-01，依据 QA v2 独立复核 Minor ①）**：本表 N1/N8 为**可阻断门禁**（`tests/contrast_audit.py` G 项，计入 `hard_fail`）。此前 G 项为「信息项」且白名单按**值**匹配，把容器边框加回（即使写 `var(--line-decor)`）脚本仍 exit 0，与本条声明矛盾；现已升格为阻塞项，白名单改为**显式选择器列表**。执行口径以 §5.3 为准。

---

## §2 令牌表（light + dark，精确值）

### 2.1 表面阶与控件填充

| 令牌 | light | dark | 用途 | 预期对比度 |
|---|---|---|---|---|
| `--bg` | `#e9edf3` | `#0b1220` | 页面 / 侧栏底 | vs `--surface` 1.17 / 1.08 |
| `--surface` | `#ffffff` | `#111a2b` | 卡片、顶栏、浮层、激活片 | — |
| `--surface-2` | `#f5f7fa` | `#172234` | 静态内嵌井（`.ui-card--inset`、`.ui-callout`） | vs surface 1.07 / 1.09 |
| `--ctl-bg` | `#e9eef5` | `#1c2844` | **控件静止填充**（替代控件边框） | vs surface 1.17 / 1.19（ΔL\* 6.1 / 7.2） |
| `--ctl-bg-hover` | `#dfe6ef` | `#223050` | 控件悬停 / 按压填充 | vs `--ctl-bg` 1.08 / 1.12（ΔL\* 2.9 / 3.8） |
| `--ctl-bg-on-page` | `#ffffff` | `#1c2844` | 直接放在 `--bg` 上的控件（**保留未用**，v2 顶栏为 `--surface`） | vs `--bg` 1.17 / 1.28（ΔL\* 6.4 / 10.9） |
| `--ctl-active-bg` | `#ffffff` | `#233255` | 分段控件激活片 | vs `--ctl-bg` 1.17 / 1.15（ΔL\* 6.1 / 4.8） |
| `--canvas` | `#f8fafc` | `#14203a` | 图谱画布底（契约） | — |
| `--canvas-2` | `#e6edf5` | `#0e1729` | 画布径向渐变外圈（契约） | — |

> **修掉的 v1 bug**：`--surface-3`（light L\*92.8）比 `--bg`（93.6）更暗，悬停读作凹陷。v2 **删除 `--surface-3`**，悬停改用 `--ctl-bg-hover` / `--surface-2` 语义分开，阶序严格单调。

### 2.2 线（只有 3 种）

| 令牌 | light | dark | 预期对比度 | 合法用途 |
|---|---|---|---|---|
| `--line-decor`（原 `--border`） | `#dfe5ee` | `#263146` | vs surface 1.27 / 1.33；vs bg 1.08 / 1.44 | `.ui-divider`、`.ui-section` 顶线、表格行线（只画一次） |
| `--line-inset`（原 `--border-soft`） | `rgba(16,24,40,.10)` | `rgba(233,239,249,.12)` | vs surface 1.23 / 1.38 | 白/亮填充需要「边的暗示」时：分段激活片内描边、图例色块内描边 |
| `--line-strong`（原 `--border-strong`） | `#71829a` | `#6a7d9c` | vs surface 3.92 / 4.17；vs bg 3.33 / 4.48；vs `--ctl-bg` 3.36 / 3.50 | **仅**：状态形状（checkbox/radio/switch，v2 用原生控件故无消费者）、画布图形（另有 `--node-border`）。**v2 的 `ui.css` 中不得出现** |
| `--focus` | `#1c4fd6` | `#8ab4ff` | vs surface 6.69 / 8.33；vs bg 5.69 / 8.96；vs `--ctl-bg` 5.74 / 7.00；vs `--ctl-bg-hover` 5.32 / 6.26；vs canvas 6.39 / 7.75 | `:focus-visible` 2px 外环 |
| `--node-border` | `rgba(11,18,32,.48)` | `rgba(233,239,249,.42)` | 合成后 3.28 / 3.59 | 画布节点描边（**不改**） |
| `--selection-ring` | `#0b1220` | `#ffffff` | ≥3:1 | 画布选中环（**不改**） |
| `--scroll-thumb`（新） | `rgba(16,24,40,.16)` | `rgba(233,239,249,.13)` | vs surface 1.40 / 1.43 | 细滚动条滑块（装饰，≤1.5） |

### 2.3 文字

| 令牌 | light | dark | 说明 |
|---|---|---|---|
| `--text` | `#101828` | `#e9eff9` | 正文 |
| `--text-strong` | `#0b1220` | `#ffffff` | 标题 / 强调 / 激活文字 |
| `--text-muted` | `#4f6079`（v1 `#54657f`，略加深以过选中底） | `#a6b4c9` | 次要文字；vs surface 6.40 / 8.28；vs `--ctl-bg` 5.49 / 6.96；vs 选中底（surface）5.48 / 6.23 |
| `--text-subtle` | `#57687f` | `#93a3ba` | 占位符 / 最浅仍达 4.5:1；vs `--ctl-bg` 4.88 / 5.70 |
| `--text-inverse` | `#f8fafc` | `#071426` | 实心徽标上的反白 |

### 2.4 强调与语义

| 令牌 | light | dark | 说明 |
|---|---|---|---|
| `--accent` | `#1c4fd6` | `#6aa9ff` | 主强调（主按钮填充 / 眉标 / 链接） |
| `--accent-hover` | `#1740b4` | `#8bbdff` | 主按钮悬停 |
| `--accent-strong` | `#123a86` | `#a8cdff` | 主按钮按压 / 选中项文字 / 计数文字 |
| `--accent-contrast` | `#ffffff` | `#071426` | 实心强调上的文字 |
| `--accent-soft` | `rgba(28,79,214,.10)`（v1 .08） | `rgba(106,169,255,.16)`（v1 .14） | 选中项 / 计数胶囊淡底 |
| `--accent-soft-hover`（新） | `rgba(28,79,214,.14)` | `rgba(106,169,255,.22)` | 选中项悬停 |
| `--accent-ring` | `rgba(28,79,214,.22)` | `rgba(106,169,255,.30)` | `::selection` / 加载指示环底 |
| `--success` / `-soft` | `#047857` / `rgba(4,120,87,.10)` | `#3ddc97` / `rgba(61,220,151,.12)` | 语义（不变） |
| `--warn` / `-soft` | `#b45309` / `rgba(180,83,9,.10)` | `#f0b03f` / `rgba(240,176,63,.12)` | 语义（不变） |
| `--danger` / `-soft` | `#b3261e` / `rgba(179,38,30,.10)` | `#ff8a80` / `rgba(255,138,128,.14)` | 语义（danger-soft v1 .12 → .14） |

### 2.5 阴影（只给浮起层）

| 令牌 | light | dark | 消费者 |
|---|---|---|---|
| `--shadow-1` | `0 1px 2px rgba(16,24,40,.10), 0 1px 1px rgba(16,24,40,.04)` | `0 1px 2px rgba(0,0,0,.45), 0 1px 1px rgba(0,0,0,.25)` | **仅** `.ui-segmented__item.active` |
| `--shadow-2` | `0 8px 24px rgba(16,24,40,.12), 0 2px 6px rgba(16,24,40,.06)` | `0 10px 28px rgba(0,0,0,.55), 0 2px 8px rgba(0,0,0,.40)` | `.ui-dock`、`.ui-tooltip`、`.ui-toast`、`.ui-hint`、`.ui-tip::after`、窄屏 `.sidebar` |
| ~~`--shadow-topbar`~~ | **删除** | — | 顶栏改为纯色块（`--surface`），无阴影 |

### 2.6 圆角 / 动效 / 字号 / 控件尺寸

| 令牌 | v2 值 | 用途 |
|---|---|---|
| `--r-xs`（新） | `4px` | `.ui-kbd`、图例色块 |
| `--r-sm` | `8px` | 输入框、下拉、列表项、分段项、行、小按钮、骨架 |
| `--r-md` | `12px` | 按钮、分段容器、toast、tooltip、内嵌块、callout |
| `--r-lg` | `16px` | 卡片、dock、抽屉 |
| `--r-pill` | `999px` | 胶囊、计数、hint、圆点 |
| `--dur-fast`（新） | `120ms` | hover / 按压 |
| `--dur` | `180ms` | 状态切换 |
| `--dur-panel`（新） | `240ms` | 抽屉、toast、tooltip 出现 |
| `--ease` | `cubic-bezier(0.2, 0, 0, 1)`（v1 `.2,.7,.3,1`） | 全站唯一缓动（M3 emphasized） |
| `--ctl-h`（新） | `34px` | 默认控件高 |
| `--ctl-h-sm`（新） | `28px` | `.ui-btn--sm` |
| `--fs-display/title/body/sm/xs/2xs` | `17 / 15 / 13.5 / 12.5 / 12 / 11`（v1 xs 11.5、2xs 10.5） | 只抬地板两档；`--fs-2xs` 下限 11px |
| `--lh-body` | `1.55` | 正文行高 |
| `--lh-tight`（新） | `1.2` | 控件标签行高 |

**CJK 排版**：所有中文元素 `letter-spacing: 0`；删除 `.ui-card__title` / `__eyebrow` / `.ui-card h3` / `.dock-label` 的 `0.1em` 追踪与 `text-transform: uppercase`；删除 `h1` 的 `-0.02em`、`h1,h2,h3` 的 `-0.01em`。`--fs-2xs` 只用于拉丁/数字/短中文标签，正文最小 `--fs-sm`。

### 2.7 令牌增删改（契约）

| 类别 | 令牌 | 处置 |
|---|---|---|
| **保留（契约）** | `--node-*`、`--edge-*`、`--canvas`、`--canvas-2`、`--selection-ring`、`--edge-label-fs`、`--node-label-fs`、`--dock-clearance`、`--drawer-w`、`--sp-*`、`--fs-*`、`--r-sm/md/lg/pill`、`--dur`、`--ease`、`--accent*`、`--success*`、`--warn*`、`--danger*`、`--text*`、`--focus`、`--bg`、`--surface`、`--surface-2`、`--ctl-bg`、`--ctl-bg-hover`、`--shadow-1`、`--shadow-2` | 名字不变（部分值变，见 §2.1–2.5） |
| **改名** | `--border` → `--line-decor`；`--border-strong` → `--line-strong`；`--border-soft` → `--line-inset` | 迫使每处用法重新过审（旧名会诱导「边框」思维） |
| **删除** | `--surface-3` | 悬停 → `--ctl-bg-hover`；骨架 → `--ctl-bg` |
| **删除** | `--shadow-topbar` | 顶栏无阴影（`none`） |
| **新增** | `--ctl-bg-on-page`、`--ctl-active-bg`、`--accent-soft-hover`、`--scroll-thumb`、`--line-decor/inset/strong`、`--r-xs`、`--dur-fast`、`--dur-panel`、`--ctl-h`、`--ctl-h-sm`、`--lh-body`、`--lh-tight` | light + dark 成对 |

---

## §3 组件规范

### 3.0 通用状态矩阵（所有交互控件共用）

| 状态 | 填充 | 文字 | 线 / 影 | 其它 |
|---|---|---|---|---|
| rest | `--ctl-bg` | `--text` | 无 | — |
| hover | `--ctl-bg-hover` | `--text-strong` | 无 | 过渡 `--dur-fast` |
| pressed | `--ctl-bg-hover` | `--text-strong` | 无 | **不做 `translateY`**（密集界面防抖动） |
| selected | `--accent-soft`（列表）或 `--ctl-active-bg`（分段） | `--accent-strong` / `--text-strong` | 见各组件 | — |
| focus-visible | 不变 | 不变 | `outline: 2px solid var(--focus); outline-offset: 2px` | 外环落在父表面上，必须 ≥3:1（已验） |
| disabled | 不变 | 不变 | 无 | `opacity: .45; cursor: not-allowed`（WCAG 1.4.3 / 1.4.11 对 inactive 控件豁免） |
| loading | 不变 | 不变 | 无 | `aria-busy="true"` + `cursor: progress` |

**焦点环统一选择器**：
`:where(.ui-btn, .ui-field, .ui-select, .ui-chip, .ui-list-item, .ui-segmented__item, .ui-row--hover, .ui-row input[type="checkbox"]):focus-visible` → `outline: 2px solid var(--focus); outline-offset: 2px;`
（`.ui-list-item:focus-visible` 例外：`outline-offset: -2px`，环画在项内；`.canvas-wrap:focus-visible` 在 `style.css`：`outline-offset: -4px`。）

**1.4.11 口径（写进代码注释）**：W3C 明确「若控件有可见内容（文字或图标），不需要边界，也不受非文本对比度约束；焦点指示器仍然必需」。因此按钮/输入/下拉/分段/胶囊的**可辨识性由文字、图标、占位符 + 填充 ΔL\* + 焦点环**承担；填充与父表面 ΔL\* 是**非规范性**的可感知性建议（§5.3 断言 ≥3），不是 3:1 边界。

---

### 3.1 按钮 `.ui-btn`

| 变体 | 填充 | 文字 | 圆角 / 高 | hover | active | 备注 |
|---|---|---|---|---|---|---|
| 默认（secondary） | `--ctl-bg` | `--text` | `--r-md` / `--ctl-h`(34) | `--ctl-bg-hover` + `--text-strong` | `--ctl-bg-hover` | 无 border、无 shadow；`--btn-bg` / `--btn-fg` 保留，**删除 `--btn-bd`** |
| `--primary` | `--accent` | `--accent-contrast` | 同上 | `--accent-hover` | `--accent-strong` | weight 650；**每张卡片 ≤1 个** |
| `--ghost` | `transparent` | `--text-muted` | 同上 | `--ctl-bg` + `--text-strong` | `--ctl-bg-hover` | 永远无边框（v1 的 1px 边框删除） |
| `--icon` | `--ctl-bg` | `--text-muted`（图标） | `--r-md` / 34×34 | `--ctl-bg-hover` + `--text-strong` | 同 hover | v1 悬停变 `--accent` 的规则删除（省强调预算） |
| `--sm` | 同父变体 | 同父变体 | `--r-sm` / `--ctl-h-sm`(28) | — | — | `--fs-xs`；padding `0 var(--sp-2)` |
| `[aria-expanded="true"]` | `--accent` | `--accent-contrast` | — | `--accent-hover` | `--accent-strong` | 抽屉开关展开态 = 主按钮语义 |

- focus-visible：2px `--focus` / offset 2px；disabled：见 §3.0。
- 对比度（预期）：`--text` on `--ctl-bg` 15.22 / 12.66；`--text-strong` on `--ctl-bg-hover` 14.12 / 11.32；`--accent-contrast` on `--accent` 6.69 / 7.68。
- 可辨识边界：填充 ΔL\* 6.1 / 7.2 vs `--surface`；无需 3:1 线。

### 3.2 气泡 `.ui-tip`
`::after` 填充 `--surface`、`--shadow-2`、`--r-sm`、`--fs-xs`、`--text`、`--fs-xs`；仅 `:hover` / `:focus-visible` 出现；`--dur-panel`。悬浮在顶栏（`--surface`）上，靠阴影分层——属合法浮起层。

### 3.3 卡片 `.ui-card`
| 变体 | 填充 | 圆角 | 阴影 | 边框 |
|---|---|---|---|---|
| 默认 | `--surface` | `--r-lg` | **无** | **无** |
| `--flat` | 同默认 | — | — | 保留类名（v2 为 no-op 别名，防旧 HTML 失效） |
| `--inset` | `--surface-2` | `--r-md` | 无 | 无 |
| `--flush` | 同默认 | — | — | padding 0 |

- `__title`：`--fs-xs`、weight 650、`--text-muted`、`letter-spacing: 0`、无 `uppercase`。
- `__eyebrow`：`--fs-2xs`、weight 650、`--accent`、`letter-spacing: 0`、无 `uppercase`。
- `h2`：`--fs-title`、`--text-strong`；`h3`：同 `__title`。
- 卡片与 `--bg` 的对比 1.17 / 1.08（ΔL\* 6.4 / 3.8）——层级由色块承担，阴影删除。

### 3.4 表单域 `.ui-field` / `.ui-select`
- 填充 `--ctl-bg`；文字 `--text`；`--r-sm`；**无 border**；padding `8px 10px`；`--fs-sm`。
- hover：`--ctl-bg-hover`；focus-visible：2px `--focus` / offset 2px（**不再改 border-color**）；placeholder `--text-subtle`、`opacity: 1`；disabled `opacity: .55`。
- `.ui-select`：自绘 caret 用 `currentColor`（不变），背景 `--ctl-bg`，hover 同步 `--ctl-bg-hover`。
- 可辨识性：输入框有 placeholder / 已输入文字 / `aria-label` + 填充 ΔL\* 6.1 vs 卡片（1.4.11 不要求边界）。
- 预期对比：`--text` on `--ctl-bg` 15.22 / 12.66；`--text-subtle`（占位符）4.88 / 5.70；`--text-muted` on `--ctl-bg-hover` 5.09 / 6.22。

### 3.5 分段控件 `.ui-segmented`
| 元素 | rest | hover（非选中） | selected | disabled |
|---|---|---|---|---|
| 容器 | 填充 `--ctl-bg`、`--r-md`、padding 2px、gap 2px、**无 border** | — | — | — |
| 项 `.ui-segmented__item` | 透明 / `--text-muted` / `--fs-xs` / weight 500 / `--r-sm` / padding 5px 10px | 填充 `--ctl-bg-hover` / `--text-strong` | 填充 `--ctl-active-bg` / `--text-strong` / weight 650 / `box-shadow: inset 0 0 0 1px var(--line-inset), var(--shadow-1)` | `opacity: .45` |
| `__count` | `--text-muted` / `--fs-2xs` / tabular-nums | — | 同左 | — |

- **书面豁免（N4 唯一例外）**：激活片 = 填充 + 内描边 + 阴影；它表达「抬起的拇指」，内描边是填充的边（`--line-inset` ≤1.5:1，装饰级），不构成第二条边界。
- focus-visible：2px `--focus` / offset 2px（落在轨道 `--ctl-bg` 上，5.74 / 7.00 ≥3）。
- `--full`：`display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0,1fr); width: 100%`。
- 对比度（预期）：激活文字 `--text-strong` on `--ctl-active-bg` 18.72 / 12.66；静止文字 `--text-muted` on `--ctl-bg` 5.49 / 6.96。

### 3.6 胶囊 `.ui-chip`
| 变体 | 填充 | 文字 | 圆角 / 字号 | hover |
|---|---|---|---|---|
| 静态 `.ui-chip` | `--ctl-bg` | `--text`（`b` 为 `--text-strong`） | pill / `--fs-2xs` | 无（不可点） |
| 可点 `button.ui-chip`、`.ui-chip--action` | `--ctl-bg` | `--text` | pill / `--fs-xs` | `--ctl-bg-hover` + `--text-strong` |

- **无 border**（v1 的 `--border` / `--border-strong` 删除）；focus-visible 同 §3.0。
- 语义标签（类型色）用 `.ui-badge`，不用 `.ui-chip` 染色。

### 3.7 徽标 / 计数 / 圆点 / 键帽 / 分隔线
| 组件 | 规范 |
|---|---|
| `.ui-badge` | 实心 `--c` 填充、`--text-inverse` 文字、pill、`--fs-2xs`、weight 650、**`letter-spacing: 0`**（v1 `0.02em` 删除） |
| `.ui-count` | `--accent-soft` 填充、`--accent-strong` 文字、pill、`--fs-2xs`、tabular-nums；无边框 |
| `.ui-dot` | 8px 圆、`--c`；无边框 |
| `.ui-kbd` | 填充 `--surface`、`--r-xs`(4px)、`--fs-2xs`、mono、padding `1px 6px`、min-width 20px、**无 border**（v1 的 1px `--border-strong` 与字面 6px 圆角删除）；**只允许放在 `--surface-2`（`.ui-callout`）上** |
| `.ui-divider` | 高 1px、`--line-decor`、margin `--sp-2 0` |

### 3.8 列表 `.ui-list` / `.ui-list-item`
| 状态 | 填充 | 文字 | 线 / 影 |
|---|---|---|---|
| rest | `transparent` | 标签 `--text-strong`（`--fs-sm`，550）/ 副文 `--text-muted`（`--fs-2xs`） | 无 |
| hover | `--ctl-bg` | 同上 | 无 |
| focus-visible | `--ctl-bg` | 同上 | `outline: 2px solid var(--focus); outline-offset: -2px` |
| selected（`.is-active` / `[aria-selected="true"]`） | `--accent-soft` | 标签 `--accent-strong`；副文 `--text-muted` | **无 border**（v1 `--border-strong` 删除） |
| selected + hover | `--accent-soft-hover` | 同上 | 无 |

- 圆角 `--r-sm`、padding `7px 9px`；`.ui-list` gap 2px。
- 预期对比：`--accent-strong` on accent-soft/surface 9.11 / 8.01；`--text-muted` on accent-soft/surface 5.48 / 6.23；`--text-muted` on accent-soft/bg 4.70 / 6.84。

### 3.9 行 `.ui-row`
- rest 透明、`--r-sm`、padding `5px 7px`、无边框；`.ui-row--hover:hover` 填充 `--ctl-bg`。
- `input[type="checkbox"]`：`accent-color: var(--accent)`；`focus-visible` 2px `--focus` / offset 2px。未勾选框的 3:1 边界由 UA 绘制（Windows/macOS 均满足）；若将来自绘，必须用 `--line-strong` + 1.5px（抗锯齿补偿）。

### 3.10 状态：空态 / 骨架 / 加载 / 致命错误
| 组件 | 规范 |
|---|---|
| `.ui-empty` | 无填充；`--text-muted`、`--fs-xs`；`b` 为 `--text-strong` |
| `.ui-skeleton` | `--r-sm`；渐变 `--surface-2 → --ctl-bg → --surface-2`（v1 用 `--surface-3`）；`ui-shimmer` 动画，reduced-motion 关闭 |
| `.ui-loading` | 覆盖层 `color-mix(in srgb, var(--canvas) 74%, transparent)` + `backdrop-filter: blur(3px)`；文字 `--accent`（on canvas 6.39 / 6.73）；`::before` 15px 旋转环：2px `--accent-ring` 底 + `--accent` 顶弧（**N1 白名单**） |
| `.ui-fatal` | 无填充、无边框；`--danger` 文字居中（on canvas 6.25 / 7.09） |

### 3.11 浮层：toast / tooltip / scrim / dock / hint
| 组件 | 填充 | 圆角 | 阴影 | 文字 |
|---|---|---|---|---|
| `.ui-toast` | `--surface` | `--r-md` | `--shadow-2` | `--text`；`.error` / `--error`：填充 `--danger-soft`、文字 `--danger`、weight 550（on canvas 5.31 / 5.62） |
| `.ui-tooltip` | `--surface` | `--r-md` | `--shadow-2` | `__label` `--text-strong`；`__sub` `--text-muted` / `--fs-xs` |
| `.ui-scrim` | `color-mix(in srgb, var(--text-strong) 40%, transparent)` | — | — | — |
| `.ui-dock` | `--surface` | `--r-lg` | `--shadow-2` | 内含 `.ui-segmented`（`--ctl-bg` 轨道）与 `.dock-label` |
| `.ui-hint` | `--surface` | pill | `--shadow-2` | `--text-muted` / `--fs-xs`；`pointer-events: none` |

- 浮层与画布的对比：`--surface` vs `--canvas` 仅 1.03——**必须**有 `--shadow-2`（这是阴影唯一合法的用途：浮起层）。
- `.dock-label`：`--fs-2xs`、weight 650、`--text-muted`、**`letter-spacing: 0`、无 `uppercase`**。

### 3.12 详情区：属性表 / 动作 / 分区 / callout / 说明 / 关系头
| 类 | 规范 |
|---|---|
| `.ui-props` | 96px + 1fr 栅格，gap `5px 10px`，`--fs-sm`；`__key` `--text-muted` / `--fs-xs`；`__val` `--text-strong` |
| `.ui-actions` | flex wrap，gap `--sp-1`；按钮 `flex: 1; min-width: 110px` |
| `.ui-section` | `border-top: 1px solid var(--line-decor)`（**只画一次**，装饰级）；`:first-of-type` 去线 |
| `.ui-relations__head` | `--fs-sm`、550、`--text-strong` |
| `.ui-note` | `--text-muted` / `--fs-2xs` |
| `.ui-callout` | 填充 `--surface-2`、`--r-md`、`--text-muted`、`--fs-xs`；`b` 为 `--text-strong`；**内含 `.ui-kbd` 反向取 `--surface`**；不得放交互控件 |

### 3.13 顶栏统计 `.ui-stat`（新，取代 `.ui-chip.stat-pill`）
- 结构：`<span class="ui-stat"><b>1,971</b>标准</span>`。
- 无填充、无边框、无圆角：`b` 为 `--text-strong` / `--fs-sm` / 650 / tabular-nums；标签 `--text-muted` / `--fs-2xs`；`display: inline-flex; align-items: baseline; gap: var(--sp-1)`。
- 容器 `.stats`：`gap: var(--sp-3)`（12px）、`min-height: 36px`（与主题按钮同高）。
- 预期对比：`--text-strong` on `--surface` 18.72 / 17.41；`--text-muted` on `--surface` 6.40 / 8.28。
- 理由：顶栏原本 5 个带边框胶囊 = 5 条 3:1 线 + 1 个带边框分段容器；改为纯数据读数后顶栏只剩 1 个强调块（logo）。

### 3.14 数据集切换 / 快捷入口 / 图例（外壳层）
| 元素 | 规范 |
|---|---|
| `#datasetTabs`（`nav.ui-segmented`） | 用 §3.5 分段规范；激活项 `.active`（`aria-pressed` 可省略，由 `.active` 承担） |
| 快捷入口 `#quickLinks` | `button.ui-chip.ui-chip--action`（§3.6）；圆点用 `.ui-dot` |
| 图例 `.legend-swatch` | 12×12、`--r-xs`(4px)、`box-shadow: inset 0 0 0 1px var(--line-inset)`（原 `--border-soft`）；六边形/菱形无内描边 |
| 图例边样例 `.legend-line` | 18×3px 色条，`--r-xs` |
| 主题切换 `#themeToggle` | `.ui-btn.ui-btn--icon`，36×36（`style.css` 固定），填充 `--ctl-bg` |
| 品牌 `.logo` | 渐变 `--accent → --accent-strong`（品牌标记，允许；顶栏唯一强调块） |

---

## §4 无障碍与韧性

### 4.1 焦点
- 所有可交互元素：`:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px }`；`outline` 不参与布局，不加 `box-shadow` 环。
- 2px 外环 ≥ 2 CSS px 周长（WCAG 2.2 2.4.13 AAA 口径），对控件填充与父表面均 ≥3:1（§2.2 预期值）。
- 焦点环在以下四种背景上都必须 ≥3:1：`--surface`、`--bg`、`--ctl-bg`（分段轨道）、`--canvas`；`--focus` 在 light/dark 下分别 6.69/5.69/5.74/6.39 与 8.33/8.96/7.00/7.75。
- 抽屉开关、跳过链接（`.skip-link:focus`）、画布（`.canvas-wrap:focus-visible`，offset -4px）沿用同一令牌。

### 4.2 状态形状与画布
- checkbox / radio / switch：原生控件 + `accent-color: var(--accent)`；UA 绘制 3:1 边界，不受去边框影响。**禁止**用 `opacity` 或淡色底替代勾选形状。
- 画布节点 / 边 / 选中环：`--node-border`、`--selection-ring` 不变（图形对象条款）。
- 无标签图标控件：本项目不存在（所有图标按钮都有 `aria-label` 与可见图标）。

### 4.3 `@media (forced-colors: active)` 兜底（必须存在，放在 `ui.css` 末尾）

```css
@media (forced-colors: active) {
  /* 无边框控件在高对比模式下恢复系统边界 */
  :where(.ui-btn, .ui-field, .ui-select, .ui-segmented, .ui-chip, .ui-kbd,
         .ui-card--inset, .ui-callout, .ui-toast, .ui-tooltip, .ui-dock, .ui-hint,
         .ui-badge, .ui-count, .ui-tip::after) {
    border: 1px solid CanvasText;
  }
  /* 选中 / 强调用系统高亮，且加粗边界（2px）以免与普通控件混淆 */
  :where(.ui-btn--primary, .ui-btn[aria-expanded="true"], .ui-segmented__item.active,
         .ui-segmented__item[aria-pressed="true"], .ui-list-item.is-active,
         .ui-list-item[aria-selected="true"]) {
    background: Highlight;
    color: HighlightText;
    border: 2px solid Highlight;
  }
  .ui-btn--primary, .ui-btn[aria-expanded="true"] { forced-color-adjust: none; }
  .ui-field::placeholder, .ui-btn:disabled { color: GrayText; }
  :where(.ui-btn, .ui-field, .ui-select, .ui-chip, .ui-list-item, .ui-segmented__item):focus-visible {
    outline: 2px solid Highlight;
    outline-offset: 2px;
  }
  /* 图谱类型色是数据，不是装饰：保留 */
  :where(.ui-dot, .legend-swatch, .legend-line) { forced-color-adjust: none; }
}
```

### 4.4 `prefers-reduced-motion`
- 覆盖清单（`transition-duration: .01ms !important; animation-duration: .01ms !important; animation-iteration-count: 1 !important`）：`.ui-btn`、`.ui-field`、`.ui-select`、`.ui-chip`、`.ui-list-item`、`.ui-segmented__item`、`.ui-toast`、`.ui-tooltip`、`.ui-tip::after`、`.ui-skeleton`、`.ui-loading::before`、`.sidebar`（抽屉位移，`style.css`）。
- 过渡只用 `background-color` / `color` / `opacity` / `transform`，不引入新动画。

### 4.5 390px 窄屏
- 断点不变（1240 / 1000 / 900）：≤900px 顶栏两行（品牌 + 右侧组 / 数据集分段整行 `overflow-x: auto`）；`.stats` 隐藏；左右栏变抽屉（`--shadow-2`）；`--dock-clearance: 88px`；`.canvas-dock` 列向。
- v2 新增约束：分段控件在窄屏保持单行不换行（`white-space: nowrap`，`overflow-x: auto` 由 `.dataset-tabs` 承担）；`.ui-stat` 隐藏后不影响顶栏高度（`.stats` 仍占 `min-height: 36px` 的空位——若 `display:none` 则无影响）。
- 触控目标：`.ui-btn--sm` 28px 高仅用于桌面；窄屏抽屉按钮保持 `min-height: 36px`（`style.css` 既有规则）。

---

## §5 门禁变更（`tests/contrast_audit.py`）

### 5.1 必须新增 / 改写的断言

**A. 文本 ≥4.5:1（改写 v1 的输入框背景引用）**

| 场景 | fg | bg | overlay |
|---|---|---|---|
| 正文 vs 页面底 / 面板 / 内嵌井 / 控件填充 / 控件悬停 | `--text` | `--bg` / `--surface` / `--surface-2` / `--ctl-bg` / `--ctl-bg-hover` | — |
| 次要文字 vs 页面底 / 面板 / 内嵌井 / 控件填充 / 控件悬停 | `--text-muted` | 同上 | — |
| 弱文字 vs 面板 / 页面底 / 控件填充（占位符） | `--text-subtle` | `--surface` / `--bg` / `--ctl-bg` | — |
| 主按钮文字 vs 主按钮底 / 悬停 / 按压 | `--text-inverse` | `--accent` / `--accent-hover` / `--accent-strong` | — |
| 强调色 vs 面板 / 页面底 / 画布 / 控件填充 | `--accent` | 对应 | — |
| 选中项文字 vs 选中底（面板 / 页面底） | `--accent-strong` | `--surface` / `--bg` | `--accent-soft` |
| 选中项悬停文字 vs 选中悬停底（面板） | `--accent-strong` | `--surface` | `--accent-soft-hover` |
| 选中项副文 vs 选中底（面板 / 页面底） | `--text-muted` | `--surface` / `--bg` | `--accent-soft` |
| 分段激活文字 vs 激活片 | `--text-strong` | `--ctl-active-bg` | — |
| 语义色 vs 面板 | `--success` / `--warn` / `--danger` | `--surface` | — |
| 危险色 vs 画布（致命覆盖层） | `--danger` | `--canvas` | — |
| 错误 toast（画布 / 面板） | `--danger` | `--canvas` / `--surface` | `--danger-soft` |
| 节点标签 / 边标签 / 加载文字 vs 画布 | `--node-label` / `--edge-label` / `--accent` | `--canvas` | — |
| 类型徽标 ×5 | `--text-inverse` | `--node-standard/organization/draft-unit/person/ics` | — |

**B. 非文本下界 ≥3.0:1**

| 场景 | fg | bg |
|---|---|---|
| 焦点环 vs 面板 / 页面底 / 控件填充 / 控件悬停 / 画布 | `--focus` | `--surface` / `--bg` / `--ctl-bg` / `--ctl-bg-hover` / `--canvas` |
| 主按钮填充 vs 面板 / 页面底 | `--accent` | `--surface` / `--bg` |
| 选中环 vs 画布 | `--selection-ring` | `--canvas` |
| 节点描边 vs 画布 | `--node-border` | `--canvas` |
| 状态形状线（保留）vs 面板 / 页面底 / 控件填充 / 内嵌井 | `--line-strong` | 四种表面 |

**C. 新增「上限」断言：非承重线 ≤1.5:1**（本次护栏，v1 没有）

| 场景 | fg | bg |
|---|---|---|
| 装饰线 | `--line-decor` | `--surface` / `--surface-2` / `--ctl-bg` / `--bg` |
| 内描边 | `--line-inset` | `--surface` / `--surface-2` / `--ctl-bg` / `--ctl-active-bg` |
| 滚动条滑块 | `--scroll-thumb` | `--surface` / `--bg` |

实现：`pairs_for()` 增加 `kind="upper"` 与阈值 `1.5`，`status = "PASS" if ratio <= thr else "FAIL"`；半透明前景按现有 `composite()` 合成后计算。

**D. 新增「可感知性」断言（非规范性，ΔL\*）**

| 对 | 阈值（ΔL\*） | 预期 light / dark |
|---|---|---|
| `--ctl-bg` vs `--surface` | ≥4 | 6.1 / 7.2 |
| `--ctl-bg` vs `--surface-2` | ≥3 | 3.2 / 3.3 |
| `--ctl-bg-hover` vs `--ctl-bg` | ≥2.5 | 2.9 / 3.8 |
| `--ctl-active-bg` vs `--ctl-bg` | ≥4 | 6.1 / 4.8 |
| `--ctl-bg-on-page` vs `--bg` | ≥4 | 6.4 / 10.9 |
| `--surface-2` vs `--surface` | ≥2 | 2.8 / 3.8 |
| `--surface` vs `--bg` | ≥3 | 6.4 / 3.8 |

实现：加 `lstar(rgb)`（CIE L\*，sRGB → XYZ → Y → L\*），`kind="delta"`，失败退出码 1。

**E. 新增「兜底块存在」断言**
- 读取 `web/ui.css`，断言存在 `@media (forced-colors: active)` 且块内含 `border: 1px solid CanvasText`，并包含选择器白名单：`.ui-btn`、`.ui-field`、`.ui-select`、`.ui-segmented`、`.ui-chip`、`.ui-kbd`、`.ui-dock`、`.ui-tooltip`、`.ui-toast`、`.ui-hint`、`.ui-badge`、`.ui-list-item.is-active`、`.ui-segmented__item.active`。缺失即 FAIL。

**F. 解析器约束**
- `tokens.css` 只允许 `#hex` / `rgba()`（现有 `parse_color` 不支持 `color-mix()` / `oklch()`）；新增颜色若写成别的格式，脚本必须报错而不是静默跳过。
- 报错形式（**结构化，不抛 Traceback**）：输出 `FAIL kind="format"` 行（`tokens.css` 侧：token 名 + 值 + 原因；审计表侧：该行 `status=FAIL`、类别=`格式错误`），并入「未通过清单」，退出码 1。统计阶段（`palette_stats`）必须跳过不可解析令牌，不得以未捕获异常中断。

> **注记（2027-01-01，依据 QA v2 独立复核 Minor ②）**：`--ctl-bg: color-mix(...)` 曾以 `ValueError` Traceback 退出（诊断信息退化）；现已改为 `kind="format"` FAIL 行 + 退出码 1，无 Traceback。

### 5.2 作废的 v1 条目（**不要为了过旧测试保留噪声**）

| v1 条目 | 处置 | 原因 |
|---|---|---|
| 组件边框 vs 页面底（`--border-strong` / `--bg`） | **删除** | 控件不再有边框；`--line-strong` 改为「状态形状线」保留项 |
| 组件边框 vs 面板（`--border-strong` / `--surface`） | **删除** | 同上 |
| 输入框边框 vs 输入框底（`--border-strong` / `--surface-2`） | **删除** | 输入框改为 `--ctl-bg` 填充 |
| 输入框边框 vs 面板（`--border-strong` / `--surface`） | **删除** | 同上 |
| 正文 vs 输入框（`--text` / `--surface-2`） | **改为** `--text` / `--ctl-bg` | 输入框底色变了 |
| 次要文字 vs 输入框/标签（`--text-muted` / `--surface-2`） | **改为** `--text-muted` / `--ctl-bg`（另保留 `--surface-2` 井） | 同上 |
| 占位符 vs 输入框底（`--text-subtle` / `--surface-2`） | **改为** `--text-subtle` / `--ctl-bg` | 同上 |
| 装饰分隔线 vs 面板（`--border` / `--surface`，信息项） | **改为** `--line-decor` 且**升格为上限门禁**（≤1.5） | 装饰线从「不计门禁」变为「必须足够淡」 |
| `palette_stats` 的 `--surface-3` | 保留（已有 `if t in tokens` 保护），但 bg 令牌清单删去该项 | 令牌已删除 |

### 5.3 其他门禁
- `grep -nE "#[0-9a-fA-F]{3,6}|rgba?\(" web/ui.css web/style.css` 仍须 0 命中。
- `node tests/uiux_runtime_check.mjs` 不变（顶栏单行/两行、390 无溢出、拖拽坐标、主题切换）；顶栏统计改为 `.ui-stat` 后 `TOPBAR_PROBE` 的 `.stats` 选择器仍然有效。
- **噪声预算门禁（硬门禁，非可选）**：`tests/contrast_audit.py` 的 G 项已由「信息项」升格为阻塞项（计入 `hard_fail`，与 §1.3 N1/N8 一致）：
  - **G-N1 容器边框数 = 0**：实现为**选择器级白名单**——仅豁免 ① `.ui-section` 的 `border-top` / `border-top-{width,color,style}`（装饰分隔线，`--line-decor` ≤1.5:1）② `.ui-loading::before`（旋转指示环，图形对象）③ `@media (forced-colors: active)` 块内任意 `border`。白名单外任何非 `0` 的 `border` / 方向 / 子属性 → 输出 `FAIL kind="N1"` 行（行号 + 选择器 + 声明）并以退出码 1 结束。
  - **G-N8 字距 = 0**：`web/*.css` 的 `letter-spacing` 只允许 `0` / `0px` / `0em` / `0rem`；越界 → `FAIL kind="N8"` + 退出码 1。
  - 白名单**按选择器判定，不按值匹配**：给 `.ui-card` 等容器加回 `border: 1px solid var(--line-decor)` 必须 FAIL（旧实现在 `tests/contrast_audit.py:459` 按 `"var(--line-decor)" in value` 放行，已删除）。
  - **逗号选择器按片段逐个判定**（2027-01-01，QA v2 第 2 轮 O1）：`A, B { … }` 按 `,` 拆分后**每个片段**都必须被白名单放行，任一片段越界则整条声明计入 N1 越界（例如 `.ui-card, .ui-section{border-top:…}` 必须 FAIL，不允许借白名单片段掩护容器）。

> **注记（2027-01-01，依据 QA v2 独立复核 Minor ①）**：本条原写「新增建议断言（可选，非阻塞）」，与 §1.3「可断言验收条款」自相矛盾。按 §1.3 为准：N1/N8 均升格为硬门禁，N1 白名单由「按值匹配」改为「显式选择器列表」。

> **已知覆盖边界（2027-01-01，QA v2 第 2 轮 O2，只记不扩）**：N1 的扫描范围是 `web/ui.css`；`web/style.css`（外壳层）**不在扫描范围内**，属与 §1.3/本条口径一致的已知边界，由代码评审兜底（`style.css:198` 的滚动条留白 `border: 2px solid transparent` 若纳入会被误判，暂不扩面）。

### 5.4 脚本无法验证的项（诚实声明）
| 项 | 原因 | 替代验证 |
|---|---|---|
| 分段激活片的内描边 + 阴影是否「看起来像一个拇指」 | 合成阴影不可度量 | 人工走查 + 截图（`docs/audit/uiux7-*`） |
| `--shadow-2` 浮层在 `--canvas` 上的可分离性 | 阴影不是对比度 | 截图人工确认 |
| 原生 checkbox 未勾选边界的 3:1 | UA 绘制，无令牌 | 各平台截图抽查 |
| forced-colors 实际渲染 | 无头浏览器不模拟 | 代码存在性断言（5.1-E）+ 人工走查 |
| `color-mix()` 派生值（加载遮罩、scrim） | 脚本只解析令牌 | 属于叠加层，不计门禁 |

---

## §6 迁移映射（file by file）

### 6.1 `web/tokens.css`（整文件替换为附录 A.1）
| 旧 | 新 | 说明 |
|---|---|---|
| `--border` | `--line-decor` | 改名 |
| `--border-strong` | `--line-strong` | 改名；值不变 |
| `--border-soft` | `--line-inset` | 改名 + 值改为 `rgba(16,24,40,.10)` / `rgba(233,239,249,.12)` |
| `--surface-3` | 删除 | 悬停 → `--ctl-bg-hover`；骨架 → `--ctl-bg` |
| `--shadow-topbar` | 删除 | 顶栏无阴影 |
| — | `--ctl-bg` / `--ctl-bg-hover` / `--ctl-bg-on-page` / `--ctl-active-bg` | 新增 |
| — | `--accent-soft-hover` / `--scroll-thumb` | 新增 |
| — | `--r-xs` / `--dur-fast` / `--dur-panel` / `--ctl-h` / `--ctl-h-sm` / `--lh-body` / `--lh-tight` | 新增 |
| `--surface-2` / `--text-muted` / `--accent-soft` / `--danger-soft` / `--ease` / `--fs-xs` / `--fs-2xs` / `--shadow-1` / `--shadow-2` | 值变更 | 见 §2 |

### 6.2 `web/ui.css`（整文件替换为附录 A.2）
| 旧规则 | 处置 |
|---|---|
| `.ui-btn` 的 `border: 1px solid var(--btn-bd)`、`--btn-bd` | 删除；填充改 `--ctl-bg` |
| `.ui-btn:hover` 的 `--btn-bd: var(--accent)` | 删除 |
| `.ui-field` / `.ui-select` 的 `border` | 删除；背景 `--surface-2` → `--ctl-bg` |
| `.ui-segmented` 的 `border` | 删除 |
| `.ui-segmented__item.active` 的 `border-color` | 删除；改 `--ctl-active-bg` + `inset 1px --line-inset` + `--shadow-1` |
| `.ui-chip` / `button.ui-chip` 的 `border` | 删除 |
| `.ui-kbd` 的 `border` 与字面 `6px` 圆角 | 删除；`--r-xs`、填充 `--surface` |
| `.ui-list-item` 的 `border: 1px solid transparent`、hover/active 的 `border-color` | 删除 |
| `.ui-card__title` / `__eyebrow` / `.ui-card h3` 的 `letter-spacing: .1em`、`text-transform` | 改为 `letter-spacing: 0`、删除 `uppercase` |
| `.ui-badge` 的 `letter-spacing: .02em` | 删除 |
| `.ui-elev-1/2/3` | 删除（无消费者，阴影只属于浮起层） |
| `.ui-hint` 的 `--shadow-1` | 改 `--shadow-2` |
| `.ui-skeleton` 渐变里的 `--surface-3` | 改 `--ctl-bg` |
| — | 新增 `.ui-stat`、`@media (forced-colors: active)` 块 |

### 6.3 `web/style.css`
| 位置 | 旧 | 新 |
|---|---|---|
| `.topbar` | `box-shadow: var(--shadow-topbar)` | 删除 |
| `h1, h2, h3` | `letter-spacing: -0.01em` | `0` |
| `h1` | `letter-spacing: -0.02em` | `0` |
| `.stats` | `gap: var(--sp-1)` | `gap: var(--sp-3)` |
| `.dock-label` | `letter-spacing: .06em; text-transform: uppercase` | 删除 |
| 滚动条滑块 | `background: var(--border-strong)` | `background: var(--scroll-thumb)` |
| `.legend-swatch` | `box-shadow: inset 0 0 0 1px var(--border-soft)` | `var(--line-inset)` |
| `.legend-line` | `border-radius: 2px` | `var(--r-xs)` |
| `.legend-swatch` | `border-radius: 4px` | `var(--r-xs)` |
| `.legend-shape-diamond` | `border-radius: 2px` | 删除（继承 `.legend-swatch` 的 `--r-xs`） |

### 6.4 `web/index.html`
- 无需改类名；`class="panel ui-card"`、`ui-card__title`、`ui-btn ui-btn--sm`、`ui-btn--icon ui-tip`、`skip-link` 全部保留。
- 仅改注释（`<!-- 三层样式 -->` 下的说明）。

### 6.5 `web/app.js`
| 位置 | 旧 | 新 |
|---|---|---|
| `renderStats()` 统计胶囊 | `h("span", { class: "ui-chip stat-pill" }, h("b", …), name)` | `h("span", { class: "ui-stat" }, h("b", …), name)` |
| 其余 `ui-*` 类名 | 不变 | 不变 |
| `readCyTokens()` / `buildCyStyle()` | 不变 | **不得改动令牌名** |
| 内联 `--c:${color}` | 不变 | 不变 |

---

## 附录 A：参考实现（可直接采用）

### A.1 `web/tokens.css`

```css
/* ============================================================================
   国家标准知识图谱 — 设计令牌层 v2「色块优先 / Tonal Surfaces」
   规范：docs/DESIGN.md（本文件为附录 A.1）
   规则：颜色只在本文件定义；light / dark 成对；只写 #hex / rgba()
         （tests/contrast_audit.py 只解析这两种格式）。
   加载顺序：tokens.css → ui.css → style.css
   ========================================================================== */

:root,
:root[data-theme="light"] {
  color-scheme: light;

  /* 表面阶（严格单调：surface > surface-2 > ctl-bg > bg） */
  --bg: #e9edf3;
  --surface: #ffffff;
  --surface-2: #f5f7fa;
  --ctl-bg: #e9eef5;
  --ctl-bg-hover: #dfe6ef;
  --ctl-bg-on-page: #ffffff;
  --ctl-active-bg: #ffffff;
  --canvas: #f8fafc;
  --canvas-2: #e6edf5;

  /* 线：只有 3 种 */
  --line-decor: #dfe5ee;
  --line-inset: rgba(16, 24, 40, 0.10);
  --line-strong: #71829a;

  /* 文字 */
  --text: #101828;
  --text-strong: #0b1220;
  --text-muted: #4f6079;
  --text-subtle: #57687f;
  --text-inverse: #f8fafc;

  /* 强调 / 语义 */
  --accent: #1c4fd6;
  --accent-hover: #1740b4;
  --accent-strong: #123a86;
  --accent-contrast: #ffffff;
  --accent-soft: rgba(28, 79, 214, 0.10);
  --accent-soft-hover: rgba(28, 79, 214, 0.14);
  --accent-ring: rgba(28, 79, 214, 0.22);
  --success: #047857;
  --success-soft: rgba(4, 120, 87, 0.10);
  --warn: #b45309;
  --warn-soft: rgba(180, 83, 9, 0.10);
  --danger: #b3261e;
  --danger-soft: rgba(179, 38, 30, 0.10);
  --focus: #1c4fd6;

  /* 节点类型色（Cytoscape 运行时读取，令牌名不可改） */
  --node-standard: #1d4ed8;
  --node-organization: #b45309;
  --node-draft-unit: #047857;
  --node-person: #6d28d9;
  --node-ics: #0e7490;
  --node-border: rgba(11, 18, 32, 0.48);
  --node-label: #101828;
  --selection-ring: #0b1220;

  /* 边色（Cytoscape 运行时读取） */
  --edge-standard: #64748b;
  --edge-administered-by: #b45309;
  --edge-overseen-by: #c2410c;
  --edge-drafted-by-unit: #047857;
  --edge-drafted-by-person: #7e22ce;
  --edge-classified-as: #0e7490;
  --edge-ics-child-of: #64748b;
  --edge-org-ics: #0369a1;
  --edge-org-org: #be185d;
  --edge-label: #475569;

  /* 阴影：只给浮起层 */
  --shadow-1: 0 1px 2px rgba(16, 24, 40, 0.10), 0 1px 1px rgba(16, 24, 40, 0.04);
  --shadow-2: 0 8px 24px rgba(16, 24, 40, 0.12), 0 2px 6px rgba(16, 24, 40, 0.06);
  --scroll-thumb: rgba(16, 24, 40, 0.16);

  /* 间距（4/8 网格） */
  --sp-1: 4px;
  --sp-2: 8px;
  --sp-3: 12px;
  --sp-4: 16px;
  --sp-5: 20px;
  --sp-6: 24px;
  --sp-8: 32px;

  /* 字号 / 行高（CJK 字距一律 0） */
  --fs-display: 17px;
  --fs-title: 15px;
  --fs-body: 13.5px;
  --fs-sm: 12.5px;
  --fs-xs: 12px;
  --fs-2xs: 11px;
  --lh-body: 1.55;
  --lh-tight: 1.2;

  /* 控件尺寸 */
  --ctl-h: 34px;
  --ctl-h-sm: 28px;

  /* 画布标签 / 浮层尺寸（契约） */
  --edge-label-fs: 12px;
  --node-label-fs: 12px;
  --dock-clearance: 68px;
  --drawer-w: 288px;

  /* 圆角 / 动效 */
  --r-xs: 4px;
  --r-sm: 8px;
  --r-md: 12px;
  --r-lg: 16px;
  --r-pill: 999px;
  --dur-fast: 120ms;
  --dur: 180ms;
  --dur-panel: 240ms;
  --ease: cubic-bezier(0.2, 0, 0, 1);
}

:root[data-theme="dark"] {
  color-scheme: dark;

  --bg: #0b1220;
  --surface: #111a2b;
  --surface-2: #172234;
  --ctl-bg: #1c2844;
  --ctl-bg-hover: #223050;
  --ctl-bg-on-page: #1c2844;
  --ctl-active-bg: #233255;
  --canvas: #14203a;
  --canvas-2: #0e1729;

  --line-decor: #263146;
  --line-inset: rgba(233, 239, 249, 0.12);
  --line-strong: #6a7d9c;

  --text: #e9eff9;
  --text-strong: #ffffff;
  --text-muted: #a6b4c9;
  --text-subtle: #93a3ba;
  --text-inverse: #071426;

  --accent: #6aa9ff;
  --accent-hover: #8bbdff;
  --accent-strong: #a8cdff;
  --accent-contrast: #071426;
  --accent-soft: rgba(106, 169, 255, 0.16);
  --accent-soft-hover: rgba(106, 169, 255, 0.22);
  --accent-ring: rgba(106, 169, 255, 0.30);
  --success: #3ddc97;
  --success-soft: rgba(61, 220, 151, 0.12);
  --warn: #f0b03f;
  --warn-soft: rgba(240, 176, 63, 0.12);
  --danger: #ff8a80;
  --danger-soft: rgba(255, 138, 128, 0.14);
  --focus: #8ab4ff;

  --node-standard: #6aa9ff;
  --node-organization: #f0b03f;
  --node-draft-unit: #3ddc97;
  --node-person: #b49cff;
  --node-ics: #35d4e6;
  --node-border: rgba(233, 239, 249, 0.42);
  --node-label: #e9eff9;
  --selection-ring: #ffffff;

  --edge-standard: #94a3b8;
  --edge-administered-by: #fbbf24;
  --edge-overseen-by: #fb923c;
  --edge-drafted-by-unit: #34d399;
  --edge-drafted-by-person: #c084fc;
  --edge-classified-as: #22d3ee;
  --edge-ics-child-of: #94a3b8;
  --edge-org-ics: #38bdf8;
  --edge-org-org: #f472b6;
  --edge-label: #cbd5e1;

  --shadow-1: 0 1px 2px rgba(0, 0, 0, 0.45), 0 1px 1px rgba(0, 0, 0, 0.25);
  --shadow-2: 0 10px 28px rgba(0, 0, 0, 0.55), 0 2px 8px rgba(0, 0, 0, 0.40);
  --scroll-thumb: rgba(233, 239, 249, 0.13);
}
```

### A.2 `web/ui.css`（结构；组件顺序与 v1 一致）

```css
/* ============================================================================
   组件层 v2「色块优先 / Tonal Surfaces」— 规范见 docs/DESIGN.md
   规则：零字面色值；容器 0 边框；每个控件只有一种边界机制。
   加载顺序：tokens.css → ui.css → style.css（本层不依赖 style.css）
   ========================================================================== */

/* ---------------------------------------------------------------- 基础原语 */
.hidden, .ui-hidden { display: none !important; }
.ui-stack { display: flex; flex-direction: column; gap: var(--sp-2); min-width: 0; }
.ui-inline { display: flex; align-items: center; gap: var(--sp-2); min-width: 0; }
.ui-inline--tight { gap: var(--sp-1); }
.ui-wrap { display: flex; flex-wrap: wrap; gap: var(--sp-1); align-items: center; }
.ui-spread { margin-left: auto; }
.ui-mt-1 { margin-top: var(--sp-1); }
.ui-mt-2 { margin-top: var(--sp-2); }
.ui-mt-3 { margin-top: var(--sp-3); }
.ui-text-muted { color: var(--text-muted); }
.ui-text-sm { font-size: var(--fs-xs); line-height: var(--lh-body); }
.ui-text-xs { font-size: var(--fs-2xs); }
.ui-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }

/* 焦点环：唯一的不可谈判的线 */
:where(.ui-btn, .ui-field, .ui-select, .ui-chip, .ui-list-item, .ui-segmented__item, .ui-row--hover, .ui-row input[type="checkbox"]):focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.ui-list-item:focus-visible { outline-offset: -2px; }
::selection { background: var(--accent-ring); color: var(--text-strong); }

@media (prefers-reduced-motion: reduce) {
  .ui-btn, .ui-field, .ui-select, .ui-chip, .ui-list-item, .ui-segmented__item,
  .ui-toast, .ui-tooltip, .ui-tip::after, .ui-skeleton, .ui-loading::before {
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
  }
}

/* -------------------------------------------------------------------- 按钮 */
.ui-btn {
  --btn-bg: var(--ctl-bg);
  --btn-fg: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--sp-1);
  min-height: var(--ctl-h);
  padding: 0 var(--sp-3);
  border: 0;
  border-radius: var(--r-md);
  background: var(--btn-bg);
  color: var(--btn-fg);
  font-family: inherit;
  font-size: var(--fs-sm);
  font-weight: 550;
  line-height: var(--lh-tight);
  white-space: nowrap;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.ui-btn:hover:not(:disabled) { --btn-bg: var(--ctl-bg-hover); --btn-fg: var(--text-strong); }
.ui-btn:active:not(:disabled) { --btn-bg: var(--ctl-bg-hover); }
.ui-btn:disabled { opacity: 0.45; cursor: not-allowed; }

.ui-btn--primary { --btn-bg: var(--accent); --btn-fg: var(--accent-contrast); font-weight: 650; }
.ui-btn--primary:hover:not(:disabled) { --btn-bg: var(--accent-hover); --btn-fg: var(--accent-contrast); }
.ui-btn--primary:active:not(:disabled) { --btn-bg: var(--accent-strong); }

.ui-btn--ghost { --btn-bg: transparent; --btn-fg: var(--text-muted); }
.ui-btn--ghost:hover:not(:disabled) { --btn-bg: var(--ctl-bg); --btn-fg: var(--text-strong); }

.ui-btn--icon {
  flex: 0 0 auto;
  width: var(--ctl-h);
  min-width: var(--ctl-h);
  height: var(--ctl-h);
  padding: 0;
  color: var(--text-muted);
}
.ui-btn--icon:hover:not(:disabled) { color: var(--text-strong); }
.ui-btn--icon svg { display: block; width: 16px; height: 16px; }

.ui-btn--sm { min-height: var(--ctl-h-sm); padding: 0 var(--sp-2); font-size: var(--fs-xs); border-radius: var(--r-sm); }

.ui-btn[aria-expanded="true"] { --btn-bg: var(--accent); --btn-fg: var(--accent-contrast); }
.ui-btn[aria-expanded="true"]:hover:not(:disabled) { --btn-bg: var(--accent-hover); --btn-fg: var(--accent-contrast); }

/* 气泡提示 */
.ui-tip { position: relative; }
.ui-tip::after {
  content: attr(data-tip);
  position: absolute;
  right: calc(100% + 9px);
  top: 50%;
  transform: translateY(-50%) translateX(3px);
  padding: var(--sp-1) var(--sp-2);
  border-radius: var(--r-sm);
  background: var(--surface);
  color: var(--text);
  font-size: var(--fs-xs);
  font-weight: 500;
  white-space: nowrap;
  box-shadow: var(--shadow-2);
  opacity: 0;
  pointer-events: none;
  transition: opacity var(--dur-panel) var(--ease), transform var(--dur-panel) var(--ease);
}
.ui-tip:hover::after, .ui-tip:focus-visible::after { opacity: 1; transform: translateY(-50%) translateX(0); }

/* -------------------------------------------------------------------- 卡片 */
.ui-card { background: var(--surface); border-radius: var(--r-lg); padding: var(--sp-3); }
.ui-card--flat { box-shadow: none; }              /* v2 别名：默认即无阴影 */
.ui-card--inset { background: var(--surface-2); border-radius: var(--r-md); box-shadow: none; }
.ui-card--flush { padding: 0; }

.ui-card__title { margin-bottom: var(--sp-2); font-size: var(--fs-xs); font-weight: 650; letter-spacing: 0; color: var(--text-muted); }
.ui-card__eyebrow { display: flex; align-items: center; gap: var(--sp-1); font-size: var(--fs-2xs); font-weight: 650; letter-spacing: 0; color: var(--accent); }
.ui-card h2, .ui-card h3 { margin: 0 0 var(--sp-2); font-size: var(--fs-title); line-height: 1.45; color: var(--text-strong); overflow-wrap: anywhere; }
.ui-card h3 { font-size: var(--fs-xs); font-weight: 650; color: var(--text-muted); }
.ui-card p { margin: 0 0 var(--sp-2); color: var(--text); }

/* ------------------------------------------------------------------ 表单域 */
.ui-field {
  width: 100%;
  min-width: 0;
  background: var(--ctl-bg);
  color: var(--text);
  border: 0;
  border-radius: var(--r-sm);
  padding: var(--sp-2) 10px;
  font-family: inherit;
  font-size: var(--fs-sm);
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.ui-field:hover { background: var(--ctl-bg-hover); }
.ui-field::placeholder { color: var(--text-subtle); opacity: 1; }
.ui-inline .ui-field { flex: 1; min-width: 0; }

.ui-select {
  width: 100%;
  -webkit-appearance: none;
  appearance: none;
  background-color: var(--ctl-bg);
  background-image: linear-gradient(45deg, transparent 50%, currentColor 50%),
    linear-gradient(135deg, currentColor 50%, transparent 50%);
  background-position: calc(100% - 15px) calc(50% + 1px), calc(100% - 10px) calc(50% + 1px);
  background-size: 5px 5px, 5px 5px;
  background-repeat: no-repeat;
  color: var(--text);
  border: 0;
  border-radius: var(--r-sm);
  padding: var(--sp-2) 30px var(--sp-2) 10px;
  font-family: inherit;
  font-size: var(--fs-sm);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.ui-select:hover { background-color: var(--ctl-bg-hover); }

/* ------------------------------------------------------------- 分段控件 */
.ui-segmented {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border: 0;
  border-radius: var(--r-md);
  background: var(--ctl-bg);
}
.ui-segmented--full { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); width: 100%; }
.ui-segmented__item {
  padding: 5px 10px;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--text-muted);
  font-family: inherit;
  font-size: var(--fs-xs);
  font-weight: 500;
  white-space: nowrap;
  text-align: center;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.ui-segmented__item:hover:not(:disabled):not(.active):not([aria-pressed="true"]) { background: var(--ctl-bg-hover); color: var(--text-strong); }
.ui-segmented__item.active,
.ui-segmented__item[aria-pressed="true"] {
  background: var(--ctl-active-bg);
  color: var(--text-strong);
  font-weight: 650;
  box-shadow: inset 0 0 0 1px var(--line-inset), var(--shadow-1);
}
.ui-segmented__item:disabled { opacity: 0.45; cursor: not-allowed; }
.ui-segmented__count { margin-left: 5px; color: var(--text-muted); font-size: var(--fs-2xs); font-weight: 500; font-variant-numeric: tabular-nums; }

/* ------------------------------------------------------- 标签 / 徽标 / KBD */
.ui-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  max-width: 100%;
  padding: 3px var(--sp-2);
  border: 0;
  border-radius: var(--r-pill);
  background: var(--ctl-bg);
  color: var(--text);
  font-family: inherit;
  font-size: var(--fs-2xs);
  text-align: left;
  overflow-wrap: anywhere;
}
.ui-chip b { margin-right: 3px; color: var(--text-strong); font-size: var(--fs-sm); font-weight: 650; font-variant-numeric: tabular-nums; }
button.ui-chip, .ui-chip--action { color: var(--text); font-size: var(--fs-xs); cursor: pointer; transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease); }
button.ui-chip:hover, .ui-chip--action:hover { background: var(--ctl-bg-hover); color: var(--text-strong); }

.ui-badge {
  display: inline-flex; align-items: center; gap: 5px; flex: 0 0 auto;
  padding: 2px var(--sp-2); border-radius: var(--r-pill);
  background: var(--c, var(--text-muted)); color: var(--text-inverse);
  font-size: var(--fs-2xs); font-weight: 650; letter-spacing: 0;
}
.ui-count {
  margin-left: auto; padding: 0 7px; border-radius: var(--r-pill);
  background: var(--accent-soft); color: var(--accent-strong);
  font-size: var(--fs-2xs); font-weight: 650; font-variant-numeric: tabular-nums;
}
.ui-dot { display: inline-block; flex: 0 0 8px; width: 8px; height: 8px; border-radius: 50%; background: var(--c, var(--text-muted)); vertical-align: middle; }
.ui-kbd {
  display: inline-block; min-width: 20px; padding: 1px 6px;
  border: 0; border-radius: var(--r-xs);
  background: var(--surface); color: var(--text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: var(--fs-2xs); text-align: center;
}
.ui-divider { height: 1px; margin: var(--sp-2) 0; background: var(--line-decor); border: 0; }

/* ------------------------------------------------------------ 列表 / 行 */
.ui-list { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.ui-list-item {
  display: block; width: 100%; padding: 7px 9px;
  border: 0; border-radius: var(--r-sm);
  background: transparent; color: var(--text);
  font-family: inherit; text-align: left; cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.ui-list-item:hover { background: var(--ctl-bg); }
.ui-list-item:focus-visible { background: var(--ctl-bg); outline: 2px solid var(--focus); outline-offset: -2px; }
.ui-list-item.is-active, .ui-list-item[aria-selected="true"] { background: var(--accent-soft); color: var(--accent-strong); }
.ui-list-item.is-active:hover, .ui-list-item[aria-selected="true"]:hover { background: var(--accent-soft-hover); }
.ui-list-item__head { display: flex; align-items: center; gap: var(--sp-1); min-width: 0; }
.ui-list-item__label { color: var(--text-strong); font-size: var(--fs-sm); font-weight: 550; overflow-wrap: anywhere; }
.ui-list-item__sub { margin-top: 1px; color: var(--text-muted); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
.ui-list-item.is-active .ui-list-item__label, .ui-list-item[aria-selected="true"] .ui-list-item__label { color: var(--accent-strong); }

.ui-row { display: flex; align-items: center; gap: var(--sp-2); padding: 5px 7px; border-radius: var(--r-sm); min-width: 0; }
.ui-row--hover { cursor: pointer; user-select: none; }
.ui-row--hover:hover { background: var(--ctl-bg); }
.ui-row__label { flex: 1; min-width: 0; font-size: var(--fs-xs); color: var(--text); }
.ui-row__meta { color: var(--text-muted); font-size: var(--fs-2xs); font-variant-numeric: tabular-nums; }
.ui-row input[type="checkbox"] { flex: 0 0 auto; width: auto; margin: 0; accent-color: var(--accent); cursor: pointer; }

/* ---------------------------------------------------- 空态 / 骨架 / 加载 */
.ui-empty { display: flex; flex-direction: column; gap: var(--sp-1); padding: var(--sp-3) var(--sp-2); color: var(--text-muted); font-size: var(--fs-xs); }
.ui-empty b { color: var(--text-strong); font-weight: 600; }
.ui-skeleton {
  border-radius: var(--r-sm);
  background-image: linear-gradient(90deg, var(--surface-2) 0%, var(--ctl-bg) 50%, var(--surface-2) 100%);
  background-size: 200% 100%;
  animation: ui-shimmer 1.4s var(--ease) infinite;
}
@keyframes ui-shimmer { from { background-position: 120% 0; } to { background-position: -20% 0; } }
.ui-loading {
  position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; gap: var(--sp-2);
  background: color-mix(in srgb, var(--canvas) 74%, transparent);
  color: var(--accent); font-size: var(--fs-sm); font-weight: 600; z-index: 20; backdrop-filter: blur(3px);
}
.ui-loading::before {
  content: ""; width: 15px; height: 15px; border-radius: 50%;
  border: 2px solid var(--accent-ring); border-top-color: var(--accent);
  animation: ui-spin 0.75s linear infinite;
}
@keyframes ui-spin { to { transform: rotate(360deg); } }

/* ---------------------------------------------------- Toast / Tooltip / Scrim */
.ui-toast {
  position: absolute; top: var(--sp-4); left: 50%; transform: translateX(-50%); max-width: 72%;
  padding: var(--sp-2) 14px; border-radius: var(--r-md);
  background: var(--surface); color: var(--text); font-size: var(--fs-sm);
  box-shadow: var(--shadow-2); z-index: 35;
}
.ui-toast.error, .ui-toast--error { background: var(--danger-soft); color: var(--danger); font-weight: 550; }
.ui-tooltip {
  position: absolute; z-index: 30; max-width: 320px; padding: var(--sp-2) 10px;
  border-radius: var(--r-md); background: var(--surface); box-shadow: var(--shadow-2);
  pointer-events: none; font-size: var(--fs-sm);
}
.ui-tooltip__label { margin-top: 3px; font-weight: 600; color: var(--text-strong); overflow-wrap: anywhere; }
.ui-tooltip__sub { margin-top: 2px; color: var(--text-muted); font-size: var(--fs-xs); }
.ui-scrim { position: absolute; inset: 0; background: color-mix(in srgb, var(--text-strong) 40%, transparent); }

/* ------------------------------------------------- 浮动工具条 / 提示胶囊 */
.ui-dock {
  display: inline-flex; align-items: center; gap: var(--sp-2);
  padding: 5px 6px 5px 10px; border-radius: var(--r-lg);
  background: var(--surface); box-shadow: var(--shadow-2);
}
.ui-hint {
  max-width: min(78%, 720px); padding: 6px 14px; border-radius: var(--r-pill);
  background: var(--surface); color: var(--text-muted); font-size: var(--fs-xs);
  text-align: center; box-shadow: var(--shadow-2); pointer-events: none;
}

/* --------------------------------------------- 详情：属性表 / 关系 / 动作 */
.ui-props { display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 5px 10px; font-size: var(--fs-sm); }
.ui-props__key { color: var(--text-muted); font-size: var(--fs-xs); }
.ui-props__val { color: var(--text-strong); overflow-wrap: anywhere; }
.ui-actions { display: flex; flex-wrap: wrap; gap: var(--sp-1); }
.ui-actions .ui-btn { flex: 1; min-width: 110px; }
.ui-section { padding: var(--sp-2) 0; border-top: 1px solid var(--line-decor); }
.ui-section:first-of-type { border-top: 0; padding-top: 0; }
.ui-relations__head { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; margin-bottom: 6px; font-size: var(--fs-sm); font-weight: 550; color: var(--text-strong); }
.ui-note { margin-top: 6px; color: var(--text-muted); font-size: var(--fs-2xs); }
.ui-fatal { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; padding: var(--sp-8); color: var(--danger); text-align: center; }
.ui-callout {
  margin: 0; padding: var(--sp-2) var(--sp-3); border-radius: var(--r-md);
  background: var(--surface-2); color: var(--text-muted); font-size: var(--fs-xs); list-style: none;
}
.ui-callout li { display: flex; gap: var(--sp-1); margin: 0 0 5px; }
.ui-callout li:last-child { margin-bottom: 0; }
.ui-callout b { color: var(--text-strong); font-weight: 600; }

/* ---------------------------------------------------- 顶栏统计（数据读数） */
.ui-stat {
  display: inline-flex; align-items: baseline; gap: var(--sp-1);
  color: var(--text-muted); font-size: var(--fs-2xs); white-space: nowrap;
}
.ui-stat b { color: var(--text-strong); font-size: var(--fs-sm); font-weight: 650; font-variant-numeric: tabular-nums; }

/* ---------------------------------------------------- 高对比模式兜底 */
@media (forced-colors: active) {
  :where(.ui-btn, .ui-field, .ui-select, .ui-segmented, .ui-chip, .ui-kbd, .ui-card--inset,
         .ui-callout, .ui-toast, .ui-tooltip, .ui-dock, .ui-hint, .ui-badge, .ui-count, .ui-tip::after) {
    border: 1px solid CanvasText;
  }
  :where(.ui-btn--primary, .ui-btn[aria-expanded="true"], .ui-segmented__item.active,
         .ui-segmented__item[aria-pressed="true"], .ui-list-item.is-active,
         .ui-list-item[aria-selected="true"]) {
    background: Highlight; color: HighlightText; border: 2px solid Highlight;
  }
  .ui-field::placeholder, .ui-btn:disabled { color: GrayText; }
  :where(.ui-btn, .ui-field, .ui-select, .ui-chip, .ui-list-item, .ui-segmented__item):focus-visible {
    outline: 2px solid Highlight; outline-offset: 2px;
  }
  :where(.ui-dot, .legend-swatch, .legend-line) { forced-color-adjust: none; }
}
```

> 说明：`.ui-section` 的 `border-top` 与 `.ui-loading::before` 的 `border` 是 N1 白名单里的两处；其余 `border:` 只在 forced-colors 块内。

---

## 附录 B：预期对比度速查（由 `tests/contrast_audit.py` 复核）

| 项 | light | dark | 阈值 |
|---|---:|---:|---:|
| `--text` / `--ctl-bg` | 15.22 | 12.66 | ≥4.5 |
| `--text-muted` / `--ctl-bg` | 5.49 | 6.96 | ≥4.5 |
| `--text-muted` / `--ctl-bg-hover` | 5.09 | 6.22 | ≥4.5 |
| `--text-subtle` / `--ctl-bg` | 4.88 | 5.70 | ≥4.5 |
| `--text-muted` / `--surface` | 6.40 | 8.28 | ≥4.5 |
| `--text-muted` / `--bg` | 5.45 | 8.91 | ≥4.5 |
| `--accent-strong` / accent-soft on surface | 9.11 | 8.01 | ≥4.5 |
| `--accent-strong` / accent-soft on bg | 7.82 | 8.79 | ≥4.5 |
| `--text-muted` / accent-soft on surface | 5.48 | 6.23 | ≥4.5 |
| `--text-muted` / accent-soft on bg | 4.70 | 6.84 | ≥4.5 |
| `--text-strong` / `--ctl-active-bg` | 18.72 | 12.66 | ≥4.5 |
| `--accent-contrast` / `--accent` | 6.69 | 7.68 | ≥4.5 |
| `--accent-contrast` / `--accent-hover` | 8.65 | 9.52 | ≥4.5 |
| `--accent-contrast` / `--accent-strong` | 10.63 | 11.29 | ≥4.5 |
| `--danger` / danger-soft on canvas | 5.31 | 5.62 | ≥4.5 |
| `--danger` / `--canvas` | 6.25 | 7.09 | ≥4.5 |
| `--focus` / `--surface` | 6.69 | 8.33 | ≥3 |
| `--focus` / `--bg` | 5.69 | 8.96 | ≥3 |
| `--focus` / `--ctl-bg` | 5.74 | 7.00 | ≥3 |
| `--focus` / `--ctl-bg-hover` | 5.32 | 6.26 | ≥3 |
| `--focus` / `--canvas` | 6.39 | 7.75 | ≥3 |
| `--line-strong` / `--surface` | 3.92 | 4.17 | ≥3 |
| `--line-strong` / `--bg` | 3.33 | 4.48 | ≥3 |
| `--line-strong` / `--ctl-bg` | 3.36 | 3.50 | ≥3 |
| `--line-decor` / `--surface` | 1.27 | 1.33 | ≤1.5 |
| `--line-decor` / `--bg` | 1.08 | 1.44 | ≤1.5 |
| `--line-inset` / `--surface` | 1.23 | 1.38 | ≤1.5 |
| `--line-inset` / `--ctl-active-bg` | 1.23 | 1.41 | ≤1.5 |
| `--scroll-thumb` / `--surface` | 1.40 | 1.43 | ≤1.5 |

---

## 附录 C：开放问题（需用户 / PM 拍板，不阻塞本轮实现）

1. **高对比主题旋钮**（Linear 式 base / accent / contrast 三参数）：v2 未引入；若需要，可在 `tokens.css` 追加 `:root[data-contrast="high"]` 块（把 `--ctl-bg` 与 `--surface` 的 ΔL\* 从 6 提到 12、`--line-decor` 提到 `--line-strong` 一档），代价是 `contrast_audit.py` 需跑第三个主题块。
2. **CJK 字号阶梯是否整体上移**（13.5 → 14 正文）：v2 只抬了地板两档（`--fs-xs` 12 / `--fs-2xs` 11），未动正文；上移会降低密度并可能触发 390px 顶栏换行门禁，需产品确认「密度优先」仍成立。
3. **浅色 `--bg` 去蓝调**：保持 `#e9edf3`（已调过、审计余量依赖它）；若要更中性的灰（如 `#e9ecf1`），需重跑审计并接受 `--text-subtle`/`--bg` 余量从 4.84 降到约 4.80。
4. **图谱节点是否换「白环 + 纯色」双层**：本轮不动 `--node-border`（3.28:1 是图形对象条款下的正确做法）。
5. **原生 checkbox 是否自绘**：若自绘，必须用 `--line-strong` + 1.5px（抗锯齿补偿），并把 `.ui-check` 加入 forced-colors 块。
