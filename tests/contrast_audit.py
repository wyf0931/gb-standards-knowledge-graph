#!/usr/bin/env python3
"""WCAG 2.1 对比度审计 v2 — 国家标准知识图谱 WebUI（两套主题）

规范：docs/DESIGN.md（v2「色块优先 / Tonal Surfaces」）
v1 的「交互控件必须有 3:1 边框」红线已作废（W3C 1.4.11 只约束「无其它视觉提示的」边界；
按钮/输入/下拉/分段/胶囊有文字、图标、占位符 + 填充，边界不是必需）。

门禁口径（任一失败 → 退出码 1）：
  A. 文本       >= 4.5:1   (WCAG 1.4.3)
  B. 非文本下界 >= 3.0:1   (WCAG 1.4.11: 焦点环 / 选中环 / 节点描边 / 状态形状线)
  C. 非文本上界 <= 1.5:1   (v2 新增: 装饰线/内描边/滚动条滑块必须"看不见"，
                            禁止 1.5–3:1 的中间带噪声)
  D. 可感知性   ΔL* >= 阈值 (非规范性: 控件填充 vs 父表面的明度差，
                            用 CIE L* 而非对比度，ΔE/ΔL 更贴近"看得出是一个色块")
  E. 兜底块      web/ui.css 必须存在 @media (forced-colors: active) 且含
                 border: 1px solid CanvasText 与选择器白名单
  F. 格式约束    · tokens.css 的颜色令牌只允许 #hex / rgba()（不可 color-mix / oklch）
                 · ui.css / style.css 零字面色值（无 #hex / rgba()）
  G. 噪声预算（硬门禁）：N1 容器边框白名单（白名单 = 显式选择器列表，不按值匹配）、
     N8 字距=0。任一越界 → 明确 FAIL 行 + 退出码 1。
     注（2027-01-01，依据 QA v2 独立复核 Minor①）：N1 由「信息项」升格为阻塞项，
     与 docs/DESIGN.md §1.3 N1「容器边框数 = 0」一致。
     注（2027-01-01，依据 QA v2 第 2 轮 O1）：N1 为**选择器级**判定——逗号选择器
     按 `,` 拆分后要求**每个片段**都被白名单放行，否则整条声明计入 N1 越界
     （CSS 声明对选择器列表内所有选择器生效，不允许借白名单片段掩护容器）。

数据源：直接解析 web/tokens.css 的 :root[data-theme="light"] / :root[data-theme="dark"]
        两个块（单一事实源，脚本内不硬编码颜色）。半透明令牌按「叠在指定底色上」
        做 alpha 合成后再计算。
用法：
    python3 tests/contrast_audit.py            # markdown 表到 stdout
    python3 tests/contrast_audit.py --json     # 附带机器可读 JSON
退出码：0 = 全部门禁 PASS；1 = 存在 FAIL
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS_CANDIDATES = (ROOT / "web" / "tokens.css", ROOT / "web" / "style.css")
CSS = next((p for p in CSS_CANDIDATES if p.exists()), CSS_CANDIDATES[-1])
UI_CSS = ROOT / "web" / "ui.css"
STYLE_CSS = ROOT / "web" / "style.css"

# 门禁类别 → 中文标签
KIND_CN = {
    "text": "文本",
    "non-text": "非文本",
    "upper": "上限(非承重线)",
    "delta": "可感知性 ΔL*",
    "info": "信息项",
    "format": "格式错误",
}


# ---------------------------------------------------------------- 解析令牌
def parse_theme_blocks(css: str) -> dict[str, dict[str, str]]:
    """抽取 :root[data-theme="light"] 与 :root[data-theme="dark"] 两个块的 --token 值。"""

    themes: dict[str, dict[str, str]] = {}
    for theme in ("light", "dark"):
        pattern = r':root\[data-theme="' + theme + r'"\]\s*\{(.*?)\n\}'
        m = re.search(pattern, css, flags=re.S)
        if not m:
            raise SystemExit(f"未在 {CSS} 找到 :root[data-theme={theme}] 块")
        block = m.group(1)
        toks = {}
        for name, value in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block):
            toks[name] = value.strip()
        themes[theme] = toks
    return themes


# ---------------------------------------------------------------- 颜色数学
def parse_color(value: str) -> tuple[int, int, int, float]:
    value = value.strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", value)
    if m:
        h = m.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
    m = re.fullmatch(r"#([0-9a-fA-F]{3})", value)
    if m:
        h = m.group(1)
        return int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16), 1.0
    m = re.fullmatch(
        r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+)\s*)?\)", value
    )
    if m:
        r, g, b = (int(float(m.group(i))) for i in (1, 2, 3))
        a = float(m.group(4)) if m.group(4) is not None else 1.0
        return r, g, b, a
    raise ValueError(f"无法解析颜色: {value!r}")


def composite(fg: tuple[int, int, int, float], bg: tuple[int, int, int, float]) -> tuple[int, int, int, float]:
    """把半透明前景叠在不透明底色上。"""
    a = fg[3]
    return (
        round(fg[0] * a + bg[0] * (1 - a)),
        round(fg[1] * a + bg[1] * (1 - a)),
        round(fg[2] * a + bg[2] * (1 - a)),
        1.0,
    )


def _lin(c: int) -> float:
    s = c / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def rel_luminance(rgb: tuple[int, int, int, float]) -> float:
    r, g, b = (c for c in rgb[:3])
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def lstar(rgb: tuple[int, int, int, float]) -> float:
    """CIE L*（sRGB → 线性 → Y → L*，白点 Yn=1）。"""
    y = rel_luminance(rgb)
    return 116.0 * (y ** (1 / 3)) - 16.0 if y > 216 / 24389 else (24389 / 27) * y


def contrast(fg: tuple[int, int, int, float], bg: tuple[int, int, int, float]) -> float:
    l1, l2 = rel_luminance(fg), rel_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def to_hex(rgb: tuple[int, int, int, float]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


# ---------------------------------------------------------------- 审计清单
# 行格式：(场景, fg, bg, overlay, 阈值, kind)
#   kind = "text"      → ratio >= thr
#   kind = "non-text"  → ratio >= thr
#   kind = "upper"     → ratio <= thr（非承重线必须足够淡）
#   kind = "delta"     → |ΔL*| >= thr（非规范性可感知性）
#   kind = "info"      → 仅报告
def pairs_for(theme: str) -> list[tuple]:
    T: list[tuple] = []

    def add(name, fg, bg, thr, kind="text", overlay=None):
        T.append((name, fg, bg, overlay, thr, kind))

    # ============ A. 文本 >= 4.5:1 ============
    # 正文 vs 页面底 / 面板 / 内嵌井 / 控件填充 / 控件悬停 / 画布
    for bg in ("--bg", "--surface", "--surface-2", "--ctl-bg", "--ctl-bg-hover", "--canvas"):
        add(f"正文 vs {bg} (--text / {bg})", "--text", bg, 4.5)
    # 次要文字
    for bg in ("--bg", "--surface", "--surface-2", "--ctl-bg", "--ctl-bg-hover", "--canvas"):
        add(f"次要文字 vs {bg} (--text-muted / {bg})", "--text-muted", bg, 4.5)
    # 弱文字（占位符）
    for bg in ("--surface", "--bg", "--ctl-bg"):
        add(f"弱文字/占位符 vs {bg} (--text-subtle / {bg})", "--text-subtle", bg, 4.5)
    # 强调正文 / 标题
    add("强调正文 vs 面板 (--text-strong / --surface)", "--text-strong", "--surface", 4.5)
    # 主按钮文字（实心强调底）：--text-inverse 与 --accent-contrast 双保险
    for fg in ("--text-inverse", "--accent-contrast"):
        for bg in ("--accent", "--accent-hover", "--accent-strong"):
            add(f"主按钮文字 vs {bg} ({fg} / {bg})", fg, bg, 4.5)
    # 强调色（眉标/链接/加载文字）
    for bg in ("--surface", "--bg", "--canvas", "--ctl-bg"):
        add(f"强调色 vs {bg} (--accent / {bg})", "--accent", bg, 4.5)
    # 选中项（accent-soft 淡底）
    for bg in ("--surface", "--bg"):
        add(f"选中项文字 vs 选中底 (--accent-strong / --accent-soft→{bg})",
            "--accent-strong", bg, 4.5, overlay="--accent-soft")
        add(f"选中项副文 vs 选中底 (--text-muted / --accent-soft→{bg})",
            "--text-muted", bg, 4.5, overlay="--accent-soft")
    # 选中项悬停
    add("选中项悬停文字 vs 选中悬停底 (--accent-strong / --accent-soft-hover→--surface)",
        "--accent-strong", "--surface", 4.5, overlay="--accent-soft-hover")
    add("选中项悬停副文 vs 选中悬停底 (--text-muted / --accent-soft-hover→--surface)",
        "--text-muted", "--surface", 4.5, overlay="--accent-soft-hover")
    # 分段激活片
    add("分段激活文字 vs 激活片 (--text-strong / --ctl-active-bg)", "--text-strong", "--ctl-active-bg", 4.5)
    add("分段静止文字 vs 轨道 (--text-muted / --ctl-bg)", "--text-muted", "--ctl-bg", 4.5)
    # 语义色
    for tok, label in (("--success", "成功"), ("--warn", "警告"), ("--danger", "危险")):
        add(f"{label}色 vs 面板 ({tok} / --surface)", tok, "--surface", 4.5)
    add("危险色 vs 画布（致命覆盖层） (--danger / --canvas)", "--danger", "--canvas", 4.5)
    add("错误 toast 文字 vs 错误底 (--danger / --danger-soft→--canvas)",
        "--danger", "--canvas", 4.5, overlay="--danger-soft")
    add("错误 toast 文字 vs 错误底 (--danger / --danger-soft→--surface)",
        "--danger", "--surface", 4.5, overlay="--danger-soft")
    # 画布内容
    add("节点标签 vs 画布 (--node-label / --canvas)", "--node-label", "--canvas", 4.5)
    add("边标签 vs 画布 (--edge-label / --canvas)", "--edge-label", "--canvas", 4.5)
    # 类型徽标 ×5
    for tok, label in (
        ("--node-standard", "国家标准"),
        ("--node-organization", "机构"),
        ("--node-draft-unit", "起草单位"),
        ("--node-person", "起草人"),
        ("--node-ics", "ICS 分类"),
    ):
        add(f"类型徽标文字 vs {label}色 (--text-inverse / {tok})", "--text-inverse", tok, 4.5)

    # ============ B. 非文本下界 >= 3.0:1 ============
    for bg in ("--surface", "--bg", "--ctl-bg", "--ctl-bg-hover", "--canvas"):
        add(f"焦点环 vs {bg} (--focus / {bg})", "--focus", bg, 3.0, "non-text")
    for bg in ("--surface", "--bg"):
        add(f"主按钮填充 vs {bg} (--accent / {bg})", "--accent", bg, 3.0, "non-text")
    add("选中环 vs 画布 (--selection-ring / --canvas)", "--selection-ring", "--canvas", 3.0, "non-text")
    add("节点描边 vs 画布 (--node-border / --canvas)", "--node-border", "--canvas", 3.0, "non-text")
    # 状态形状线（保留项：checkbox/radio/switch 或未来自绘控件）
    for bg in ("--surface", "--bg", "--ctl-bg", "--surface-2"):
        add(f"状态形状线 vs {bg} (--line-strong / {bg})", "--line-strong", bg, 3.0, "non-text")

    # ============ C. 非文本上界 <= 1.5:1（v2 新增：禁止中间带噪声）============
    for bg in ("--surface", "--surface-2", "--ctl-bg", "--bg"):
        add(f"装饰线 vs {bg} (--line-decor / {bg})", "--line-decor", bg, 1.5, "upper")
    for bg in ("--surface", "--surface-2", "--ctl-bg", "--ctl-active-bg"):
        add(f"内描边 vs {bg} (--line-inset / {bg})", "--line-inset", bg, 1.5, "upper")
    for bg in ("--surface", "--bg"):
        add(f"滚动条滑块 vs {bg} (--scroll-thumb / {bg})", "--scroll-thumb", bg, 1.5, "upper")

    # ============ D. 可感知性 ΔL*（非规范性）============
    add("控件填充 vs 面板 (--ctl-bg / --surface) ΔL*>=4", "--ctl-bg", "--surface", 4.0, "delta")
    add("控件填充 vs 内嵌井 (--ctl-bg / --surface-2) ΔL*>=3", "--ctl-bg", "--surface-2", 3.0, "delta")
    add("控件悬停 vs 控件填充 (--ctl-bg-hover / --ctl-bg) ΔL*>=2.5", "--ctl-bg-hover", "--ctl-bg", 2.5, "delta")
    add("分段激活片 vs 轨道 (--ctl-active-bg / --ctl-bg) ΔL*>=4", "--ctl-active-bg", "--ctl-bg", 4.0, "delta")
    add("页面上的控件填充 vs 页面底 (--ctl-bg-on-page / --bg) ΔL*>=4", "--ctl-bg-on-page", "--bg", 4.0, "delta")
    add("内嵌井 vs 面板 (--surface-2 / --surface) ΔL*>=2", "--surface-2", "--surface", 2.0, "delta")
    add("面板 vs 页面底 (--surface / --bg) ΔL*>=3", "--surface", "--bg", 3.0, "delta")

    # ============ G. 信息项（不计门禁）============
    add("画布 vs 面板 (--canvas / --surface)", "--canvas", "--surface", 3.0, "info")
    add("画布 vs 页面底 (--canvas / --bg)", "--canvas", "--bg", 3.0, "info")
    add("页面底 vs 面板 (--bg / --surface)", "--bg", "--surface", 3.0, "info")
    return T


def resolve(tokens: dict[str, str], ref: str) -> tuple[int, int, int, float]:
    return parse_color(tokens[ref] if ref.startswith("--") else ref)


def _status(ratio: float, thr: float, kind: str) -> str:
    if kind == "text" or kind == "non-text":
        return "PASS" if ratio >= thr else "FAIL"
    if kind == "upper":
        return "PASS" if ratio <= thr else "FAIL"
    if kind == "delta":
        return "PASS" if ratio >= thr else "FAIL"
    return "INFO"


def audit(theme: str, tokens: dict[str, str]) -> list[dict]:
    rows = []
    for name, fg_ref, bg_ref, overlay_ref, thr, kind in pairs_for(theme):
        try:
            fg = resolve(tokens, fg_ref)
            bg = resolve(tokens, bg_ref)
            ov = resolve(tokens, overlay_ref) if overlay_ref else None
        except ValueError as exc:
            # F：令牌写成了解析器不认识的格式（color-mix / oklch / 缺值…）
            #     必须是一条明确的 FAIL，而不是静默跳过。
            rows.append(
                {
                    "theme": theme,
                    "name": name,
                    "fg_token": fg_ref,
                    "fg_hex": "—",
                    "bg_token": bg_ref,
                    "bg_hex": "—",
                    "overlay": overlay_ref,
                    "threshold": thr,
                    "kind": "format",
                    "ratio": None,
                    "delta_l": None,
                    "status": "FAIL",
                    "issue": str(exc),
                }
            )
            continue
        overlay_used = None
        if ov is not None:
            bg = composite(ov, bg)
            overlay_used = overlay_ref
        # 半透明前景（--line-inset / --node-border / --scroll-thumb）叠到底色上再算
        if fg[3] < 1.0:
            fg = composite(fg, bg)
        row = {
            "theme": theme,
            "name": name,
            "fg_token": fg_ref,
            "fg_hex": to_hex(fg),
            "bg_token": bg_ref,
            "bg_hex": to_hex(bg),
            "overlay": overlay_used,
            "threshold": thr,
            "kind": kind,
        }
        if kind == "delta":
            dl = round(abs(lstar(fg) - lstar(bg)), 1)
            row.update({"ratio": None, "delta_l": dl, "status": _status(dl, thr, kind)})
        else:
            ratio = round(contrast(fg, bg), 2)
            row.update({"ratio": ratio, "delta_l": None, "status": _status(ratio, thr, kind)})
        rows.append(row)
    return rows


# ---------------------------------------------------------------- F. 格式约束
# 颜色令牌：值里出现 #hex / rgb[a]( / color-mix / oklch / hsl 就必须能被 parse_color 解析
COLORISH = re.compile(r"(#[0-9a-fA-F]{3,8}|rgba?\(|color-mix\(|oklch\(|hsla?\()")
LITERAL_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(")


def check_token_formats(themes: dict[str, dict[str, str]]) -> list[dict]:
    """F-1：tokens.css 颜色只允许 #hex / rgba()（脚本解析能力边界，越界即 FAIL）。"""
    problems = []
    for theme, toks in themes.items():
        for name, val in toks.items():
            if not COLORISH.match(val):
                continue
            try:
                parse_color(val)
            except ValueError as exc:
                problems.append(
                    {
                        "theme": theme,
                        "name": name,
                        "value": val,
                        "issue": f"颜色令牌格式不受支持（读不出对比度）：{exc}",
                    }
                )
    return problems


def check_no_literal_colors(paths: list[Path]) -> list[dict]:
    """F-2：组件层 / 外壳层零字面色值。"""
    problems = []
    for path in paths:
        if not path.exists():
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            m = LITERAL_COLOR.search(line)
            if m:
                problems.append(
                    {
                        "file": str(path.relative_to(ROOT)),
                        "line": lineno,
                        "match": m.group(0),
                        "text": line.strip(),
                    }
                )
    return problems


# ---------------------------------------------------------------- E. 兜底块
REQUIRED_FORCED_SELECTORS = (
    ".ui-btn",
    ".ui-field",
    ".ui-select",
    ".ui-segmented",
    ".ui-chip",
    ".ui-kbd",
    ".ui-dock",
    ".ui-tooltip",
    ".ui-toast",
    ".ui-hint",
    ".ui-badge",
    ".ui-list-item.is-active",
    ".ui-segmented__item.active",
)


def check_forced_colors(ui_css_path: Path = UI_CSS) -> dict:
    """E：高对比模式兜底块必须存在且内容完整。"""
    if not ui_css_path.exists():
        return {"ok": False, "issue": f"{ui_css_path} 不存在", "missing": []}
    css = ui_css_path.read_text(encoding="utf-8")
    start = css.find("@media (forced-colors: active)")
    if start < 0:
        return {"ok": False, "issue": "缺少 @media (forced-colors: active) 块", "missing": []}
    # 括号配平取出整块
    brace = css.find("{", start)
    depth, i = 0, brace
    while i < len(css):
        if css[i] == "{":
            depth += 1
        elif css[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    block = css[brace : i + 1]
    missing = [s for s in REQUIRED_FORCED_SELECTORS if s not in block]
    has_border = "border: 1px solid CanvasText" in block
    ok = has_border and not missing
    issue = []
    if not has_border:
        issue.append("块内缺少 `border: 1px solid CanvasText`")
    if missing:
        issue.append("选择器白名单缺失: " + ", ".join(missing))
    return {"ok": ok, "issue": "；".join(issue) or "OK", "missing": missing,
            "has_border": has_border, "block_lines": block.count("\n") + 1}


# ---------------------------------------------------------------- G. 噪声预算
def _strip_comments(css: str) -> str:
    """移除注释但保留行数（便于按行号报告）。"""
    return re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), css, flags=re.S)


BORDER_DECL = re.compile(
    r"(?:^|[;{])\s*(border(?:-(?:top|right|bottom|left))?(?:-(?:width|color|style))?)\s*:\s*([^;}]+)"
)

# N1 白名单（docs/DESIGN.md §1.3 / §5.3）：**显式选择器列表**，不按值匹配。
#   selector → 该选择器下允许的 border 属性集合（None = 任意方向/子属性）
N1_WHITELIST: dict[str, frozenset[str] | None] = {
    # ① 分区顶部装饰分隔线（只画一次，--line-decor ≤1.5:1）
    ".ui-section": frozenset(
        {"border-top", "border-top-width", "border-top-color", "border-top-style"}
    ),
    # ② 加载指示环（图形对象，不是容器边框）
    ".ui-loading::before": None,
}
N1_FORCED_BLOCK = "@media (forced-colors: active)"


def _rule_index(css: str) -> list[dict]:
    """为每个 `{...}` 规则块建索引：选择器、@rule 链、字符区间。"""
    rules: list[dict] = []
    stack: list[int] = []
    seg = 0
    for i, ch in enumerate(css):
        if ch == "{":
            selector = css[seg:i].strip()
            chain = tuple(rules[j]["selector"] for j in stack) + (selector,)
            rules.append({"selector": selector, "chain": chain, "open": i, "close": len(css)})
            stack.append(len(rules) - 1)
            seg = i + 1
        elif ch == "}":
            if stack:
                rules[stack.pop()]["close"] = i
            seg = i + 1
        elif ch == ";" and stack:
            seg = i + 1
    return rules


def _scope_for(rules: list[dict], pos: int) -> dict | None:
    """返回覆盖 pos 的最内层规则块。"""
    best = None
    for r in rules:
        if r["open"] <= pos < r["close"] and (best is None or r["open"] > best["open"]):
            best = r
    return best


def check_noise_budget() -> dict:
    """N1 容器边框白名单（硬门禁）/ N8 字距=0（硬门禁）。"""
    out: dict = {
        "n1_ok": True,
        "n1_violations": [],
        "n1_whitelisted": [],
        "n1_forced_colors": 0,
        "n8_ok": True,
        "n8_letter_spacing": [],
    }
    if not UI_CSS.exists():
        return out
    raw = UI_CSS.read_text(encoding="utf-8")
    css = _strip_comments(raw)
    rules = _rule_index(css)

    for m in BORDER_DECL.finditer(css):
        prop, value = m.group(1), m.group(2).strip()
        if value in ("0", "0px", "none"):
            continue
        lineno = css.count("\n", 0, m.start()) + 1
        scope = _scope_for(rules, m.start())
        selector = " ".join(scope["selector"].split()) if scope else ""
        chain = scope["chain"] if scope else ()
        entry = {
            "line": lineno,
            "selector": selector,
            "prop": prop,
            "decl": f"{prop}: {value}",
            "value": value,
        }
        # 白名单③：@media (forced-colors: active) 块内（系统高对比模式恢复边界）
        if any(N1_FORCED_BLOCK in s for s in chain):
            out["n1_forced_colors"] += 1
            continue
        # 白名单①②：显式选择器列表（不按值匹配）
        # 选择器级判定（QA v2 第 2 轮 O1）：逗号选择器按 `,` 拆分，**全部片段**都
        # 被白名单放行才豁免；任一片段越界 → 整条声明计入 N1 越界（声明对列表内
        # 所有选择器生效，禁止用 `.ui-card, .ui-section{border-top:…}` 借道绕过）。
        parts = [" ".join(p.split()) for p in selector.split(",") if p.strip()]
        entry["selectors"] = parts
        offenders: list[str] = []
        if not parts:
            offenders.append("无法定位该声明的选择器")
        for part in parts:
            if part not in N1_WHITELIST:
                offenders.append(f"`{part}` 不在 N1 白名单内（容器边框数必须为 0）")
                continue
            allowed = N1_WHITELIST[part]
            if allowed is not None and prop not in allowed:
                offenders.append(f"`{part}` 白名单仅允许 {sorted(allowed)}，不允许 `{prop}`")
        if not offenders:
            out["n1_whitelisted"].append(entry)
            continue
        entry["reason"] = "；".join(offenders)
        out["n1_violations"].append(entry)
    out["n1_ok"] = not out["n1_violations"]

    # N8：web/*.css 里 letter-spacing 只允许 0
    for path in sorted(ROOT.joinpath("web").glob("*.css")):
        for lineno, line in enumerate(_strip_comments(path.read_text(encoding="utf-8")).splitlines(), 1):
            for m in re.finditer(r"letter-spacing\s*:\s*([^;}]+)", line):
                val = m.group(1).strip()
                ok = re.fullmatch(r"0(?:\.0+)?(?:px|em|rem)?", val) is not None
                out["n8_letter_spacing"].append(
                    {"file": path.name, "line": lineno, "value": val, "ok": ok}
                )
                if not ok:
                    out["n8_ok"] = False
    return out


# ---------------------------------------------------------------- 调色板统计
def palette_stats(tokens: dict[str, str]) -> dict:
    """客观调色板指标：唯一颜色数、色相分布、背景平均相对亮度、饱和度。"""
    import colorsys

    colors = {}
    unparseable: list[str] = []
    for name, val in tokens.items():
        try:
            rgb = parse_color(val)
        except ValueError:
            # 只登记「看起来是颜色」却解析不出的令牌（color-mix / oklch…）；
            # 尺寸/时长/阴影等非颜色令牌静默跳过。
            if COLORISH.match(val.strip()):
                unparseable.append(name)
            continue
        if rgb[3] < 1.0:
            continue
        colors[name] = rgb
    hues, sats = [], []
    for rgb in colors.values():
        h, _light, s = colorsys.rgb_to_hls(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
        hues.append(round(h * 360))
        sats.append(s)
    bg_tokens = ["--bg", "--surface", "--surface-2", "--ctl-bg", "--ctl-bg-hover",
                 "--ctl-active-bg", "--canvas", "--canvas-2"]
    bgs = {}
    for t in bg_tokens:
        if t not in tokens:
            continue
        try:
            bgs[t] = round(rel_luminance(parse_color(tokens[t])), 4)
        except ValueError:
            if COLORISH.match(tokens[t].strip()):
                unparseable.append(t)  # 不可解析（color-mix / oklch…）→ 由 kind="format" 报错
            continue
    mean_bg_l = sum(bgs.values()) / len(bgs) if bgs else 0.0
    hue_buckets: dict[str, int] = {}
    for h in hues:
        if h < 15 or h >= 345:
            k = "red(345-15)"
        elif h < 45:
            k = "orange(15-45)"
        elif h < 70:
            k = "yellow(45-70)"
        elif h < 165:
            k = "green(70-165)"
        elif h < 200:
            k = "cyan(165-200)"
        elif h < 255:
            k = "blue(200-255)"
        elif h < 300:
            k = "purple(255-300)"
        else:
            k = "magenta(300-345)"
        hue_buckets[k] = hue_buckets.get(k, 0) + 1
    return {
        "unique_opaque_colors": len(colors),
        "mean_saturation": round(sum(sats) / len(sats), 3) if sats else 0.0,
        "max_saturation": round(max(sats), 3) if sats else 0.0,
        "bg_luminance": bgs,
        "mean_bg_luminance": round(mean_bg_l, 4),
        "unparseable": sorted(set(unparseable)),
        "hue_buckets": dict(sorted(hue_buckets.items(), key=lambda kv: -kv[1])),
    }


# ---------------------------------------------------------------- 主流程
def main() -> int:
    css = CSS.read_text(encoding="utf-8")
    print(f"<!-- 令牌来源：{CSS.relative_to(ROOT)} -->")
    themes = parse_theme_blocks(css)
    all_rows: list[dict] = []
    stats = {}
    for theme in ("light", "dark"):
        try:
            rows = audit(theme, themes[theme])
            stats[theme] = palette_stats(themes[theme])
        except ValueError as exc:
            # 兜底（Minor②）：任何不可解析令牌都以结构化 FAIL 结束，禁止 Traceback
            print('## 令牌格式门禁（kind="format"）')
            print("")
            print(f'- FAIL kind="format" [{theme}] 审计中断：{exc}')
            print("- 退出码 1（未抛 Traceback；请修正 tokens.css 的令牌格式后重跑）")
            return 1
        all_rows.extend(rows)

    light_keys, dark_keys = set(themes["light"]), set(themes["dark"])
    only_light = sorted(light_keys - dark_keys)
    only_dark = sorted(dark_keys - light_keys)

    token_format_problems = check_token_formats(themes)
    literal_color_hits = check_no_literal_colors([UI_CSS, STYLE_CSS])
    forced = check_forced_colors()
    noise = check_noise_budget()

    out = []
    out.append("## 令牌对称性")
    out.append("")
    out.append(f"- light 令牌数：{len(light_keys)}；dark 令牌数：{len(dark_keys)}")
    out.append(f"- 仅 light 定义：{only_light or '无'}")
    out.append(f"- 仅 dark 定义：{only_dark or '无'}")
    out.append("")
    out.append("## 对比度明细（v2 门禁：文本 ≥4.5 / 非文本 ≥3 / 非承重线 ≤1.5 / ΔL*）")
    out.append("")
    out.append("| 主题 | 场景 | 前景 | 背景(合成后) | 对比度 | ΔL* | 阈值 | 结果 | 类别 |")
    out.append("|---|---|---|---|---:|---:|---:|---|---|")
    for r in all_rows:
        ratio = f"{r['ratio']:.2f}:1" if r["ratio"] is not None else "—"
        dl = f"{r['delta_l']:.1f}" if r["delta_l"] is not None else "—"
        thr = (
            "—"
            if r["kind"] == "format"
            else f"{'>=' if r['kind'] in ('text', 'non-text', 'delta') else ('<=' if r['kind'] == 'upper' else '')}{r['threshold']:.1f}"
        )
        out.append(
            f"| {r['theme']} | {r['name']} | {r['fg_hex']} ({r['fg_token']}) | {r['bg_hex']} ({r['bg_token']}"
            + (f" + {r['overlay']}" if r["overlay"] else "")
            + f") | {ratio} | {dl} | {thr} | {r['status']} | {KIND_CN[r['kind']]} |"
        )
    out.append("")

    # 失败分组
    def fails(kind):
        return [r for r in all_rows if r["kind"] == kind and r["status"] == "FAIL"]

    text_fail, nontext_fail = fails("text"), fails("non-text")
    upper_fail, delta_fail = fails("upper"), fails("delta")
    format_fail = fails("format")
    noise_unparseable = sorted(
        set(stats["light"].get("unparseable", []) + stats["dark"].get("unparseable", []))
    )

    # F-1 结构化输出（Minor②）：不可解析令牌必须是一条 kind="format" 的 FAIL，不得抛 Traceback
    out.append('## 令牌格式门禁（kind="format"）')
    out.append("")
    if not (token_format_problems or format_fail):
        out.append('- PASS kind="format"（0 条不可解析令牌）')
    for p in token_format_problems:
        out.append(
            f'- FAIL kind="format" [tokens.css·{p["theme"]}] `{p["name"]}` = {p["value"]} — {p["issue"]}'
        )
    for r in format_fail:
        out.append(
            f'- FAIL kind="format" [审计行·{r["theme"]}] {r["name"]} — {r.get("issue")}'
        )
    if noise_unparseable:
        out.append(
            f"- NOTE 调色板统计跳过不可解析令牌 {len(noise_unparseable)} 个"
            f"（{', '.join('`' + n + '`' for n in noise_unparseable)}；已由上方 kind=\"format\" 断言覆盖）"
        )
    out.append("")
    out.append("## 结构与格式门禁")
    out.append("")
    out.append(f"- F-1 令牌颜色格式（仅 #hex / rgba）：{'PASS' if not token_format_problems else 'FAIL'}")
    for p in token_format_problems:
        out.append(f"  - [{p['theme']}] {p['name']} = {p['value']} — {p['issue']}")
    out.append(f"- F-2 ui.css/style.css 零字面色值：{'PASS' if not literal_color_hits else 'FAIL'}"
               f"（命中 {len(literal_color_hits)}）")
    for p in literal_color_hits[:10]:
        out.append(f"  - {p['file']}:{p['line']} {p['match']} ← `{p['text']}`")
    out.append(f"- E forced-colors 兜底块：{'PASS' if forced['ok'] else 'FAIL'} — {forced['issue']}")
    out.append(
        f"- G(N1) 容器边框白名单（硬门禁）：{'PASS' if noise['n1_ok'] else 'FAIL'}"
        f"，白名单 {len(noise['n1_whitelisted'])} 条（显式选择器：`"
        + "` / `".join(N1_WHITELIST)
        + f"`） + forced-colors 块内 {noise['n1_forced_colors']} 条，越界 {len(noise['n1_violations'])} 条"
    )
    for h in noise["n1_violations"]:
        out.append(
            f"  - FAIL kind=\"N1\" ui.css:{h['line']} 选择器 `{h.get('selector') or '?'}` `{h['decl']}`"
            + (f"（{h['reason']}）" if h.get("reason") else "")
        )
    out.append(
        f"- G(N8) letter-spacing 仅 0（硬门禁）：{'PASS' if noise['n8_ok'] else 'FAIL'}"
        f"（共 {len(noise['n8_letter_spacing'])} 条声明）"
    )
    for h in noise["n8_letter_spacing"]:
        if not h["ok"]:
            out.append(f"  - FAIL kind=\"N8\" {h['file']}:{h['line']} `letter-spacing: {h['value']}`")
    out.append("")

    out.append("## 调色板客观指标")
    out.append("")
    out.append("| 指标 | light | dark |")
    out.append("|---|---:|---:|")
    for key in ("unique_opaque_colors", "mean_saturation", "max_saturation", "mean_bg_luminance"):
        out.append(f"| {key} | {stats['light'][key]} | {stats['dark'][key]} |")
    for theme in ("light", "dark"):
        out.append(f"| {theme} 背景亮度 | {json.dumps(stats[theme]['bg_luminance'])} |")
    out.append(f"| light 色相分布 | {json.dumps(stats['light']['hue_buckets'], ensure_ascii=False)} | |")
    out.append(f"| dark 色相分布 | {json.dumps(stats['dark']['hue_buckets'], ensure_ascii=False)} | |")
    out.append("")

    out.append("## 汇总")
    out.append("")
    out.append(f"- 文本项：{sum(1 for r in all_rows if r['kind']=='text')} 条，FAIL {len(text_fail)} 条")
    out.append(f"- 非文本下界：{sum(1 for r in all_rows if r['kind']=='non-text')} 条，FAIL {len(nontext_fail)} 条")
    out.append(f"- 非文本上界（非承重线 ≤1.5）：{sum(1 for r in all_rows if r['kind']=='upper')} 条，FAIL {len(upper_fail)} 条")
    out.append(f"- 可感知性 ΔL*：{sum(1 for r in all_rows if r['kind']=='delta')} 条，FAIL {len(delta_fail)} 条")
    out.append(f"- 信息项（不计门禁）：{sum(1 for r in all_rows if r['kind']=='info')} 条")
    if format_fail:
        out.append(f"- 令牌格式错误（无法计算）：{len(format_fail)} 条")
    hard_fail = bool(
        text_fail or nontext_fail or upper_fail or delta_fail or format_fail
        or token_format_problems or literal_color_hits or not forced["ok"]
        or not noise["n1_ok"] or not noise["n8_ok"]
    )
    if hard_fail:
        out.append("- **未通过清单**：")
        for r in text_fail + nontext_fail + upper_fail + delta_fail + format_fail:
            if r["kind"] == "format":
                out.append(f"  - [{r['theme']}] {r['name']} — FAIL kind=\"format\" — {r.get('issue')}")
                continue
            val = f"{r['ratio']:.2f}:1" if r["ratio"] is not None else f"ΔL* {r['delta_l']:.1f}"
            out.append(f"  - [{r['theme']}] {r['name']} = {val} (阈值 {r['threshold']})")
        for h in noise["n1_violations"]:
            out.append(
                f"  - [G-N1] ui.css:{h['line']} `{h.get('selector') or '?'}` `{h['decl']}`"
            )
        for h in noise["n8_letter_spacing"]:
            if not h["ok"]:
                out.append(f"  - [G-N8] {h['file']}:{h['line']} `letter-spacing: {h['value']}`")

    print("\n".join(out))
    if "--json" in sys.argv:
        print("\n```json")
        print(
            json.dumps(
                {
                    "spec": "docs/DESIGN.md v2",
                    "rows": all_rows,
                    "stats": stats,
                    "only_light": only_light,
                    "only_dark": only_dark,
                    "token_format_problems": token_format_problems,
                    "literal_color_hits": literal_color_hits,
                    "forced_colors": forced,
                    "noise_budget": noise,
                    "summary": {
                        "text": {"total": sum(1 for r in all_rows if r["kind"] == "text"), "fail": len(text_fail)},
                        "non_text_lower": {"total": sum(1 for r in all_rows if r["kind"] == "non-text"), "fail": len(nontext_fail)},
                        "non_text_upper": {"total": sum(1 for r in all_rows if r["kind"] == "upper"), "fail": len(upper_fail)},
                        "delta_l": {"total": sum(1 for r in all_rows if r["kind"] == "delta"), "fail": len(delta_fail)},
                        "format": {"fail": len(format_fail)},
                        "noise": {
                            "n1_violations": len(noise["n1_violations"]),
                            "n8_violations": sum(1 for h in noise["n8_letter_spacing"] if not h["ok"]),
                        },
                        "exit_code": 1 if hard_fail else 0,
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        print("```")
    return 1 if hard_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
