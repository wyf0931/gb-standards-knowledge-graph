> ⚠️ **已被 `docs/DESIGN.md`（v2「色块优先 / Tonal Surfaces」）取代**：v1 的「交互控件必须有 3:1 边框」红线作废，改为「容器零边框 + 控件单一填充 + 线只有两档」。
> 令牌表、组件规范、门禁口径与迁移映射一律以 `docs/DESIGN.md` 为准；本文仅作历史留档，不再维护。
> 视觉对照见 `docs/audit/style-tile-v2.html`（亮/暗双主题可切换）。

# DESIGN SYSTEM — 国家标准知识图谱 WebUI

> 面向「原生 HTML/CSS/JS、零构建链」的自研设计系统。
> **不引入 daisyUI / Tailwind**：本项目没有 npm 构建步骤（`HANDBOOK.md §8.4`），
> 引入组件库等于引入构建链与供应链。因此我们**自建**一套组件库，但遵守与成熟组件库同样的纪律：
> 令牌唯一事实源、组件类复用、禁止随手写样式。

---

## 1. 设计理念（三条原则）

| # | 原则 | 含义 | 落地方式 |
|---|---|---|---|
| 1 | **表面分层代替描边**（无边框） | 容器层级用底色差表达，而不是 1px 灰线 | `--bg → --surface → --surface-2 → --surface-3` + `--shadow-1/2` |
| 2 | **圆角与层级阶梯** | 越大的容器圆角越大，控件次之，胶囊最后 | `--r-sm 8 / --r-md 12 / --r-lg 16 / --r-pill 999px` |
| 3 | **语义化配色** | 组件只说「语义」，不说「颜色」 | `--accent / --success / --warn / --danger / --text-muted`；换主题只改令牌 |

**例外（红线）**：无边框只适用于**容器**（卡片、面板、浮层、分组）。
**交互控件必须保留可辨识边界**并满足 WCAG 2.1 AA 1.4.11 ≥ 3:1 —— 这是「好看」不能越过的底线：

- primary 按钮：**实心强调填充**（边界由填充色提供，vs 背景 ≥3:1）；
- secondary / ghost 按钮、输入框、下拉框、分段控件容器：**1px `--border-strong`**；
- 分段控件**组内项**不描边（边界由容器统一提供），激活态靠「抬起的表面 + 阴影」。

> 为什么不全无边框：若把按钮也做成「只有淡色底」，填充与背景的对比度通常只有 1.2–1.5:1，
> 直接违反 1.4.11，弱视/强光环境下控件不可辨识。**审美与可访问性在这里不冲突——分层给容器，边界给控件。**

---

## 2. 三层架构（加载顺序即依赖方向）

```
web/tokens.css   令牌层：唯一色值/尺寸源（light 默认 + dark 覆盖同名令牌）
      ↓
web/ui.css       组件层：ui- 前缀组件库（只允许 var(--token)，零字面色值）
      ↓
web/style.css    外壳层：重置、顶栏、三栏栅格、侧栏、画布容器、响应式断点
```

- 令牌**只**在 `tokens.css` 定义；light 与 dark **成对**出现，组件规则完全复用。
- `ui.css` / `style.css` **不得出现字面色值**（`#hex` / `rgba()`），新增颜色必须先加令牌。
- 组件层不依赖外壳层；外壳层可以组合组件。
- `web/app.js` 通过 `getComputedStyle` 读取 `--node-*` / `--edge-*` / `--canvas*` 给 Cytoscape 上色 —— **这些令牌名是契约，不可改名**。

---

## 3. 令牌表（`web/tokens.css`）

### 3.1 表面与线

| 令牌 | light | dark | 用途 |
|---|---|---|---|
| `--bg` | `#e9edf3` | `#0b1220` | 页面 / 侧栏底 |
| `--surface` | `#ffffff` | `#111a2b` | 卡片、浮层、激活的分段项 |
| `--surface-2` | `#f3f6fa` | `#172234` | 内嵌块、输入框、分段控件底 |
| `--surface-3` | `#e5ebf3` | `#1e2b41` | 悬停态 |
| `--canvas` | `#f8fafc` | `#14203a` | 图谱画布底 |
| `--border` | `#dfe5ee` | `#283549` | **装饰性**分隔线（不受 1.4.11 约束） |
| `--border-strong` | `#71829a` | `#6a7d9c` | **组件边界**（vs `--bg` 3.33:1 / vs `--surface` 3.92:1） |

### 3.2 文字与语义

| 令牌 | 用途 |
|---|---|
| `--text` / `--text-strong` / `--text-inverse` | 正文 / 标题强调 / 实心底上的反白 |
| `--text-muted` / `--text-subtle` | 次要说明 / 最浅仍达 4.5:1 的文字（light vs `--bg` 4.84:1） |
| `--accent` / `--accent-hover` / `--accent-strong` / `--accent-contrast` / `--accent-soft` | 主强调色及其交互态、淡底 |
| `--success` / `--warn` / `--danger`（+ `-soft`） | 语义色 |
| `--focus` | 焦点环（`:focus-visible` 统一使用） |
| `--node-*` / `--edge-*` | 图谱节点/边类型色（Cytoscape 读取） |

### 3.3 尺寸与动效

| 令牌 | 值 | 说明 |
|---|---|---|
| `--sp-1 … --sp-8` | 4 / 8 / 12 / 16 / 20 / 24 / 32 px | 4·8 网格，禁止魔法数字 |
| `--fs-display/title/body/sm/xs/2xs` | 17 / 15 / 13.5 / 12.5 / 11.5 / 10.5 px | 字号阶梯 |
| `--r-sm / --r-md / --r-lg / --r-pill` | 8 / 12 / 16 / 999 px | 圆角阶梯 |
| `--shadow-1 / --shadow-2 / --shadow-topbar` | — | 浮起层级 |
| `--dur` / `--ease` | 180ms / `cubic-bezier(.2,.7,.3,1)` | 动效（`prefers-reduced-motion` 下自动降级） |
| `--edge-label-fs` / `--node-label-fs` | 12px | 画布标签字号下限 |
| `--dock-clearance` / `--drawer-w` | 68px / 288px | 浮层避让 / 窄屏抽屉宽度 |

---

## 4. 组件目录（`web/ui.css`）

> 命名：块 `.ui-x`、元素 `.ui-x__y`、修饰符 `.ui-x--z`、状态 `.is-active` / `[aria-pressed="true"]`。

### 4.1 按钮

```html
<button class="ui-btn ui-btn--primary ui-btn--sm">搜索</button>
<button class="ui-btn">适应画布</button>
<button class="ui-btn ui-btn--ghost">取消</button>
<button class="ui-btn ui-btn--icon ui-tip" data-tip="清空画布" aria-label="清空画布">…</button>
```

| 变体 | 说明 |
|---|---|
| `.ui-btn` | 默认 secondary：`--surface` 填充 + 1px `--border-strong` |
| `.ui-btn--primary` | 实心 `--accent` 填充，`--accent-contrast` 文字 |
| `.ui-btn--ghost` | 透明底，仅 1px 边界（卡片内更轻） |
| `.ui-btn--icon` | 34×34 正方形图标按钮，配 `.ui-tip` 显示气泡 |
| `.ui-btn--sm` | 紧凑尺寸（28px 高，组内/工具条） |
| `[aria-expanded="true"]` | 展开态：实心强调填充（抽屉开关） |

### 4.2 卡片 / 分组

```html
<section class="ui-card">
  <div class="ui-card__title">探索节点</div>
  <div class="ui-card--inset">…内嵌块…</div>
</section>
```

- `.ui-card`：`--surface` + `--r-lg` + `--shadow-1`，**无描边**
- `.ui-card--flat`（去阴影）/ `.ui-card--inset`（`--surface-2` 内嵌）/ `.ui-card--flush`（去内边距）
- `.ui-card__title`（小号大写标签）/ `.ui-card__eyebrow`（强调色眉标）

### 4.3 表单域

```html
<input class="ui-field" type="search" placeholder="标准号 / 机构 / 起草人">
<select class="ui-select">…</select>
```

`--surface-2` 底 + 1px `--border-strong`；`:focus-visible` 用 `--focus` 双线（outline + border）。

### 4.4 分段控件（视图切换 / 拖拽跟随范围 / 数据集切换）

```html
<div class="ui-segmented">
  <button class="ui-segmented__item active" aria-pressed="true">一阶邻居</button>
  <button class="ui-segmented__item" aria-pressed="false">全部可见</button>
</div>
```

- 容器 1px `--border-strong` + `--surface-2`；组内项不描边
- 激活态：`--surface` + 1px `--border-strong` + `--shadow-1`（JS 用 `.active` 或 `aria-pressed` 均可）
- `.ui-segmented--full`：等分满宽（网格列）；`.ui-segmented__count`：组内计数

### 4.5 标签 / 徽标 / 键帽

| 类 | 用途 |
|---|---|
| `.ui-chip` / `button.ui-chip` | 胶囊标签（数据集胶囊、快捷入口）；可点击版带 `--border-strong` |
| `.ui-badge` | 实心类型徽标，颜色由 `--c` 注入（`style="--c:var(--node-standard)"`） |
| `.ui-count` | 计数胶囊（`--accent-soft` 底） |
| `.ui-dot` | 8px 类型圆点（`--c` 注入） |
| `.ui-kbd` | 键帽（`<kbd class="ui-kbd">单击</kbd>`） |
| `.ui-divider` | 装饰性分隔线（1px `--border`） |

### 4.6 列表 / 行

```html
<div class="ui-list">
  <button class="ui-list-item is-active">
    <div class="ui-list-item__head"><span class="ui-list-item__label">GB/T 1.1</span></div>
    <div class="ui-list-item__sub">标准 · 现行</div>
  </button>
</div>
```

- `.ui-list` / `.ui-list-item`（`is-active` / `aria-selected="true"` 高亮）/ `__head` / `__label` / `__sub`
- `.ui-row`（`.ui-row--hover`）/ `__label` / `__meta`：勾选行、图例行、关系行

### 4.7 状态：空态 / 骨架 / 加载 / 提示

| 类 | 用途 |
|---|---|
| `.ui-empty` | 空态（无结果、无关联） |
| `.ui-skeleton` | 骨架屏（`ui-shimmer` 动画） |
| `.ui-loading` | 画布加载覆盖（半透明 + 旋转指示，不阻塞交互） |
| `.ui-toast` / `.ui-toast.error` | 顶部提示条（`role="status"`） |
| `.ui-tooltip` / `__label` / `__sub` | 画布悬停信息卡 |
| `.ui-scrim` | 抽屉遮罩 |
| `.ui-fatal` | 画布致命错误覆盖层 |

### 4.8 浮层与内容块

| 类 | 用途 |
|---|---|
| `.ui-dock` | 画布左下浮动工具条（拖拽跟随范围） |
| `.ui-hint` | 画布底部提示胶囊 |
| `.ui-props` / `__key` / `__val` | 详情属性表（96px + 1fr 栅格） |
| `.ui-actions` | 详情动作按钮组 |
| `.ui-section` | 详情分区（顶部装饰分隔线） |
| `.ui-relations__head` | 关系分组标题行 |
| `.ui-callout` | 快捷键提示块（`--surface-2` 内嵌） |
| `.ui-note` | 小号脚注文字 |

### 4.9 布局与文字工具

`.ui-stack` / `.ui-inline`（`--tight`）/ `.ui-wrap` / `.ui-spread` / `.ui-mt-1..2` /
`.ui-text-muted` / `.ui-text-sm` / `.ui-hidden`（= `.hidden`，`!important` 兜底）。

---

## 5. 规则（Do & Don't）

**Do**
- 新 UI 先在 `ui.css` 加组件类，再在 `index.html` / `app.js` 引用；组件类是唯一允许的控件外观来源。
- 新颜色：先在 `tokens.css` 的 light 与 dark **成对**加令牌，再用 `var()`。
- 尺寸只用 `--sp-*` / `--fs-*` / `--r-*` / `--dur`；禁止魔法数字。
- 焦点态统一 `:focus-visible` + `--focus`；动效统一 `--dur` + `--ease`，并在 `prefers-reduced-motion` 下关闭。
- 新增组件后跑 `python3 tests/contrast_audit.py --json` 与 `node tests/uiux_runtime_check.mjs`。

**Don't**
- ❌ 在 `style.css` 里给按钮/输入框/卡片写一次性样式（「随手写」是本次重构要消灭的东西）。
- ❌ 在 `ui.css` / `style.css` 出现 `#hex` / `rgba()`（`grep -nE "#[0-9a-fA-F]{3,6}|rgba?\(" web/ui.css web/style.css` 只应命中注释与选择器）。
- ❌ 给容器加 1px 边框来表达层级（用表面差 + 阴影）。
- ❌ 用低对比淡色底作为**唯一**控件边界（违反 1.4.11）。
- ❌ 改 `--node-*` / `--edge-*` / `--canvas*` 令牌名（Cytoscape 契约）。
- ❌ 改既有元素 id / `app.js` 依赖的状态类（`.active` / `is-active` / `.hidden` / `.error`）。

---

## 6. 如何新增一个组件（checklist）

1. 需要新颜色吗？→ 是：在 `tokens.css` 的 light 与 dark 各加一条，注明对比度。
2. 在 `ui.css` 对应分节追加 `.ui-x` 及其修饰符，**只引用令牌**。
3. 在 `index.html` / `app.js` 用组件类替换一次性样式，删除被取代的旧规则。
4. 跑三条门禁：
   ```bash
   python3 tests/contrast_audit.py --json          # 退出码 0：文本 ≥4.5、非文本 ≥3.0
   python3 -m unittest discover -s tests -q        # 62 条 OK
   node tests/uiux_runtime_check.mjs --out docs/audit/uiuxN   # ok:true + 截图
   ```
5. 在本文件 §4 补一行组件说明（组件目录是「可用清单」，不是事后文档）。

---

## 7. 门禁与证据

| 门禁 | 命令 | 口径 |
|---|---|---|
| 对比度 | `python3 tests/contrast_audit.py --json` | WCAG 2.1 AA：文本 1.4.3 ≥4.5:1、非文本 1.4.11 ≥3.0:1；直接解析 `tokens.css` 两个主题块，不硬编码 |
| 运行时 | `node tests/uiux_runtime_check.mjs` | 顶栏单行/两行、390px 无溢出、拖拽跟随坐标断言、主题切换 |
| 单测 | `python3 -m unittest discover -s tests -q` | kg_core / kg_cli / MCP 握手 |
| 硬编码色值 | `grep -nE "#[0-9a-fA-F]{3,6}|rgba?\(" web/ui.css web/style.css` | 仅允许命中注释与选择器 |

**未验证（诚实声明）**：本系统的运行时证据见 `docs/audit/`；未覆盖读屏（NVDA/VoiceOver）、
未覆盖 `prefers-reduced-motion` 的实际运行时、未覆盖 recommended 37 万节点数据集的性能基线。
