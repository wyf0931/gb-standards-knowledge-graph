# 2025–2026 组件样式设计哲学研究（第一手证据版）

> 用途：为「国家标准知识图谱」WebUI 的新组件视觉风格提供决策依据。
> 研究日期：2026-12-31 ｜ 方法：优先读设计系统**官方产物**（W3C 规范解读、Apple HIG、Google Material 生成代码/tokens、Primer/shadcn 实际 CSS、Carbon/Atlassian/Geist/Linear 官方文档），
> 二手趋势榜单仅在末尾作为「不可承重信号」处理。标注约定：`[Fact]` 一手事实 ｜ `[Source Claim]` 源方自述 ｜ `[Inference]` 本文推论 ｜ `[UNVERIFIED]` 未核实。

---

## 0. TL;DR（结论先行，≤10 条）

1. **用户的直觉对了一半，但不全对。** 2025–2026 主流**不是**「取消所有边框」，而是**边框降级为 1.1–1.5:1 的发丝线（hairline）**，同时用**色调色块（tonal surface）+ 状态层（state layer）**承担层级与状态。GitHub Primer 的控件边框 `#d1d9e0` 对白底仅 **1.43:1**，shadcn/ui v4 的 `--border: oklch(0.922)` 约 **1.26:1** ——都远低于 3:1 `[Fact]`。
2. **我们现在的「边框套边框」是数值层面的过冲。** 本项目 `--border-strong: #71829a` 对 `--surface` 是 **3.92:1**、对 `--bg` 是 **3.33:1**（本次实测复算），约为 GitHub/shadcn 发丝线的 **2.7–3.1 倍对比度**，且**在每一层嵌套上重复出现**——噪声来自「强度 × 层数」，不是「有边框」本身。
3. **WCAG 从来没有要求「每个控件必须有 3:1 边框」。** W3C 明确写道：「本 SC 不要求控件具有指示点击区的视觉边界……若控件有可见内容（文字或图标），则不需要边框」 `[Fact]`。现有 `DESIGN_SYSTEM.md` 的「红线」条款属于**过度合规**（over-compliance），它是当前噪点的制度性来源。
4. **3:1 真正被强制的地方只有四类**：①焦点指示器；②用形状表达的**状态**（勾选框、开关、滑块）；③**纯图形对象**（图谱节点/边）；④「边界是唯一识别线索」的控件（无标签的图标控件）`[Fact]`。其余边界是**非规范性建议**（W3C 出于认知无障碍「鼓励」而非「要求」画边界）。
5. **可访问性与「去边框」并不冲突**：填充色块只要**有可见内容**即可识别；冲突只会出现在「把色块当作唯一边界且差异仅 1.1:1」的场合 —— 此时控件必须靠**文字/图标 + 焦点环**而非边界来识别。
6. **材质（Material）的层级刻度是 5–8 级、步长 ΔL\*≈2–4**：Material 3 容器色阶 tone 100/96/94/92/90（相邻对比度仅 1.06–1.12:1），Apple 提供 3 级 system background + 4 级材质 `[Fact]`。**「能看见但不该抢眼」的层级差本来就只有 1.06–1.15:1**。
7. **状态层透明度有官方数值可抄**：Google material-web 生成 tokens 为 hover **0.08** / focus **0.12** / pressed **0.12** / dragged **0.16** `[Fact]`（注：坊间流传的 8/10/10/16 与官方 token 有出入，以 token 为准）。
8. **2025 年的两次范式更新都不是「去边框」**：Apple iOS 26 Liquid Glass（2025-06-09）的核心是**把控件抬到独立功能层**（"Never use Liquid Glass in the content layer"），Google Material 3 Expressive（2025-05-13）的核心是**更高饱和的色调容器 + 弹簧动效** `[Fact]`。两者都在强调「**控件与内容分层**」，而非抹平边界。
9. **推荐结论：假设 (b)，并加一条硬规则「单重边界（single-affordance）」** ——容器只用色块、永远不用边框；控件**只允许一种**边界机制（填充 or 边框 or 阴影，三选一）；3:1 线条只保留给焦点环、状态形状、画布图形。
10. **本项目的具体病灶定位**：light 主题表面阶**非单调**——`--surface-3 (#e5ebf3, L*92.8)` 比页面底 `--bg (L*93.6)` **更暗**，导致「悬停」看起来像凹陷；这是必须优先修的 bug 级问题。

---

## 1. 证据表（claim ｜ URL ｜ 日期 ｜ 强度）

| # | 断言 | 来源 URL | 日期 | 强度 |
|---|---|---|---|---|
| E1 | 「不要求控件有边界；有可见内容时无需边框；边界仅在别无他法识别时才必须有 3:1」 | https://www.w3.org/WAI/WCAG21/Understanding/non-text-contrast.html | WCAG 2.1 REC 2018-06-05；文档持续更新，访问 2026-12-31 | **T1 规范**（强） |
| E2 | 「焦点指示器须与相邻色 ≥3:1；部分内外皆可」；并警告 1px 细线经抗锯齿后实测远淡于声明色 | 同上（Relationship with Focus Visible / anti-aliasing 注） | 同上 | **T1**（强） |
| E3 | Focus Appearance 要求「≥2 CSS px 周长面积」+「聚焦前后同像素 ≥3:1 变化」，**等级为 AAA** | https://www.w3.org/WAI/WCAG22/Understanding/focus-appearance.html | WCAG 2.2 REC 2023-10-05；访问 2026-12-31 | **T1**（强，且纠正了「2.4.13 是 AA」的常见误传） |
| E4 | Material 3 表面容器刻度：lowest 100 / low 96 / container 94 / high 92 / highest 90 / dim 87 / bright 98；outline = neutral-variant 50，outline-variant = 80 | https://raw.githubusercontent.com/androidx/androidx/androidx-main/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/tokens/ColorLightTokens.kt | androidx-main VERSION v0_210；访问 2026-12-31 | **T1 官方生成代码**（强） |
| E5 | 状态层：hover 0.08 / focus 0.12 / pressed 0.12 / dragged 0.16 | https://raw.githubusercontent.com/material-components/material-web/main/tokens/versions/v0_192/_md-sys-state.scss | M3 v0.192 生成 tokens；访问 2026-12-31 | **T1**（强） |
| E6 | 动效时长档：50/100/150/200（short1-4）、250/300/350/400（medium1-4）、450–600（long）、700–1000（extra-long）；强调缓动 cubic-bezier(0.2, 0, 0, 1) | .../material3/tokens/MotionTokens.kt | androidx-main；访问 2026-12-31 | **T1**（强） |
| E7 | 圆角阶：4 / 8 / 12 / 16 / 20 / 28 / 32 / 48 / full | .../material3/tokens/ShapeTokens.kt | 同上 | **T1**（强） |
| E8 | Liquid Glass 是**独立于内容层的控件/导航层**；「不要在内容层使用」；避免玻璃叠玻璃；亮背景上 clear 变体需 35% 暗化层 | https://developer.apple.com/design/human-interface-guidelines/materials | HIG changelog：2025-06-09 新增、2025-09-09 更新 | **T1**（强） |
| E9 | Liquid Glass 于 2025-06-09 随 iOS 26 等全平台发布（"biggest visual redesign since iOS 7" 为媒体措辞，官方为 "a delightful and elegant new software design"） | https://www.apple.com/newsroom/2025/06/apple-introduces-a-delightful-and-elegant-new-software-design/ | 2025-06-09 | **T1**（强） |
| E10 | Material 3 Expressive：46 项研究、18,000+ 参与者；官方叙事直指「为什么所有 App 都长得一样、如此无聊」 | https://design.google/library/expressive-material-design-google-research | 2025-05-13 | **T1**（强） |
| E11 | GitHub Primer（light）：`borderColor-default: #d1d9e0`、`control-borderColor-rest` 同值、`bgColor-muted: #f6f8fa`、`bgColor-default: #ffffff` | https://unpkg.com/@primer/primitives@latest/dist/css/functional/themes/light.css | @primer/primitives latest；访问 2026-12-31 | **T1 官方产物**（强） |
| E12 | shadcn/ui（v4 主线）：light `--border/--input: oklch(0.922 0 0)`、`--ring: oklch(0.708 0 0)`；dark `--border: oklch(1 0 0 / 10%)`、`--input: /15%` | https://raw.githubusercontent.com/shadcn-ui/ui/main/apps/v4/app/globals.css | main 分支；访问 2026-12-31 | **T1**（强） |
| E13 | IBM Carbon：`$layer-01/02/03` 层叠 + `$field-01/02/03`，**字段填充随所在层自动升一级**（"a field placed on `$layer-02` background will use `$field-03`"）；层组「同时包含 border 与 field 与交互态 tokens」 | https://carbondesignsystem.com/elements/color/usage/ | 活文档，访问 2026-12-31 | **T1**（强） |
| E14 | Atlassian：elevation = 分层表面 + 阴影，是 UI 的「地基」 | https://atlassian.design/foundations/elevation/ | 活文档，访问 2026-12-31 | **T1**（中-强） |
| E15 | Vercel Geist：10 条色阶，其中 **Backgrounds 是独立色阶**；「Gray 用于文字、图标、填充、边框、分隔线」；「**Draw each border once**」「分隔线放在边框内侧」「阴影用半透明」 | https://vercel.com/geist/colors | 活文档，访问 2026-12-31 | **T1**（强，直接指向「边框套边框」反模式） |
| E16 | Linear 重设计目标原文：「reduce visual noise, maintain visual alignment, and increase the hierarchy and density」；主题生成只暴露 base/accent/**contrast** 三个旋钮，并自动产出高对比主题 | https://linear.app/blog/how-we-redesigned-the-linear-ui | 2024-03-28（元数据） | **T1**（强；注意是 2024，非 2025 新增） |
| E17 | Tailwind CSS v4 重做调色板为 **OKLCH / P3**（"Modernized P3 color palette"），日期 2025-01-22 | https://tailwindcss.com/blog/tailwindcss-v4 | 2025-01-22 | **T1**（强） |
| E18 | W3C 中文排版需求（clreq）：「基文内部字距通常正常」 | https://www.w3.org/TR/clreq/ | W3C Note，访问 2026-12-31 | **T1**（弱相关，仅支撑 CJK 0 字距） |
| E19 | Fluent 2 / Shopify Polaris / Figma UI3 / Raycast / Arc / Notion 的具体 token 数值 | — | — | `[UNVERIFIED]` **本轮未取得一手产物，不可引用** |

---

## 2. 逐问回答

### Q1. 2025–2026 真正的主流是什么？（用户记忆的证伪与修正）

**用户的说法**：「都没有边框了，都是色块来呈现组件」。

**证据裁决**：**部分成立，作为普遍命题不成立。**

- **容器侧成立**：Material 3 的层级完全由 `surfaceContainer*` 色阶表达（tone 94/92/90…），阴影为可选；Apple 明确「玻璃只用于控件/导航层，内容层必须保持不透明」`[E4][E8]`。
- **控件侧不成立**：主流控件仍然**有**边界，只是**改成了近乎不可见发丝线**：Primer 1.43:1、shadcn 1.26:1（本文复算）`[E11][E12]`。也就是说控件边框没有消失，而是**从「结构线」降级为「暗示线」**。
- **注意「色块」的语义**：Material 3 的色块是**色调（tone）阶**，相邻级差只有 1.06–1.12:1；它不是「高对比色块」。真正对比强的是**强调色填充**（primary/tonal 按钮），而 M3 对它的用量有纪律：一个区域只应出现一个强调块 `[Inference，与 E4/E10 一致]`。
- **2025 的两大更新都不是「去边框」**：iOS 26 Liquid Glass 是**增加了一层浮起的控件层**；M3 Expressive 是**提高容器饱和度 + 更大胆形状/弹簧动效**。二者的共同底层逻辑是 **「控件层 vs 内容层」的空间分离**，这恰好是我们这个三栏数据应用最该吸收的一条 `[E8][E10]`。
- **官方自述的行业诊断**：Google 说更新动因之一是「为什么这些 App 都这么像？这么无聊？」`[E10]` —— 与本项目用户「组件太普通了」的抱怨同源。这说明问题不是「边框多少」，而是**缺少可辨识的、有观点的形式语言**。

> **结论**：把「去边框」当成目标会做出一版更平庸的 UI。真正的目标应是 **「降低线的数量与强度，把表达力交给色块与尺寸/圆角节奏」**。

### Q2. 边框仍然不可让步的地方（规范层面）

W3C 1.4.11 的边界条款是本研究的**最高价值发现**，原文要点 `[E1]`：

- 「本 SC **不要求**控件具有指示点击区的视觉边界。」
- 「若控件有可见内容（文字或图标）帮助用户识别控件的存在，则**不需要**边框或其它边界指示，**因此也不受**非文本对比度要求约束。」
- 「只有当没有其它视觉方式识别控件存在时，才要求边界；此时该边界必须达到 3:1。」
- 「即便控件不需要边界，它**仍然需要**足够对比的焦点指示。」
- 非规范性补充：「作者仍被**鼓励**为所有控件勾勒边界，以帮助认知障碍用户识别控件。」

**因此 3:1 真正被强制的四类对象**：

| 对象 | 依据 | 本项目落地 |
|---|---|---|
| 焦点指示器（键盘） | E1（Relationship with Focus Visible）+ E3 | `:focus-visible` 2px 外环 + 2px offset，≥3:1（这是唯一不可谈判的线） |
| 由**形状**承载的状态信息（勾选框方框、开关轨道、滑块拇指） | E1「visual information required to identify states」 | 保留 ≥3:1（本项目 `--border-strong` 用于此处是**正确**的） |
| **纯图形对象**（图谱节点、边、ICS 分支线） | E1「Graphical Objects」 | 保留 `--node-border`（合成后 3.28:1）——**不要改** |
| **无文字/无图标的可交互区** | E1 边界条款 | 本项目几乎不存在；图标按钮有可见图标，故不需边框 |

> 另需注意 E2 的工程警告：**1px 线经浏览器抗锯齿会比声明的颜色淡得多**；若一条线是承重的（如勾选框），应上 1.5–2px 而不是靠加深颜色。这解释了为什么我们的 3.92:1 细边框「既是噪声又不够有力」。

### Q3. 顶级产品如何让「无边框控件」可被发现（可量化手法）

1. **填充即边界（filled-field 模式）**：Carbon 把输入类控件的填充抽象成 `$field-01/02/03`，**随父层自动升一级**（`$layer-02` 上的字段用 `$field-03`）`[E13]`。这是「边框套边框」的**结构性解药**：输入框不画线，而是比父容器亮/暗一档，并且这个「一档」由层号推导，不会出现同层同色的塌陷。
2. **发丝线 ≤1.5:1 只做"暗示"**：Primer 1.43:1 / shadcn 1.26:1 `[E11][E12]`。它们的输入框之所以仍可识别，靠的是**标签 + placeholder + 聚焦环**，边界只是"恰好有"。
3. **只画一次线**：Vercel Geist 的反模式清单直接写「**Draw each border once**」「分隔线放到边框内侧，避免两条 alpha 边框在交点叠加」`[E15]`。这是对「边框套边框」最直接的官方否定。
4. **状态层而非新边框**：hover/pressed 用 8%/12% 前景色叠加（不是加线、不是加阴影）`[E5]`。Linear 的主题生成把对比度做成**一个旋钮**，可为无障碍用户整体放大 `[E16]`。
5. **强调色预算**：一个面板内最多一个高对比强调块；其余全部落在 surface 阶 `[E4][E16 Inference]`。
6. **阴影只在"浮起层"**：Apple 的阴影服务于"控件浮在内容之上"这一个语义；Atlassian 的 elevation 也是「表面 + 阴影」成对，不做单控件投影 `[E8][E14]`。

**量化对照（本文复算，WCAG 相对亮度公式）**：

| 边界类型 | 对比度 | 采用者 | 性质 |
|---|---|---|---|
| 装饰发丝线 | **1.20–1.45:1** | Primer、shadcn、本项目 `--border` (1.27) | 纯装饰，不可承重 |
| 色调阶（surface 相邻级） | **1.06–1.12:1** | Material 3 tone 阶 `[E4]` | 分组/层级 |
| 控件填充 vs 卡片 | **1.10–1.20:1** | Carbon field 阶 `[E13]` | 可感知，不刺眼 |
| 强调色淡底（8–10% tint） | **1.13–1.17:1** | M3 state/container | 选中/激活 |
| 组件边界（承重） | **≈3.0–3.2:1** | 仅勾选框/焦点/图形 | 规范门槛 |
| **本项目现用 `--border-strong`** | **3.33–3.92:1** | 按钮/输入/下拉/分段/胶囊/键帽 | **过冲**：既是最重的线，又铺在最外层 |

### Q4. 「世界级品味」的可操作定义（token 级）

| 维度 | 一流系统的真实数值 | 依据 | 对本项目的含义 |
|---|---|---|---|
| 表面阶数量 | M3：8 级（100/96/94/92/90/87/98/98）；Apple：3 级 background + 4 级材质 | E4 / E8 | 我们只需要 **5 级**（页底/卡片/内嵌/控件填充/悬停），多则失控 |
| 表面阶步长 | M3 相邻 **ΔL\*≈2–4**（1.06–1.12:1） | E4（本文换算） | 大容器之间用 ΔL\*≥6；组件内部用 ΔL\*3–4 |
| 强调/状态层 | 8% / 12% / 12% / 16% | E5 | 统一 `color-mix` 生成，禁止手写 rgba 逐处调 |
| 焦点 | ≥2px 周长、前后 ≥3:1 变化（AAA 门槛） | E3 | 2px outline + 2px offset，做就做到 AAA |
| 圆角阶 | 4 / 8 / 12 / 16 / 20 / 28 / 32 / 48 / full | E7 | 现用 8/12/16/999 合理；建议补 4（键帽）与 20（浮层） |
| 动效 | 100–200ms 微交互、250–300ms 面板、强调缓动 `cubic-bezier(.2,0,0,1)` | E6 | 现用 180ms 合理，但缓动 `.2,.7,.3,1` 非标准，建议替换 |
| 间距 | 4/8 网格（M3 4dp 基准、Carbon 8px 基准） | 本项目已有 `--sp-*` | 保持 |
| 颜色空间 | 2025 起 OKLCH/P3 成为新基线（Tailwind v4、Linear 用 LCH） | E17 / E16 | 新增/调整色值用 `oklch()` 定义，`color-mix()` 派生 tint，天然获得单调明度 |
| CJK 字距 | 「基文内部字距通常正常」；汉字满 em 框 | E18 | 正文/控件标签 `letter-spacing: 0`；**切勿沿用拉丁系的 `+0.02em` 大写眉标追踪**；行高建议 1.55–1.7 `[Inference]` |
| 数据密集密度 | 控件高 28/32、行高 28、正文 12.5–13px | `[Inference]`，与 E16「increase density」一致 | 维持现密度，不因"呼吸感"降密度 |

> 关键洞察 `[Inference]`：**「高级感」在数值上 ≈「层级差极小（ΔL\* 3–4）+ 层级数极少（≤5）+ 线条数极少（≤2 种权重）+ 强调色预算极少（每区 ≤1）」。** 反过来，本项目的现状是「层级差 3.2/6.4/7.2 + 线权重 3.92 + 强调色多处」，四项全部超配。

### Q5. 竞争假设（ACH）与推荐

| 假设 | 描述 | 支持证据 | 反证/失效条件 | 判定 |
|---|---|---|---|---|
| (a) 全无边框 | 一切靠色块 | 容器侧证据充分 `[E4][E8]` | 1.4.11 对「边界是唯一线索」的控件仍是硬要求 `[E1]`；`forced-colors` 模式下填充色会被系统覆盖，控件将完全失去形；「唯一 cue = 1.1:1 色块」对低视力用户不可靠 | **否决** |
| (b) 边框只给可交互控件 + 容器/状态用色块 | 保留 1px 于控件 | 与 M3/Carbon/Primer 一致 `[E4][E11][E13]` | 若每条控件边界都用 3:1，则「边框套边框」依旧（我们今天的处境） | **成立，但需加限定** |
| (c) 边框被色块 + 高程替代 | 用阴影表达控件 | Apple 的浮层语义 `[E8]`、Atlassian `[E14]` | 阴影在浅色数据密集界面会产生「每控件一圈雾」的新噪声；阴影不满足 1.4.11 的"对比度"度量（虽可视作 adjacent color 的替代，实践上难验证）；性能与暗色主题下几乎不可见 | **部分采纳**（仅用于浮层/抽屉/菜单） |

**推荐：假设 (b) + 「单重边界」硬规则（single-affordance rule）。**

> **规则 R1**：每个控件**只允许一种**边界机制（填充 / 边框 / 阴影，三选一），不得叠加。
> **规则 R2**：**有边界的控件不得再放入有边界的容器**（反「边框套边框」的根因）。
> **规则 R3**：线条只有两种合法强度——**装饰级 ≤1.5:1** 或 **承重级 ≥3:1**；禁止 1.5–3:1 之间（那是"既不是结构也不是暗示"的噪声带）。
> **规则 R4**：3:1 线条仅允许出现在四处（焦点环、状态形状、画布图形、无标签图标控件）。

理由：这是在 WCAG AA/AAA 双重要求下**唯一可验证**的方案；它同时满足了用户「别边框套边框」的审美诉求与 `tests/contrast_audit.py` 的可测性；且与三大一手系统（M3/Primer/Carbon）的实际做法同构。

---

## 3. 针对本项目的具体建议（可直接交给 UI/UX Designer）

### 3.1 表面阶（light）——先修 bug，再改风格

现状实测（本文复算）：`--bg` L\*93.6 / `--surface` 100.0 / `--surface-2` 96.8 / `--surface-3` **92.8**。
**问题：`--surface-3`（悬停）比 `--bg`（页面底）还暗**，在浅色页面上"悬停"读作"凹陷"；且 `--surface-2`（1.08:1）与 `--surface-3`（1.20:1）跨度不均。

建议 5 级单调阶（ΔL\* 标注为本文计算值）：

| 令牌 | 建议值 | L\* | 相对上一级 | 用途 |
|---|---|---|---|---|
| `--bg` | `#e9edf3`（保留） | 93.6 | — | 页面/侧栏底 |
| `--surface` | `#ffffff`（保留） | 100.0 | 1.17:1 | 卡片/面板/浮层 |
| `--surface-2` | `#f7f9fc` | 97.9 | ΔL\*2.1 / 1.05:1 | 卡片内的**静态**内嵌区（说明块） |
| `--ctl-bg` | `#eff3f9` | 95.7 | ΔL\*4.3 / 1.11:1 | **控件静止填充**（替代控件边框） |
| `--ctl-bg-hover` | `#e8eef7` | 93.9 | ΔL\*1.8 / 1.05:1 | 悬停/按压填充（连续两次叠加即达 ΔL\*6.2） |
| `--ctl-bg-on-page` | `#ffffff` | 100 | 1.17:1 vs `--bg` | 位于页面底（顶栏）上的控件，用"提亮"而非"画线" |

> 若担心 `--ctl-bg` 在 `--surface-2` 内嵌块上不可辨（同色塌陷），按 **Carbon 的 `$field` 升层法**处理：控件填充始终比**父层**再升一档 `[E13]`。

### 3.2 线（从 6 种收敛到 3 种）

| 令牌 | 值 | 对比度 | 允许用途 |
|---|---|---|---|
| `--line-decor`（原 `--border`） | `#dfe5ee` | 1.27:1 | 表格行线、卡片内分节线、**仅在分隔方向画一次**（Geist 规则 `[E15]`） |
| `--line-inset` | `rgba(16,24,40,0.10)` | ≈1.15:1 | 白底控件需要"边"时的内描边（**纯装饰**） |
| `--line-strong`（原 `--border-strong`） | `#71829a` | 3.92:1 | **仅**：勾选框/单选/开关轨道、画布节点、无标签图标控件 |
| `--focus` | `#1c4fd6` | 6.01:1 on `--ctl-bg`；6.69:1 on white | 2px outline + 2px offset（达 AAA `[E3]`） |

**删除**：`--border-strong` 在按钮/输入/下拉/分段容器/胶囊/键帽上的全部用法。

### 3.3 组件级处置表

| 组件 | 现状 | 建议 | 依据 |
|---|---|---|---|
| `.ui-btn--primary` | 强调填充 | **保留**（表明白字 6.69:1） | E1 填充即识别 |
| `.ui-btn`（secondary） | `--surface` + 1px 3.92:1 | **去边框**，改 `--ctl-bg` 填充；hover→`--ctl-bg-hover` | E13/E11 |
| `.ui-btn--ghost` | 透明 + 1px 边框 | **去边框**，透明底，hover 时出现 `--ctl-bg` | E1「有可见内容即不需边界」 |
| `.ui-field` / `.ui-select` | `--surface-2` + 1px 3.92:1 | **filled field**：`--ctl-bg` + 无边框 + 聚焦 2px 环（输入框有 label/placeholder，识别不依赖边界） | E1/E13 |
| `.ui-segmented` 容器 | 1px 边框 + `--surface-2` | **去容器边框**，仅 `--ctl-bg` 填充 | E15「每条边只画一次」 |
| `.ui-segmented__item.active` | `--surface` + **1px 边框 + 阴影** | **去边框**：`--surface` 填充 + `shadow-1`（唯一允许"填充+阴影"叠加的控件，因它表达"选中片"）；或改 `accent@10%` 填充 + `--accent` 文字（5.71:1） | E5/E1 |
| `.ui-chip`（可点击） | 1px 边框 | 去边框 → `--ctl-bg`；`热门入口` 这类语义标签改 `--accent-soft`/分类色 8% 淡底 | E13 |
| `.ui-kbd` | 1px 边框 | 去边框 → `--ctl-bg` + `--r-sm`(4px) | E7 |
| 顶栏统计胶囊（1,971 标准…） | 每个都带 1px 边框 | **去边框**，改"分隔线 + 数字加粗"或 `--ctl-bg-on-page` 填充 | E15 |
| `.ui-check`/radio/toggle | 3.92:1 边框 | **保留**（且建议线宽 1.5px，因抗锯齿 `[E2]`） | E1 状态形状 |
| `.ui-list-item.is-active` | 强调淡底 | **保留**（正确做法） | E5 |
| `.ui-card` / 面板 | 无边框 + shadow | **保留**；把 shadow 收敛到"真正浮起的层"（抽屉/菜单/浮窗），静态卡片可去阴影改纯色块 | E8/E14 |
| Cytoscape 节点/边 | `--node-border` 3.28:1 | **绝对不动**（图形对象条款） | E1 |

### 3.4 「噪声预算」硬指标（写进 DESIGN_SYSTEM.md 的验收条款）

- 任一 400×600 区域内，**≥3:1 的线条不得多于 1 条**（焦点态除外）。
- 整个应用只允许 **2 种线强度**（`--line-decor` 与 `--line-strong`）。
- **容器边框数量 = 0**（`grep -c "border" web/ui.css` 中容器类应为 0）。
- 每个面板内**高对比强调块 ≤1**。
- 表面阶必须**单调**：light 单调递减（100→93.6），dark 单调递增（L\*5.2→20.9，现 `--bg/--surface/--surface-2/--surface-3` 已单调，可直接沿用）。

### 3.5 `tests/contrast_audit.py` 需要同步改（否则会"为了过测试而保留噪声"）

把「所有控件边界 ≥3:1」替换为 5 条新断言：
1. 所有文字对 ≥4.5:1（保留）；
2. **焦点环** ≥3:1 vs 控件填充 **且** vs 页面底；
3. 承重线（白名单：勾选框/单选/开关/节点边框）≥3:1，其余线**必须 ≤1.5:1**（新增"上限"断言，这是本次新增的护栏）；
4. 控件填充 vs 父表面 ΔL\* ≥3（可感知性，非规范要求）；
5. 必须存在 `@media (forced-colors: active)` 兜底块，为无边框控件补 `1px solid CanvasText`。

---

## 4. 风险与局限

1. **forced-colors / 高对比模式是"纯色块"方案的死穴** `[Inference]`：Windows 高对比模式下 `background-color` 常被系统覆盖为 `Canvas`，色块差异归零。必须显式加 `@media (forced-colors: active)` 的边框兜底。本轮未取得该模式的官方规范原文，**待验证**。
2. **低视力可发现性回归**：W3C 虽不强制，但**鼓励**为所有控件勾勒边界以帮助认知障碍用户 `[E1]`。我们的补偿手段是：填充对比 + 始终可见的标签 + 2px 焦点环 + 更大的点击区。若后续收到无障碍反馈，应优先**提高填充对比**而非恢复边框。
3. **浅色主题 1.11:1 的填充在低质量屏/强光下可能"看不见"**：这不会违反 WCAG，但会伤害"可发现性"。缓解：控件填充同时配 `--r-sm` 圆角与 1px `--line-inset`（1.15:1）双保险 —— 注意这仍是"一种边界机制"（内描边），不违反 R1，因为它是填充的边而非独立描边。
4. **证据缺口（必须如实告知下游）**：Fluent 2、Shopify Polaris、Figma UI3、Raycast、Arc、Notion 的**具体 token 数值本轮未取得一手产物**，已标 `[UNVERIFIED]`；`m3.material.io` 站点为客户端渲染且拒绝抓取，M3 数据一律以 **androidx 生成代码 / material-web tokens** 为第一手替代。
5. **二手趋势文不可承重**：本轮检索到的 2025–2026「UI 趋势」文章（含 "Tactile Realism 2026"、"Borderless & Immersive" 等）质量参差、多为 SEO 内容，**未采用为证据**。这本身是一个发现：**2025–2026 关于"边框"的可靠信号只存在于设计系统的产物里，不存在于趋势榜单里。**
6. **Linear 的案例是 2024 年**（`[E16]` 元数据 2024-03-28），不能当作"2025 新趋势"，只能作为"降噪 + 提高密度"的方法论先例。

## 5. 开放问题（需 UI/UX Designer 或用户拍板）

1. **是否引入"高对比主题"旋钮**（Linear 式 base/accent/contrast 三参数）？对我们是最廉价的无障碍升级路径。
2. **CJK 字号阶梯是否重排**？现有 10.5–17px 六档在 13.5px 正文下偏小；若改用 14/13/12 三档 + 行高 1.6，可读性提升但密度下降 —— 需要产品侧确认"密度优先"仍是硬约束。
3. **图谱画布上的节点填充是否也能"去边框"**？按 1.4.11 图形对象条款不能（`--node-border` 3.28:1 是正确做法），但可考虑"白色描边环 + 内部纯色"的 Apple 风格双层结构 —— 需单独做可读性实验。
4. **浅色主题背景 `#e9edf3` 是否换为更中性的灰**？当前略带蓝调，与强调蓝 `#1c4fd6` 同色相，导致"选中态"不够跳。这是色相问题，不是边框问题。
5. **是否需要 `oklch()` 迁移**（Tailwind v4 / Linear 已在用）？收益是可推导的单调明度阶；成本是 `contrast_audit.py` 需支持解析 oklch。

---

### 附：一手产物的本地留档

本研究的抓取物保存在 `docs/research/ui-philosophy/raw/`（W3C/Apple/AndroidX/material-web/Primer/shadcn/Carbon/Atlassian/Geist/Linear/Tailwind 原始文件），可复核上述所有数值。

> 该目录为第三方站点的原始抓取物（版权归各厂商），**不入库**（`.gitignore` 已排除），仅在本地留存用于复核；
> 结论所引用的数值与出处均已写在本文件正文中，不依赖这些原始文件也能复核。
