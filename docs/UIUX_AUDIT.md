# UI/UX 审查报告（UIUX_AUDIT）

> 状态：**已完成（full）** — Verdict: PASS with findings（2 条实证 Major）
> 审查对象：`web/style.css`（light/dark 令牌）、`web/index.html`、`web/app.js`
> 审查日期：2026-12-31
> 模式：full（用户点名要求：对比度实测 + 运行时截图 + 拖拽跟随断言 + 评分卡）

## 1. WCAG 2.1 对比度实测

命令：`.venv/bin/python tests/contrast_audit.py --json`（`uv run` 在本沙箱因 `~/.cache/uv` 权限失败，改用项目 venv 直跑，脚本与参数未改）
退出码：**0**（0 FAIL）。原始输出：`.qa-tmp/contrast.json` / `.qa-tmp/contrast.md`。

### 1.1 汇总

| 主题 | 文本项 (阈值 4.5:1) | 非文本项 (阈值 3.0:1) | 装饰/信息项 (不计门禁) |
|---|---|---|---|
| light | 33 / 33 PASS，0 FAIL | 8 / 8 PASS，0 FAIL | 4 FAIL（装饰性） |
| dark | 33 / 33 PASS，0 FAIL | 8 / 8 PASS，0 FAIL | 4 FAIL（装饰性） |
| 合计 | **66 / 66 PASS，0 FAIL** | **16 / 16 PASS，0 FAIL** | 8 |

上一轮修复的 3 条非文本 FAIL **已复测确认清零**：
- light `--border-strong` vs `--bg`：**3.27:1** PASS（阈值 3.0）
- light `--node-border` vs `--canvas`：**3.28:1** PASS
- dark `--node-border` vs `--canvas`：**3.59:1** PASS

### 1.2 关键非文本项实测值

| 场景 | light | dark | 阈值 | 结果 |
|---|---:|---:|---:|---|
| `--border-strong` / `--bg` | 3.27:1 | 4.19:1 | 3.0 | PASS |
| `--border-strong` / `--surface` | 3.67:1 | 3.85:1 | 3.0 | PASS |
| `--border-strong` / `--surface-2` | 3.41:1 | 3.50:1 | 3.0 | PASS |
| `--node-border` / `--canvas` | 3.28:1 | 3.59:1 | 3.0 | PASS |
| `--focus` / `--surface` | 6.18:1 | 8.24:1 | 3.0 | PASS |
| `--selection-ring` / `--canvas` | 17.91:1 | 16.19:1 | 3.0 | PASS |

### 1.3 文本项余量最紧的 4 条（诊断，非 FAIL）

| 场景 | light | dark |
|---|---:|---:|
| `--text-subtle` / `--bg`（占位符 vs 页面底） | **4.62:1** | 7.30:1 |
| `--text-inverse` / `--node-organization`（机构徽标） | **4.80:1** | 9.66:1 |
| `--text-subtle` / `--surface-2` | 4.83:1 | 6.11:1 |
| `--warn` / `--surface` | **5.02:1** | 9.00:1 |

### 1.4 客观调色板指标

- 令牌对称性：light 67 个 / dark 48 个；dark 未缺任何 light 令牌，仅 light 额外定义了 19 个非颜色令牌（字号 `--fs-*`、间距 `--sp-*`、圆角 `--r-*`、动效 `--dur/--ease`）——即**颜色令牌两主题完全对齐**。
- 唯一不透明色 38 / 38；平均饱和度 0.577 / 0.630；平均背景亮度 0.9125 / 0.0138（light 为默认且底色偏亮中性，不刺眼）。
- 色相分布：blue 23/22 主导，orange 4、red 3、green 3、purple 2、cyan 2/3——语义色（success/warn/danger）色相区分清晰。
- 装饰项 1.05–1.28:1（light）/ 1.06–1.46:1（dark）属于背景层次分离（WCAG 1.4.11 不要求），但**浅主题下层次感偏弱**，计入评分卡扣分。

## 2. 运行时截图与交互态

命令：`CHROME=$HOME/Library/Caches/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-mac-arm64/chrome-headless-shell node tests/uiux_runtime_check.mjs --out .qa-tmp/uiux2 --url http://127.0.0.1:8765/`
服务：本机 **8765** 已有运行中实例（PID 52697，`/api/health` → `{"ok":true,"dataset":"compulsory",...}`）；`bin/ops.sh start -p 8799` 因「服务已在运行」拒绝启动，为不打断共享实例**改用 8765 实测**（同一代码、同一 compulsory 数据集）。
结果：`runtime_check.json` → **`"ok": true`**，10 个步骤全部执行，日志 `.qa-tmp/uiux2.log`。
截图（已落盘）：`docs/audit/uiux2-light.png`、`docs/audit/uiux2-dark.png`、`docs/audit/uiux2-narrow-390.png`；原始 JSON `docs/audit/uiux2-runtime_check.json`。

### 2.1 主题实测

| 项 | light（默认首屏） | dark（切换后） |
|---|---|---|
| body 背景 / 文字 | `rgb(238,242,248)` / `rgb(16,24,40)` | `rgb(11,18,32)` / `rgb(233,239,249)` |
| 画布 / 面板 / 强调 | `#f8fafd` / `#ffffff` / `#1a56db` | `#14203a` / `#121b2d` / `#6aa9ff` |
| 图节点填充（随主题变化） | `rgb(180,83,9)` | `rgb(240,176,63)` |
| `#themeToggle` | `aria-pressed=false`，标签「切换深色主题」 | `aria-pressed=true`，标签「切换亮色主题」 |
| `localStorage` 主题 | 首屏 `null`（默认 light） | 切换后 `"dark"`（持久化生效） |

首屏图：111 节点 / 131 边；初始 `zoom=0.632`（min 0.1 / max 4）；**131/131 条边全部带标签**。

### 2.2 截图客观统计（`tests/uiux_image_stats.py`）

| 截图 | 尺寸 | 平均亮度 | 暗像素(L<0.10) | 亮像素(L>0.50) | 平均饱和度 |
|---|---|---:|---:|---:|---:|
| light 首屏 | 1440×900 | 0.8575 | 1.2% | **92.6%** | 0.367 |
| dark 首屏 | 1440×900 | 0.0390 | 92.6% | 1.5% | 0.464 |
| 390 窄屏 | 780×1688 (2x) | 0.8875 | 1.7% | 93.9% | 0.297 |

→ 「黑黢黢一片」的痛点已消除（默认亮色 92.6% 亮像素、平均亮度 0.86）。

### 2.3 1440×900 布局实测与发现

| 项 | 实测 |
|---|---|
| 左栏 / 画布 / 右栏宽度 | 312 / 772 / 356 px（栏高 834） |
| 节点字号 / 边字号 | **9px / 8px**（低于常规可读下限 12px） |
| body / 面板标题字号 | 13.5px / 10.5px |
| **hint 与 dock 重叠** | **`hintDockOverlap: true`**（hint x 505–891 × y 817–884，dock x 328–584 × y 840–884，重叠约 79×44px）|
| hint 与右侧工具条重叠 | false |

**Verified finding（Major, 实证）**：画布左下角「拖拽跟随」dock 与说明 hint 气泡在 1440×900 下重叠 79×44px（脚本字段 `hintDockOverlap:true`，截图可见 hint 文字压在 dock 右侧边缘）。违反的契约：同一画布内两个常驻浮层不得相互遮挡（脚本自身即以此为断言字段）。
**Verified finding（Major, 实证）**：窄屏 390px 下 `right`（节点详情面板）`display:none`，画布仅剩 144px 宽（左栏 246px 占 63%），用户无法查看节点详情；且 canvas 144px 无法承载图谱阅读。`horizontalOverflow:false`、`topbarOverflow:false`（未出现横向滚动）。

## 3. 拖拽跟随运行时坐标断言

脚本内置 5 组真实 CDP 拖拽（被拖节点位移恒为 `[179.76, 89.88]` px，初始无选中）：

| 场景 | 被拖节点位移 | follower 位移 | 误差 | 判定 |
|---|---|---|---|---|
| 一阶邻居（无选中） | `[179.76, 89.88]` | `[179.76, 89.88]` | 0 | PASS |
| 关闭 | `[179.76, 89.88]` | `[0, 0]` | — | PASS（不跟随） |
| 全部可见 | `[179.76, 89.88]` | `[179.76, 89.88]` | 0 | PASS |
| 一阶邻居（邻居 `ics:43` 已选中） | `[179.76, 89.88]` | `[0, 0]` | — | PASS（选中节点排除） |
| 一阶邻居（被拖节点 + 邻居均选中） | `[179.76, 89.88]` | `[179.76, 89.88]` | 0 | PASS |

- 拖拽结束 `dragging` 类残留：`draggingClassLeft: 0`（5 组均为 0）。
- 选中节点排除逻辑双向验证：仅邻居被选中→不跟随；仅被拖节点选中→邻居仍跟随。
- `FOLLOW_MAX_FOLLOWERS = 8000` 成本护栏存在于 `web/app.js:118`；本次首屏仅 111 节点，未触发上限（**上限分支 UNVERIFIED**：未在 >8000 可见节点的 recommended 数据集上验证）。

## 4. 「是否达到国际顶尖水平」评分卡

评分口径：1=明显缺陷，2=不达标，3=合格，4=良好（接近一线产品），5=顶尖（可比肩 Linear / Figma / Cytoscape 商业产品）。

| # | 维度 | 分数 | 扣分理由（实测依据） |
|---|---|---:|---|
| 1 | 层级对比 | 4 | 字号令牌齐全（17/15/13.5/12.5/11.5/10.5），但 light 下 bg/surface/canvas 层次仅 1.05–1.28:1，卡片边界靠 `--border-strong` 3.27 撑起，层次偏平；面板标题 10.5px 偏小 |
| 2 | 信息密度 | 3 | 左栏「探索节点+视图+热门入口+图层过滤+图例」5 个卡片连续堆叠；画布 131/131 边全部带 8px 标签，中心区标签互相覆盖（截图可见） |
| 3 | 留白节奏 | 3 | **hint 与 dock 重叠 79×44px（`hintDockOverlap:true`）**；右栏空态卡片结束后下方约 500px 空白无引导 |
| 4 | 色彩语义 | 4 | 5 类节点色 + success/warn/danger 语义清晰；但全图有彩色像素 blue 占 94%，机构橙仅 4.5%，视觉单调 |
| 5 | 主题完备性 | 4 | 颜色令牌 38/38 对称、dark 不缺项；切换后 canvas/节点填充/强调色全部随主题变化并持久化；但 19 个非颜色令牌（字号/间距/圆角/动效）仅定义在 light 块，结构不对称 |
| 6 | 状态反馈 | 4 | 拖拽 5 组断言全 PASS、选中环 17.9:1、焦点环 6.2:1、toggle `aria-pressed` 正确、错误 toast 有专用底色 |
| 7 | 空态/加载态 | 3 | 右栏空态文案完整（「从任意节点开始探索」+4 条操作提示），但占据顶部约 320px 后无更多内容；加载态仅文字 `--accent` 无骨架/进度 |
| 8 | 动效 | 3 | `--dur:180ms` + `--ease` 令牌与 `prefers-reduced-motion: reduce` 均存在；但拖拽跟随无缓动、无拖拽「橡皮筋/连线高亮」反馈，仅位移跟随 |
| 9 | 可访问性 | 4 | **WCAG 2.1 AA 文本 66/66、非文本 16/16 全 PASS**；`focus-visible` 覆盖 6 类控件；但画布节点标签 9px/边 8px 低于可读字号，图谱本身无键盘遍历 |
| 10 | 品牌辨识度 | 2 | 默认蓝 `#1a56db` + 通用「标准」图标，无自有视觉资产；图库为通用 Cytoscape 默认观感 |
| | **总分** | **34 / 50** | |

**结论：否（未达国际顶尖水平）；「接近良好 / 一线可用」**——功能与可访问性已达标（对比度 0 FAIL、拖拽跟随 0 误差），但视觉层级偏平、画布标签噪声、窄屏与浮层布局存在实证缺陷，离顶尖仍有明显差距。

### Top 3 扣分项（令牌级可改建议）

1. **画布标签噪声（信息密度/可读性）** — `web/style.css` 的 `--edge-label` 已设 7.25:1，但 `web/app.js` 侧 `cyEdgeFontSize=8px`、131/131 边全标。建议：`--edge-label` 仅用于放大态，默认 `text-opacity: 0`（或 `display:none`），hover/选中时显示；同时把 `--fs-xs:11.5px` 作为画布标签下限（节点 ≥12px），避免 8–9px 文字。
2. **hint 与 dock 重叠（布局）** — `web/style.css` 中 `.canvas-hint` 与 `.follow-dock` 均定位在画布左下；建议将 hint 上移 `bottom: calc(var(--sp-8) + 56px)`（dock 高 44 + 间距 12），或用 `--sp-*` 令牌统一为同一 flex 列容器，杜绝重叠。
3. **浅色层次偏平 + 窄屏可用性** — 提高 light 表面分离：`--canvas: #f8fafd` 与 `--surface: #ffffff` 对比仅 1.05:1，建议 `--bg` 加深到约 `#e6ecf5`、`--canvas` 用 `#f1f5fa`（保持文本对比余量：`--text-subtle` 当前 4.62:1 已是最紧项，勿再降）；窄屏 `max-width:900px` 下将左栏改为可折叠抽屉（默认 0 宽、按钮展开），把画布宽度从 144px 恢复到 ≥ 330px。

## 5. 结论与 UNVERIFIED 清单

- **Verdict（UI/UX）**：**PASS with findings** — 可访问性门禁全绿（WCAG AA 0 FAIL）、主题切换与拖拽跟随运行时全通过；存在 2 条实证 Major（hint/dock 重叠、390px 画布仅 144px 且详情面板隐藏）。
- 未验证 / 未覆盖条件：
  1. `uv run python tests/contrast_audit.py` 未能在沙箱跑（`~/.cache/uv` 权限 `Operation not permitted`），改用 `.venv/bin/python` 直跑同一脚本——**脚本本身逻辑未变**。
  2. 拖拽 `全部可见` 的 `FOLLOW_MAX_FOLLOWERS=8000` 上限分支**未触发**（首屏 111 节点），上限行为 UNVERIFIED。
  3. 390px 下「展开态」（节点详情抽屉）未截图（右栏被 `display:none`，无展开态可拍）。
  4. 未做真实键盘遍历（Tab 顺序）、读屏器与 `prefers-reduced-motion` 运行时实测。
  5. 未做并发/长时间拖拽性能与内存测量。
  6. 服务使用已有 8765 实例（未按指示起 8799），环境差异仅端口。
- 截图证据：`docs/audit/uiux2-light.png`、`docs/audit/uiux2-dark.png`、`docs/audit/uiux2-narrow-390.png`。
