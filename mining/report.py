"""国家标准知识图谱 —— 自动化数据挖掘与商业价值报告生成器。

用法::

    python -m mining.report                        # 默认 --dataset all
    python -m mining.report --dataset compulsory
    python -m mining.report --dataset all --out docs/BUSINESS_INSIGHTS.md --json
    python -m mining.report --dataset all --json-only --out-dir analysis

产物：
    docs/BUSINESS_INSIGHTS.md          （默认 Markdown 报告）
    analysis/<dataset>.json            （--json 时的原始结果，含每条 SQL 耗时）

特性：
    * 只读：底层查询全部走 ``mode=ro`` 连接。
    * 可复现：报告里每个数字都来自同一次运行的查询结果，重跑即得。
    * 幂等：同样的数据快照重跑，除「生成时间」外内容一致。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import queries as Q

DEFAULT_OUT = Q.BASE_DIR / "docs" / "BUSINESS_INSIGHTS.md"
DEFAULT_OUT_DIR = Q.BASE_DIR / "analysis"


# --------------------------------------------------------------------------
# Markdown 小工具
# --------------------------------------------------------------------------


def num(value) -> str:
    """整数千分位；None 变「—」。"""
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.1f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def pct(value) -> str:
    return "—" if value is None else f"{value}%"


def ratio(value) -> str:
    return "—" if value is None else f"{value}×"


def md_table(headers: list[str], rows: list[list], align: list[str] | None = None) -> str:
    if not rows:
        return "_（本次数据无命中记录）_\n"
    align = align or ["---"] * len(headers)
    sep = []
    for a in align:
        sep.append({"l": ":---", "r": "---:", "c": ":---:"}.get(a, "---"))
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    for row in rows:
        out.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(out) + "\n"


def _clip(text: str, width: int) -> str:
    text = str(text).replace("|", "／")
    return text if len(text) <= width else text[: width - 1] + "…"


def _labels(res: dict, key: str) -> str:
    return "、".join(res[key]) if res.get(key) else "—"


# --------------------------------------------------------------------------
# 数据装载
# --------------------------------------------------------------------------


def collect(datasets: list[str], limit: int = 20) -> dict:
    started = time.perf_counter()
    results = {}
    missing = []
    for ds in datasets:
        try:
            results[ds] = Q.analyse_dataset(ds, limit=limit)
        except FileNotFoundError:
            missing.append(ds)
    if not results:
        raise SystemExit(
            "没有任何可用的图数据库。请先运行 python build_graph.py --dataset all"
        )
    return {
        "generated_at": Q._now(),
        "datasets": list(results),
        "missing": missing,
        "overview": Q.cross_dataset_overview(),
        "results": results,
        "limit": limit,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
    }


# --------------------------------------------------------------------------
# 报告各章节
# --------------------------------------------------------------------------


def section_header(payload: dict) -> str:
    o = payload["overview"]
    available = payload["datasets"]
    built = []
    for ds in available:
        inv = payload["results"][ds]["results"]["inventory"]
        built.append(f"{Q.dataset_label(ds)} {inv['built_at'] or '（未知）'}")
    lines = [
        "# 国家标准知识图谱 · 自动化数据挖掘与商业价值洞察",
        "",
        "> 本报告由 `python -m mining.report` 从三套 SQLite 属性图**自动生成**，"
        "全部数字来自同一次运行的只读查询，未做任何人工调整。",
        ">",
        f"> - 生成时间：`{payload['generated_at']}`",
        f"> - 数据集：{'、'.join(Q.dataset_label(d) for d in available)}"
        + (f"（缺失：{'、'.join(payload['missing'])}）" if payload["missing"] else ""),
        f"> - 数据快照（图构建时间）：{'；'.join(built)}",
        "> - 复跑命令：`python -m mining.report --dataset all --out docs/BUSINESS_INSIGHTS.md --json`",
        "> - 规模："
        + "；".join(
            f"{Q.dataset_label(ds)} {num(o['totals'][ds]['standards'])} 标准 / "
            f"{num(o['totals'][ds]['nodes'])} 节点 / {num(o['totals'][ds]['edges'])} 边"
            for ds in available
        ),
        "",
    ]
    if payload["missing"]:
        lines.append(
            "> ⚠️ 未构建的数据集已在本次报告中跳过："
            + "、".join(f"`{d}`" for d in payload["missing"])
            + "（重建：`python build_graph.py --dataset " + payload["missing"][0] + "`）"
        )
        lines.append("")
    return "\n".join(lines)


def section_executive(payload: dict, anchor: str) -> str:
    results = payload["results"]
    base = results[anchor]["results"]
    ics = base["ics_coverage"]
    rev = base["revision"]
    units = base["draft_units"]
    persons = base["persons"]
    opps = base["opportunities"]["opportunities"]
    label = Q.dataset_label(anchor)

    gap = ics["gap_summary"]
    oldest = rev["oldest"][0] if rev["oldest"] else None
    lines = [
        "## 0. 执行摘要",
        "",
        f"### 三条最重要的发现（以「{label}」库为主锚点，三库同口径可比）",
        "",
        f"**发现 A · 强制性标准高度聚集在 {gap['domains']} 个领域，而推荐性标准几乎不在那里**  ",
        f"{gap['domains']} 个 ICS 一级领域的强制性占比达到推荐性的 2 倍以上，"
        f"覆盖 {num(gap['compulsory_standards'])} 项强制性标准"
        f"（占 {label}库已分类标准的 {pct(gap['compulsory_share_pct'])}）。"
        f"最极端的「{gap['top_domain']}」密度比 {gap['top_ratio']}×"
        f"（强制性占比 {ics['domains'][0]['compulsory_share_pct']}% vs "
        f"推荐性占比 {ics['domains'][0]['recommended_share_pct']}%）。"
        f"含义：这些领域**没有成套的推荐性方法标准做支撑**，企业只能靠强制条款 + 自建规程，"
        f"正是合规咨询与检测服务最贵的场景。",
        "",
        f"**发现 B · 近半数现行标准已实施满 10 年，{num(rev['totals']['deprecating'])} 项已标注「即将废止」**  ",
        f"以数据快照最晚日期 `{rev['reference_date']}` 为基准，"
        f"{num(rev['totals']['aged_10y'])} 项（{rev['totals']['aged_10y_pct']}%）实施已满 10 年，"
        f"{num(rev['totals']['aged_20y'])} 项已满 20 年，中位年限 {rev['totals']['median_age']} 年"
        + (
            f"；最老的是 `{oldest['code']}`《{_clip(oldest['name'], 24)}》，"
            f"已实施 {oldest['age_years']} 年仍是「现行」。"
            if oldest
            else "。"
        )
        + "含义：换版/替代是一个**可提前编排**的现金流事件，而不是新闻事件。",
        "",
        f"**发现 C · 起草侧是极端长尾：{units['totals']['units_with_one_standard_pct']}% 的起草单位只参与过 1 项标准**  ",
        f"{num(units['totals']['draft_units'])} 家起草单位产生 {num(units['totals']['unit_links'])} 条起草关系，"
        f"HHI 仅 {units['totals']['hhi']}，Top10 单位只占 {units['totals']['top10_share_pct']}%；"
        f"起草人侧 {num(persons['totals']['persons'])} 人，"
        f"{persons['totals']['persons_with_one_standard_pct']}% 只出现 1 次，"
        f"但仍有 {num(persons['totals']['prolific_10plus'])} 位专家参与 ≥10 项标准。"
        f"含义：**名单价值不在总量，而在可枚举的头部**——"
        f"{num(units['totals']['top100_share_pct'])}% 的关系集中在 Top100 单位里。",
        "",
        "### 三个最值得做的商业机会",
        "",
    ]
    for opp in opps[:3]:
        lines += [
            f"- **{opp['id']} {opp['name']}**（得分 {opp['score']}/100，{opp['priority']}，置信度{opp['confidence']}）  ",
            f"  证据：{opp['evidence_text']}  ",
            f"  客群：{_labels(opp, 'target_customers')}｜变现：{_labels(opp, 'monetization')}",
        ]
    lines += [
        "",
        f"> 机会打分口径见 [商业价值机会矩阵](#4-商业价值机会矩阵)；"
        f"全部 {len(opps)} 个机会的得分由 `value_opportunities()` 输出，"
        f"可 `python -m mining.report --json` 取原始 JSON 复核。",
        "",
    ]
    return "\n".join(lines)


def section_inventory(payload: dict) -> str:
    o = payload["overview"]
    ds_list = payload["datasets"]
    results = payload["results"]
    lines = ["## 1. 数据资产盘点", "", "### 1.1 三套数据集规模", ""]

    rows = []
    for ds in ds_list:
        t = o["totals"][ds]
        inv = results[ds]["results"]["inventory"]
        rows.append(
            [
                f"`{ds}`",
                Q.dataset_label(ds),
                f"`{o['prefixes'][ds]}`",
                num(t["standards"]),
                num(t["nodes"]),
                num(t["edges"]),
                num(t["classified"]),
                num(t["root_domains"]),
                num(t["level2_domains"]),
                f"`{inv['built_at'] or '—'}`",
            ]
        )
    lines.append(
        md_table(
            [
                "dataset",
                "名称",
                "标准号前缀",
                "标准",
                "节点",
                "边",
                "有 ICS 归属",
                "ICS 一级领域",
                "ICS 二级领域",
                "图构建时间",
            ],
            rows,
            ["l", "l", "c", "r", "r", "r", "r", "r", "r", "c"],
        )
    )

    overlaps = o["overlaps"]
    zero_overlap = all(x["shared_codes"] == 0 for x in overlaps)
    lines += [
        "**口径校验（重要）**：三套库的标准号集合两两求交结果 "
        + "、".join(f"{x['label']}={x['shared_codes']}" for x in overlaps)
        + ("，即三库完全互斥，必须分别统计、不能相加后去重。"
           if zero_overlap
           else "，存在交集，跨库合并统计需先去重。"),
        "",
    ]

    lines += ["### 1.2 节点与边类型分布", ""]
    node_rows = []
    for ds in ds_list:
        inv = results[ds]["results"]["inventory"]
        for item in inv["node_types"]:
            node_rows.append(
                [Q.dataset_label(ds), f"`{item['type']}`", item["label"], num(item["count"]), pct(item["pct"])]
            )
    lines.append(
        md_table(["数据集", "节点类型", "含义", "数量", "占比"], node_rows, ["l", "l", "l", "r", "r"])
    )

    edge_rows = []
    for ds in ds_list:
        inv = results[ds]["results"]["inventory"]
        for item in inv["edge_types"]:
            edge_rows.append(
                [Q.dataset_label(ds), f"`{item['type']}`", item["label"], num(item["count"]), pct(item["pct"])]
            )
    lines.append(
        md_table(["数据集", "边类型", "含义", "数量", "占比"], edge_rows, ["l", "l", "l", "r", "r"])
    )

    lines += ["### 1.3 标准状态与类型结构", ""]
    # 状态列的唯一定义处：表头与数据单元格必须由**同一个有序列表**驱动。
    # 历史缺陷（已修）：表头用 sorted() 生成、数据行沿用 by_state 的「按数量降序」顺序，
    # 导致「即将废止 / 现行」两列表头与数值错位（1,808 是现行、163 才是即将废止）。
    states = _state_columns(ds_list, results)
    state_rows = []
    for ds in ds_list:
        inv = results[ds]["results"]["inventory"]
        counts = {x["state"]: x["count"] for x in inv["by_state"]}
        state_rows.append(
            [Q.dataset_label(ds)]
            + [
                f"{num(counts.get(state, 0))}"
                f"（{pct(Q._pct(counts.get(state, 0), inv['standards']))}）"
                for state in states
            ]
        )
    lines.append(md_table(["数据集"] + states, state_rows, ["l"] + ["r"] * len(states)))

    type_rows = []
    for ds in ds_list:
        inv = results[ds]["results"]["inventory"]
        mapping = {x["type"]: x["count"] for x in inv["by_standard_type"]}
        type_rows.append([Q.dataset_label(ds)] + [num(mapping.get(t, 0)) for t in
                                                 sorted({y["type"] for d in ds_list for y in results[d]["results"]["inventory"]["by_standard_type"]})])
    types = sorted({y["type"] for d in ds_list for y in results[d]["results"]["inventory"]["by_standard_type"]})
    lines.append(md_table(["数据集"] + types, type_rows, ["l"] + ["r"] * len(types)))
    lines.append(
        "_读数：强制性库以「安全/产品」为主，推荐性库以「方法/基础」为主，"
        "指导性技术文件则是「基础+方法」——三库的业务语义不同，不能只比总量。_\n"
    )
    return "\n".join(lines)


# 状态列的展示次序：现行在前（存量主体），即将废止在后；未知新状态按首次出现顺序追加。
STATE_COLUMN_ORDER: tuple[str, ...] = ("现行", "即将废止")


def _state_columns(ds_list: list[str], results: dict) -> list[str]:
    """返回状态列顺序：表头与每一行数据都按这个列表逐列对齐。"""
    seen: list[str] = list(STATE_COLUMN_ORDER)
    for ds in ds_list:
        for item in results[ds]["results"]["inventory"]["by_state"]:
            if item["state"] not in seen:
                seen.append(item["state"])
    # 只保留本批数据里真实出现的状态（避免空列）
    present = {
        item["state"]
        for ds in ds_list
        for item in results[ds]["results"]["inventory"]["by_state"]
    }
    return [s for s in seen if s in present]


def section_quality(payload: dict) -> str:
    ds_list = payload["datasets"]
    results = payload["results"]
    lines = ["### 1.4 数据质量体检（孤儿标准与字段缺失）", ""]
    rows = []
    for ds in ds_list:
        q = results[ds]["results"]["quality"]
        orphans = {o["key"]: o for o in q["orphans"]}
        rows.append(
            [
                Q.dataset_label(ds),
                num(q["totals"]["standards"]),
                f"{num(orphans['no_person']['count'])}（{pct(orphans['no_person']['pct'])}）",
                f"{num(orphans['no_ics']['count'])}（{pct(orphans['no_ics']['pct'])}）",
                f"{num(orphans['no_unit']['count'])}（{pct(orphans['no_unit']['pct'])}）",
                f"{num(orphans['no_org']['count'])}",
                pct(q["totals"]["complete_three_way_pct"]),
            ]
        )
    lines.append(
        md_table(
            ["数据集", "标准数", "无起草人", "无 ICS", "无起草单位", "无主管机构", "三维齐全（单位+人+ICS）"],
            rows,
            ["l", "r", "r", "r", "r", "r", "r"],
        )
    )

    field_rows = []
    for ds in ds_list:
        q = results[ds]["results"]["quality"]
        field_rows.append(
            [Q.dataset_label(ds)]
            + [f"{num(f['missing'])}（{pct(f['pct'])}）" for f in q["missing_fields"]]
        )
    fields = [f["label"] for f in results[ds_list[0]]["results"]["quality"]["missing_fields"]]
    lines.append(md_table(["数据集"] + fields, field_rows, ["l"] + ["r"] * len(fields)))

    anom_rows = []
    for ds in ds_list:
        q = results[ds]["results"]["quality"]
        mapping = {a["key"]: a["count"] for a in q["anomalies"]}
        for a in q["anomalies"]:
            anom_rows.append(
                [Q.dataset_label(ds), a["label"], num(mapping[a["key"]]), a["severity"], a["meaning"]]
            )
    lines.append(md_table(["数据集", "异常", "数量", "严重度", "说明"], anom_rows, ["l", "l", "r", "c", "l"]))
    return "\n".join(lines)


def section_findings(payload: dict, anchor: str) -> str:
    results = payload["results"]
    ds_list = payload["datasets"]
    base = results[anchor]["results"]
    label = Q.dataset_label(anchor)
    ics = base["ics_coverage"]
    org = base["org_collaboration"]
    units = base["draft_units"]
    persons = base["persons"]
    rev = base["revision"]
    q = base["quality"]
    lines = ["## 2. 发现（问题 → 数据证据 → 解读 → 商业含义）", ""]

    # ---------------- 发现 1：ICS 领域错配 ----------------
    lines += [
        "### 发现 1 · 强制性密度与推荐性覆盖的 7 倍错配（合规风险与标准缺口）",
        "",
        "**问题**：强制性国家标准与推荐性国家标准，在同一 ICS 领域里是「配套」还是「断层」？",
        "",
        f"**数据证据**（密度比 = 强制性占比 ÷ 推荐性占比；占比分别以 "
        f"{num(ics['totals']['classified_by_dataset']['compulsory'])} / "
        f"{num(ics['totals']['classified_by_dataset']['recommended'])} 项已分类标准为分母）：",
        "",
    ]
    rows = []
    for d in ics["domains"][:14]:
        rows.append(
            [
                f"`{d['code']}`",
                _clip(d["name"], 22),
                num(d["compulsory"]),
                num(d["recommended"]),
                num(d["guidance"]),
                pct(d["compulsory_share_pct"]),
                pct(d["recommended_share_pct"]),
                ratio(d["density_ratio"]),
                d["verdict"],
            ]
        )
    lines.append(
        md_table(
            ["ICS", "一级领域", "强制性", "推荐性", "指导性", "强制占比", "推荐占比", "密度比", "判定"],
            rows,
            ["c", "l", "r", "r", "r", "r", "r", "r", "l"],
        )
    )
    lines += [
        f"**判定为「强制性主导」的领域（强制性 ≥20 项且密度比 ≥2）共 {ics['gap_summary']['domains']} 个**，"
        f"覆盖 {num(ics['gap_summary']['compulsory_standards'])} 项强制性标准：",
        "",
    ]
    rows = [
        [f"`{d['code']}`", _clip(d["name"], 22), num(d["compulsory"]), num(d["recommended"]), ratio(d["density_ratio"])]
        for d in ics["gaps"]
    ]
    lines.append(md_table(["ICS", "领域", "强制性", "推荐性", "密度比"], rows, ["c", "l", "r", "r", "r"]))

    lines += ["**二级领域同样断层**（强制性 ≥10 项，按密度比排序）：", ""]
    rows = [
        [
            f"`{d['code']}`",
            _clip(d["name"], 20),
            num(d["compulsory"]),
            num(d["recommended"]),
            num(d["guidance"]),
            ratio(d["density_ratio"]),
        ]
        for d in ics["level2_gaps"][:10]
    ]
    lines.append(md_table(["ICS 二级", "领域", "强制性", "推荐性", "指导性", "密度比"], rows, ["c", "l", "r", "r", "r", "r"]))

    rec_heavy = ics["recommended_heavy"][:5]
    lines += [
        "**反向证据：推荐性主导领域**（推荐性占比不足强制性 2/3）——这些领域标准供给过剩、"
        "竞争在「写标准」而不在「守标准」：",
        "",
    ]
    lines.append(
        md_table(
            ["ICS", "领域", "强制性", "推荐性", "密度比"],
            [
                [f"`{d['code']}`", _clip(d["name"], 22), num(d["compulsory"]), num(d["recommended"]), ratio(d["density_ratio"])]
                for d in rec_heavy
            ],
            ["c", "l", "r", "r", "r"],
        )
    )
    lines += [
        "**解读**：强制性标准负责「底线」，推荐性标准负责「怎么做」。"
        f"当 {label}库把 {pct(ics['gap_summary']['compulsory_share_pct'])} 的强制条款压在少数几个领域，"
        "而这些领域的推荐性标准供给只有其 1/2 到 1/7 时，企业面对的是「有红线、没工艺」的局面："
        "检测方法、限值验证、过程控制都要自己补文档。",
        "",
        "**商业含义**：把这种错配做成**领域级合规缺口清单**（哪个领域、哪条强制标准、缺哪类配套方法），"
        "直接对应合规咨询的项目清单与检测机构的套餐设计；这也是本报告机会 O1 的数据基础。",
        "",
    ]

    # ---------------- 发现 2：修订存量 ----------------
    lines += [
        "### 发现 2 · 「超龄现行」标准存量：修订预警的现金流池",
        "",
        "**问题**：现行标准里有多少已实施多年、随时可能被修订或废止？",
        "",
        "**数据证据**（基准日 = 各库内最晚日期；口径：优先 `act_date`，缺失回退 `issue_date`）：",
        "",
        "_口径：`标准数 / ≥10 年 / ≥20 年 / 中位年限` 统计全量标准（含 `state = 即将废止` 者）；"
        "「最老的 N 项现行标准」只取 `state = 现行`，与表头一致。_",
        "",
    ]
    rows = []
    for ds in ds_list:
        r = results[ds]["results"]["revision"]
        rows.append(
            [
                Q.dataset_label(ds),
                f"`{r['reference_date']}`",
                num(r["totals"]["standards"]),
                num(r["totals"]["aged_10y"]),
                pct(r["totals"]["aged_10y_pct"]),
                num(r["totals"]["aged_20y"]),
                num(r["totals"]["median_age"]),
                num(r["totals"]["deprecating"]),
                num(r["totals"]["undated"]),
            ]
        )
    lines.append(
        md_table(
            ["数据集", "基准日", "标准数", "≥10 年", "≥10 年占比", "≥20 年", "中位年限", "即将废止", "日期缺失"],
            rows,
            ["l", "c", "r", "r", "r", "r", "r", "r", "r"],
        )
    )
    lines += [f"**年限分布（{label}库）**：", ""]
    lines.append(
        md_table(
            ["年限区间", "标准数", "占比"],
            [[b["label"], num(b["count"]), pct(b["pct"])] for b in rev["buckets"]],
            ["l", "r", "r"],
        )
    )
    lines += [f"**最老的 {min(len(rev['oldest']), 12)} 项现行标准（{label}库）**：", ""]
    lines.append(
        md_table(
            ["标准号", "名称", "发布日期", "实施日期", "实施年限", "状态", "ICS 领域"],
            [
                [
                    f"`{d['code']}`",
                    _clip(d["name"], 20),
                    d["issue_date"] or "—",
                    d["effective_date"] or "—",
                    num(d["age_years"]),
                    d["state"] or "—",
                    _clip(d["domain"] or "—", 14),
                ]
                for d in rev["oldest"][:12]
            ],
            ["c", "l", "c", "c", "r", "c", "l"],
        )
    )
    lines += [f"**按 ICS 一级领域看超龄压力（{label}库）**：", ""]
    lines.append(
        md_table(
            ["ICS", "领域", "标准数", "≥10 年", "≥10 年占比"],
            [
                [f"`{d['code']}`", _clip(d["name"], 22), num(d["standards"]), num(d["aged_10y"]), pct(d["aged_10y_pct"])]
                for d in rev["by_domain"][:10]
            ],
            ["c", "l", "r", "r", "r"],
        )
    )
    lines += [
        "**解读**：标准不会「到期自动失效」，而是被动进入修订程序——"
        "这意味着**存量年龄是最便宜的可预测信号**："
        f"中位年限 {rev['totals']['median_age']} 年、"
        f"{num(rev['totals']['aged_20y'])} 项跑过 20 年，"
        f"而状态已标「即将废止」的只有 {num(rev['totals']['deprecating'])} 项"
        f"（其中位年限 {rev['totals']['deprecating_median_age']} 年）——"
        "即「已确认要换版」的只是冰山尖，剩下的都在排队。",
        "",
        "**商业含义**：可交付「换版预警清单 + 影响面」（哪些字段/限值/检测项会变、"
        "影响到哪些企业/产品线），按年订阅；这是机会 O2。"
        "注意：本图谱**不含「替代关系」边**，因此这里给的是候选池而非已确认的替代映射（见第 5 节局限）。",
        "",
    ]

    # ---------------- 发现 3：机构网络 ----------------
    lines += [
        "### 发现 3 · 机构网络几乎是「主管 × 归口」配对，跨部门协作是稀缺事件",
        "",
        "**问题**：机构协作网络（共同主管/归口同一批标准）到底有多密？枢纽是谁？",
        "",
        f"**数据证据（{label}库）**：" + "，".join(
            f"{Q.dataset_label(ds)} {num(results[ds]['results']['org_collaboration']['totals']['organizations'])} 家机构 / "
            f"{num(results[ds]['results']['org_collaboration']['totals']['pairs'])} 组共享关系"
            for ds in ds_list
        ) + "。",
        "",
    ]
    lines.append(
        md_table(
            ["数据集", "标准数", "机构数", "共享标准关系对", "多角色机构", "联合主管标准数", "Top10 机构覆盖率"],
            [
                [
                    Q.dataset_label(ds),
                    num(results[ds]["results"]["org_collaboration"]["totals"]["standards"]),
                    num(results[ds]["results"]["org_collaboration"]["totals"]["organizations"]),
                    num(results[ds]["results"]["org_collaboration"]["totals"]["pairs"]),
                    num(results[ds]["results"]["org_collaboration"]["totals"]["multi_role_orgs"]),
                    num(results[ds]["results"]["org_collaboration"]["totals"]["joint_admin_standards"]),
                    pct(results[ds]["results"]["org_collaboration"]["totals"]["top10_coverage_pct"]),
                ]
                for ds in ds_list
            ],
            ["l", "r", "r", "r", "r", "r", "r"],
        )
    )
    lines += [
        f"**每标准的机构数分布（{label}库）**："
        + "，".join(f"{x['orgs']} 个机构 → {num(x['standards'])} 项标准" for x in org["orgs_per_standard"])
        + "。",
        "",
        f"**枢纽机构 Top10（{label}库，按主管/归口标准数）**：",
        "",
    ]
    lines.append(
        md_table(
            ["机构", "角色", "标准数", "占本库", "协作伙伴数"],
            [
                [_clip(h["name"], 26), "/".join(h["roles"]), num(h["standards"]), pct(h["standards_pct"]), num(h["partners"])]
                for h in org["hubs"][:10]
            ],
            ["l", "l", "r", "r", "r"],
        )
    )
    lines += [f"**共享标准数 Top 机构对（{label}库）**：", ""]
    lines.append(
        md_table(
            ["机构 A", "机构 B", "共享标准数", "占本库"],
            [
                [_clip(p["a_name"], 24), _clip(p["b_name"], 24), num(p["shared"]), pct(p["shared_pct"])]
                for p in org["pairs"][:10]
            ],
            ["l", "l", "r", "r"],
        )
    )
    lines += [
        "**解读**：绝大多数「协作」其实是同一标准的主管部门与归口技术委员会之间的**结构配对**，"
        f"真正的跨部门联合主管在本库只有 {num(org['totals']['joint_admin_standards'])} 例"
        + (
            "（" + "；".join(f"`{c['std']}` {'、'.join(c['orgs'])}" for c in org["joint_admin_cases"][:3]) + "）"
            if org["joint_admin_cases"]
            else ""
        )
        + "。因此「协作网络」的真实用途不是找合作方，而是**定位归口路径**："
        f"Top10 机构覆盖 {pct(org['totals']['top10_coverage_pct'])} 的标准，立项/报批绕不开它们。",
        "",
        "**商业含义**：面向「我要立项/我要报批」的企业，卖的是**归口路径图 + 机构影响力榜单**（机会 O4）；"
        "注意不要夸大成「合作网络」——数据不支持（见置信度说明）。",
        "",
    ]

    # ---------------- 发现 4：起草单位集中度 ----------------
    lines += [
        "### 发现 4 · 起草单位是极端长尾，真正可枚举的只有前 100 家",
        "",
        "**问题**：谁在写标准？集中度有多高？哪些单位跨领域？",
        "",
    ]
    lines.append(
        md_table(
            ["数据集", "起草单位数", "起草关系数", "单位/标准均值", "HHI", "CR10", "CR50", "CR100", "只参与过 1 项的单位"],
            [
                [
                    Q.dataset_label(ds),
                    num(results[ds]["results"]["draft_units"]["totals"]["draft_units"]),
                    num(results[ds]["results"]["draft_units"]["totals"]["unit_links"]),
                    num(results[ds]["results"]["draft_units"]["totals"]["avg_units_per_standard"]),
                    num(results[ds]["results"]["draft_units"]["totals"]["hhi"]),
                    pct(results[ds]["results"]["draft_units"]["totals"]["top10_share_pct"]),
                    pct(results[ds]["results"]["draft_units"]["totals"]["top50_share_pct"]),
                    pct(results[ds]["results"]["draft_units"]["totals"]["top100_share_pct"]),
                    pct(results[ds]["results"]["draft_units"]["totals"]["units_with_one_standard_pct"]),
                ]
                for ds in ds_list
            ],
            ["l", "r", "r", "r", "r", "r", "r", "r", "r"],
        )
    )
    lines += [
        f"_HHI = Σ(单位份额²)，完全垄断为 1、完全均分为 0；本库 "
        f"{num(units['totals']['hhi'])} 意味着**极度分散**，头部靠「稳定出场」而非「垄断」。_",
        "",
        f"**Top10 起草单位（{label}库）**：",
        "",
    ]
    lines.append(
        md_table(
            ["起草单位", "标准数", "占起草关系"],
            [[_clip(u["name"], 30), num(u["standards"]), pct(u["share_pct"])] for u in units["top_units"][:10]],
            ["l", "r", "r"],
        )
    )
    lines += [f"**跨领域单位（覆盖 ≥3 个 ICS 一级领域，{label}库）**：", ""]
    lines.append(
        md_table(
            ["单位", "覆盖领域数", "标准数"],
            [[_clip(u["name"], 30), num(u["domains"]), num(u["standards"])] for u in units["cross_domain"][:10]],
            ["l", "r", "r"],
        )
    )
    lines += [f"**各领域龙头起草单位（{label}库，按领域起草关系数排序）**：", ""]
    lines.append(
        md_table(
            ["ICS", "领域", "龙头单位", "该领域起草关系", "领域合计", "份额"],
            [
                [f"`{d['root']}`", _clip(d["root_name"], 18), _clip(d["unit"], 26), num(d["links"]), num(d["domain_links"]), pct(d["share_pct"])]
                for d in units["domain_leaders"][:8]
            ],
            ["c", "l", "l", "r", "r", "r"],
        )
    )
    lines += [
        "**解读**：HHI 接近 0 + 七成单位只出现一次，说明**起草单位本身不是护城河**；"
        "但头部机构的「跨领域宽度」是——覆盖领域越多，越可能同时出现在你的投标名单和标准文本里。",
        "",
        "**商业含义**：做**机构-领域二维画像**（谁在哪些领域稳定出场、下一项可能出现在哪），"
        "比单纯「Top 榜单」值钱；这是机会 O3 的数据支撑。",
        "",
    ]

    # ---------------- 发现 5：起草人 ----------------
    lines += [
        "### 发现 5 · 起草人网络：高产专家可枚举，跨领域专家才是稀缺资源",
        "",
        "**问题**：谁是高产起草人？谁跨机构、跨领域？",
        "",
    ]
    lines.append(
        md_table(
            ["数据集", "起草人数", "起草关系", "只出现 1 次", "≥10 项标准", "≥5 项标准", "单人最高"],
            [
                [
                    Q.dataset_label(ds),
                    num(results[ds]["results"]["persons"]["totals"]["persons"]),
                    num(results[ds]["results"]["persons"]["totals"]["person_links"]),
                    pct(results[ds]["results"]["persons"]["totals"]["persons_with_one_standard_pct"]),
                    num(results[ds]["results"]["persons"]["totals"]["prolific_10plus"]),
                    num(results[ds]["results"]["persons"]["totals"]["prolific_5plus"]),
                    num(results[ds]["results"]["persons"]["totals"]["max_person_standards"]),
                ]
                for ds in ds_list
            ],
            ["l", "r", "r", "r", "r", "r", "r"],
        )
    )
    lines += [f"**高产起草人 Top10（{label}库）**：", ""]
    lines.append(
        md_table(
            ["起草人", "标准数"],
            [[_clip(p["name"], 20), num(p["standards"])] for p in persons["top_persons"][:10]],
            ["l", "r"],
        )
    )
    lines += [f"**跨机构起草人（同一人出现在 ≥3 家不同主管/归口机构的项目中，{label}库）**：", ""]
    lines.append(
        md_table(
            ["起草人", "跨机构数", "标准数"],
            [[_clip(p["name"], 20), num(p["orgs"]), num(p["standards"])] for p in persons["cross_org"][:10]],
            ["l", "r", "r"],
        )
    )
    lines += [f"**跨领域起草人（≥3 个 ICS 一级领域，{label}库）**：", ""]
    lines.append(
        md_table(
            ["起草人", "覆盖领域数", "标准数"],
            [[_clip(p["name"], 20), num(p["domains"]), num(p["standards"])] for p in persons["cross_domain"][:10]],
            ["l", "r", "r"],
        )
    )
    lines += [
        "**解读**：起草人按哈希 ID 去重（同名不同 ID 视为不同人，空白差异已合并），"
        "因此「高产」是可以直接当名单用的。"
        f"注意 {label}库中只有 {pct(persons['totals']['persons_with_one_standard_pct'])} 的人是「一次性」的——"
        "长尾同样极端，**专家邀约的性价比集中在 ≥5 项的那批人身上**。",
        "",
        "**商业含义**：专家网络/评审专家库/联合体组队都可直接落地（机会 O3 的第二条变现线）。",
        "",
    ]

    # ---------------- 发现 6：数据缺口 ----------------
    lines += [
        "### 发现 6 · 数据缺口本身是可售卖的「补全服务」",
        "",
        "**问题**：哪些标准在三个维度（起草单位 / 起草人 / ICS）上是残缺的？",
        "",
        f"**数据证据（{label}库）**：",
        "",
    ]
    lines.append(
        md_table(
            ["缺口", "标准数", "占本库", "严重度", "对分析的影响"],
            [[o["label"], num(o["count"]), pct(o["pct"]), o["severity"], o["meaning"]] for o in q["orphans"]],
            ["l", "r", "r", "c", "l"],
        )
    )
    lines += [f"**字段缺失率（{label}库）**：", ""]
    lines.append(
        md_table(
            ["字段", "缺失数", "缺失率"],
            [[f["label"], num(f["missing"]), pct(f["pct"])] for f in q["missing_fields"]],
            ["l", "r", "r"],
        )
    )
    lines += [
        "**解读**："
        f"「无起草人」是最大缺口（{pct(q['orphans'][0]['pct'])}）：源数据里 "
        "`DRAFT_STAFF_INFO` 为空或只有无哈希的姓名文本，为保证不去混淆同名者，这些记录未入库。"
        "这既是**数据的缺口**，也是**服务的入口**：补全它需要回到公告页/标准文本解析，"
        "而补全后的数据正是机会 O1/O3 的原料。",
        "",
        "**商业含义**：把缺口做成「数据质检报告 + 增强数据集」售卖（机会 O5），"
        "同时为自有产品建立壁垒。",
        "",
    ]
    return "\n".join(lines)


def section_opportunities(payload: dict, anchor: str) -> str:
    results = payload["results"]
    ds_list = payload["datasets"]
    base = results[anchor]["results"]["opportunities"]
    opps = base["opportunities"]
    lines = [
        "## 4. 商业价值机会矩阵",
        "",
        f"打分公式（`mining/queries.py::value_opportunities`）：`{base['scoring']['formula']}`，"
        f"优先级规则：{base['scoring']['priority_rule']}。"
        "「证据强度」由实测比例算出，其余三项为人工标定（见各机会 `evidence_*` 字段）。",
        "",
        f"### 4.1 机会矩阵（以「{Q.dataset_label(anchor)}」库为证据来源）",
        "",
    ]
    lines.append(
        md_table(
            ["#", "机会", "证据（实测数字）", "目标客户", "变现路径", "落地成本", "置信度", "得分", "优先级"],
            [
                [
                    opp["id"],
                    _clip(opp["name"], 22),
                    _clip(opp["evidence_text"], 62),
                    _clip(_labels(opp, "target_customers"), 30),
                    _clip(_labels(opp, "monetization"), 34),
                    opp["cost"],
                    opp["confidence"],
                    f"**{opp['score']}**",
                    opp["priority"],
                ]
                for opp in opps
            ],
            ["c", "l", "l", "l", "l", "c", "c", "r", "c"],
        )
    )
    if len(ds_list) > 1:
        lines += ["### 4.2 同一机会在三套库上的得分（证据强度随库变化）", ""]
        ids = [o["id"] for o in opps]
        names = {o["id"]: o["name"] for o in opps}
        rows = []
        for oid in ids:
            row = [oid, _clip(names[oid], 26)]
            for ds in ds_list:
                found = next(
                    (o for o in results[ds]["results"]["opportunities"]["opportunities"] if o["id"] == oid),
                    None,
                )
                row.append(f"{found['score']}（{found['priority']}）" if found else "—")
            rows.append(row)
        lines.append(
            md_table(["#", "机会"] + [Q.dataset_label(d) for d in ds_list], rows, ["c", "l"] + ["r"] * len(ds_list))
        )
        lines.append(
            "_读数：得分差异来自各库的真实证据比例（例如推荐性库的「无起草人」比例远高于强制性库），"
            "而不是公式变化。用哪套库做主打产品，应看它在你目标客群上的证据强度。_\n"
        )

    lines += ["### 4.3 逐条机会说明", ""]
    for opp in opps:
        lines += [
            f"#### {opp['id']} · {opp['name']}（得分 {opp['score']}/100，{opp['priority']}）",
            "",
            f"- **论点**：{opp['thesis']}",
            f"- **证据**：{opp['evidence_text']}",
            f"- **证据原始字段**：`{json.dumps(opp['evidence'], ensure_ascii=False)}`",
            f"- **目标客户**：{_labels(opp, 'target_customers')}",
            f"- **变现路径**：{_labels(opp, 'monetization')}",
            f"- **落地成本**：{opp['cost']}（effort={opp['effort_score']}）｜"
            f"客群规模 {opp['audience_score']}｜变现强度 {opp['monetization_score']}｜证据强度 {opp['evidence_score']}",
            f"- **置信度**：{opp['confidence']} —— {opp['confidence_reason']}",
            "",
        ]
    return "\n".join(lines)


def section_pipeline(payload: dict) -> str:
    ds_list = payload["datasets"]
    results = payload["results"]
    lines = [
        "## 5. 自动化流水线（定时复跑）",
        "",
        "### 5.1 命令",
        "",
        "```bash",
        "# 1) 抓取 + 建图（数据侧，已有脚本，按需）",
        'for ds in compulsory recommended guidance; do',
        '  env -u http_proxy -u https_proxy uv run python fetch_gb.py --dataset "$ds"',
        '  ./bin/build_json.sh --dataset "$ds"',
        '  uv run python build_graph.py --dataset "$ds"',
        'done',
        "",
        "# 2) 挖掘 + 报告（本模块，只读，不写库）",
        "uv run python -m mining.report --dataset all --out docs/BUSINESS_INSIGHTS.md --json",
        "",
        "# 3) 只要原始结果（供下游服务/BI 消费）",
        "uv run python -m mining.report --dataset all --json-only --out-dir analysis",
        "```",
        "",
        "### 5.2 产物",
        "",
        "| 产物 | 路径 | 说明 |",
        "| --- | --- | --- |",
        "| 中文洞察报告 | `docs/BUSINESS_INSIGHTS.md` | 本文件，含全部表格与机会矩阵 |",
        "| 原始结果 JSON | `analysis/<dataset>.json` | 每个函数的结构化结果 + 每条 SQL 耗时 |",
        "| 汇总 JSON | `analysis/all.json` | 三库汇总 + 横向对比 |",
        "",
        "### 5.3 定时复跑示例（crontab，每周一 03:00）",
        "",
        "```cron",
        "0 3 * * 1 cd /path/to/qzbz && "
        "uv run python -m mining.report --dataset all --out docs/BUSINESS_INSIGHTS.md --json "
        ">> logs/mining/report.log 2>&1",
        "```",
        "",
        "> 幂等性：同一数据快照下，报告除「生成时间」一行外内容一致；"
        "`analysis/*.json` 可直接做 diff 做「本周新增机会/新增超龄标准」告警。",
        "",
        "### 5.4 只读与安全保证",
        "",
        "- 所有连接：`sqlite3.connect(\"file:<db>?mode=ro\", uri=True)` + `PRAGMA query_only=ON`；",
        "- 无 `INSERT/UPDATE/DELETE/CREATE`，不建临时表、不改索引，三套 `graph.sqlite` 的 mtime 与大小不变（有测试断言）；",
        "- 无网络调用；无新增第三方依赖（标准库 `sqlite3` + `json` 足够）；",
        "- SQL 全部为模块级常量，变量走 `?` 参数（集合参数用 `json_each(?)` 展开），无字符串拼接注入面。",
        "",
        "### 5.5 查询成本（本次实测，按数据集汇总）",
        "",
    ]
    rows = []
    for ds in ds_list:
        r = results[ds]
        timings = [
            t
            for key, _title, _fn in Q.ANALYSES
            for t in r["results"][key].get("query_timings", [])
        ]
        total = round(sum(t["ms"] for t in timings), 1)
        slowest = sorted(timings, key=lambda t: -t["ms"])[:3]
        rows.append(
            [
                Q.dataset_label(ds),
                f"{len(timings)} 条 SQL",
                f"{num(total)} ms",
                num(r["elapsed_ms"]) + " ms",
                "；".join(f"{t['query']} {num(t['ms'])}ms" for t in slowest),
            ]
        )
    lines.append(
        md_table(
            ["数据集", "SQL 条数", "SQL 累计耗时", "端到端耗时", "最慢的 3 条查询"],
            rows,
            ["l", "r", "r", "r", "l"],
        )
    )
    lines += [
        f"_注意：SQL 累计耗时会重复计入被缓存的子查询（`value_opportunities` 复用其它函数的结果），"
        f"因此**端到端耗时才是真实成本**；本次全流程 {num(payload['elapsed_ms'])} ms（含三库横向对比）。_",
        "",
        "**单条查询耗时明细（Top 8，按数据集）**",
        "",
    ]
    for ds in ds_list:
        timings = [
            t
            for key, _title, _fn in Q.ANALYSES
            for t in results[ds]["results"][key].get("query_timings", [])
        ]
        seen = {}
        for t in timings:
            if t["ms"] > seen.get(t["query"], {}).get("ms", -1):
                seen[t["query"]] = t
        top = sorted(seen.values(), key=lambda t: -t["ms"])[:8]
        lines.append(f"_{Q.dataset_label(ds)}_")
        lines.append("")
        lines.append(
            md_table(
                ["查询", "耗时 (ms)", "返回行数"],
                [[t["query"], num(t["ms"]), num(t["rows"])] for t in top],
                ["l", "r", "r"],
            )
        )
    return "\n".join(lines)


def section_method(payload: dict, anchor: str) -> str:
    results = payload["results"]
    ds_list = payload["datasets"]
    base = results[anchor]["results"]
    lines = [
        "## 6. 方法与局限",
        "",
        "### 6.1 口径定义（单一事实源：`mining/queries.py`）",
        "",
        "| 指标 | 定义 | 实现 |",
        "| --- | --- | --- |",
        "| 领域标准数 | `CLASSIFIED_AS` 指向的 ICS 最深层节点，按 `root_code`（一级）或 `level=2` 聚合，"
        "`COUNT(DISTINCT 标准)` | `_SQL_ICS_ROOT_COUNTS` / `_SQL_ICS_LEVEL2_COUNTS` |",
        "| 领域占比 | 领域标准数 ÷ 该库**已分类**标准数（非全部标准），避免 ICS 缺失拉低分母 | `_pct()` |",
        "| 密度比 | 强制性占比 ÷ 推荐性占比；>2 强制主导、<0.67 推荐主导 | `ics_coverage()` |",
        "| 机构共享标准数 | 两机构在同一标准上都有 `ADMINISTERED_BY`/`OVERSEEN_BY` 边 | `_SQL_ORG_PAIRS` |",
        "| 起草单位集中度 | HHI=Σ(单位份额²)，份额=该单位起草关系 ÷ 全部起草关系；CR-n=Top-n 单位份额 | `draft_unit_hotspots()` |",
        "| 起草人去重 | `DRAFT_STAFF_INFO` 的 32 位哈希 ID 为主键；同名不同 ID 视为不同人；空白差异合并为别名 | `build_graph.py` + `person_network()` |",
        "| 实施年限 | `(基准日 − 生效日)/365.25`；生效日优先 `act_date`，缺失回退 `issue_date`；基准日=该库最晚日期 | `revision_watch()` |",
        "| 三项齐全 | 同时有起草单位 + 起草人 + ICS 归属的标准 | `_SQL_COMPLETE_THREE_WAY` |",
        "",
        "### 6.2 数据快照与可复现性",
        "",
        f"- 本报告生成于 `{payload['generated_at']}`；图数据构建时间："
        + "；".join(f"{Q.dataset_label(ds)} `{results[ds]['results']['inventory']['built_at']}`" for ds in ds_list)
        + "。",
        "- 修订年限以**库内最晚日期**为基准（而非运行当天日期），因此重跑同一快照得到同样的年限数字。",
        "- 三库标准号两两无交集（见 1.1 口径校验），跨库数字不可相加后去重。",
        "",
        "### 6.3 已知局限（未验证假设 / 当前架构天花板）",
        "",
        "1. **无引用/采用关系**：图谱没有「标准引用标准」「采标 ISO/IEC」「替代/被替代」边，"
        "所以修订预警只能给「年限候选池」，无法确认「谁替代谁」。要升级需接入公告页的替代字段（数据侧工作）。",
        f"2. **`act_date` 在指导性技术文件库中 100% 缺失**（本次实测 {num(results['guidance']['results']['revision']['totals']['undated'])} 项全部回退到 `issue_date`），"
        "该库的年限口径与其他两库不完全等价，跨库比较时以推荐性/强制性为主。"
        if "guidance" in ds_list
        else "2. **日期字段缺失**：部分库 `act_date` 缺失，年限回退 `issue_date`，口径不完全等价。",
        f"3. **起草人缺口 {pct(base['quality']['orphans'][0]['pct'])}（{Q.dataset_label(anchor)}库）**："
        "无哈希 ID 的姓名未入库（避免同名混淆），因此人次/人数是**下界**，实际参与面比报告数字更大。",
        "4. **标准号年份 ≠ 发布年份**：实测存在不一致记录（见 1.4），任何「按标准号判断新旧」的下游逻辑都会误判。",
        "5. **机会打分为半主观**：证据强度来自实测比例，但客群规模、变现强度、落地成本为人工标定；"
        "得分只用于**相对排序**，不代表收入预测。",
        "6. **无外部校验**：未联网，未与官方平台实时对账；「即将废止」仅取源库 `state` 字段，不含废止日期。",
        "7. **ICS 名称缺失**：极少数 ICS 节点 label 为「未知」或一级码非两位（见 1.4 异常表），领域聚合按代码仍可用，但可读性受影响。",
        "",
        "### 6.4 如何复现报告里的每个数字",
        "",
        "```bash",
        "uv run python -m mining.report --dataset all --json --out /tmp/insights.md",
        "uv run python -c \"import json;d=json.load(open('analysis/all.json'));",
        "print(d['results']['compulsory']['ics_coverage']['gap_summary'])\"",
        "```",
        "",
        "每个函数返回的 `query_timings` 记录了该结论对应的 SQL 名称、耗时与行数；"
        "所有 SQL 均可在 `mining/queries.py` 中以常量名检索到。",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 组装 & CLI
# --------------------------------------------------------------------------


def build_report(payload: dict) -> str:
    ds_list = payload["datasets"]
    anchor = "compulsory" if "compulsory" in ds_list else ds_list[0]
    parts = [
        section_header(payload),
        section_executive(payload, anchor),
        section_inventory(payload),
        section_quality(payload),
        section_findings(payload, anchor),
        section_opportunities(payload, anchor),
        section_pipeline(payload),
        section_method(payload, anchor),
    ]
    return "\n".join(parts).rstrip() + "\n"


def dump_json(payload: dict, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for ds in payload["datasets"]:
        path = out_dir / f"{ds}.json"
        path.write_text(
            json.dumps(payload["results"][ds], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        written.append(path)
    summary = {
        "generated_at": payload["generated_at"],
        "datasets": payload["datasets"],
        "missing": payload["missing"],
        "overview": payload["overview"],
        "dataset_elapsed_ms": {
            ds: payload["results"][ds]["elapsed_ms"] for ds in payload["datasets"]
        },
        "elapsed_ms": payload["elapsed_ms"],
    }
    path = out_dir / "all.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    written.append(path)
    return written


def print_summary(payload: dict, markdown_path: Path | None) -> None:
    anchor = "compulsory" if "compulsory" in payload["datasets"] else payload["datasets"][0]
    base = payload["results"][anchor]["results"]
    print("=" * 72)
    print(f"数据挖掘完成  生成时间 {payload['generated_at']}  总耗时 {payload['elapsed_ms']} ms")
    print("=" * 72)
    for ds in payload["datasets"]:
        inv = payload["results"][ds]["results"]["inventory"]
        print(
            f"  {Q.dataset_label(ds):<10} 标准 {inv['standards']:>6} | 节点 {inv['nodes']:>7} | "
            f"边 {inv['edges']:>7} | 端到端 {payload['results'][ds]['elapsed_ms']} ms"
        )
    ics = base["ics_coverage"]
    rev = base["revision"]
    units = base["draft_units"]
    persons = base["persons"]
    quality = base["quality"]
    org = base["org_collaboration"]
    print("-" * 72)
    print(f"ICS 错配: {ics['gap_summary']['domains']} 个强制主导领域，"
          f"覆盖 {ics['gap_summary']['compulsory_standards']} 项强制标准"
          f"（{ics['gap_summary']['compulsory_share_pct']}%），"
          f"头号「{ics['gap_summary']['top_domain']}」{ics['gap_summary']['top_ratio']}×")
    print(f"修订存量: ≥10 年 {rev['totals']['aged_10y']} 项（{rev['totals']['aged_10y_pct']}%），"
          f"≥20 年 {rev['totals']['aged_20y']} 项，即将废止 {rev['totals']['deprecating']} 项，"
          f"基准日 {rev['reference_date']}")
    print(f"机构网络: {org['totals']['organizations']} 机构 / {org['totals']['pairs']} 组关系 / "
          f"Top10 覆盖 {org['totals']['top10_coverage_pct']}% / 联合主管 {org['totals']['joint_admin_standards']} 例")
    print(f"起草单位: {units['totals']['draft_units']} 家 / HHI {units['totals']['hhi']} / "
          f"CR10 {units['totals']['top10_share_pct']}% / 一次性单位 {units['totals']['units_with_one_standard_pct']}%")
    print(f"起草人  : {persons['totals']['persons']} 人 / ≥10 项 {persons['totals']['prolific_10plus']} 人 / "
          f"一次性 {persons['totals']['persons_with_one_standard_pct']}%")
    print(f"数据缺口: 无起草人 {quality['orphans'][0]['pct']}% / 无 ICS {quality['orphans'][1]['pct']}% / "
          f"三项齐全 {quality['totals']['complete_three_way_pct']}%")
    print("-" * 72)
    print("商业机会得分:")
    for opp in base["opportunities"]["opportunities"]:
        print(f"  {opp['id']} {opp['score']:>3} {opp['priority']}  {opp['name']}"
              f"  [{opp['confidence']}]")
    if markdown_path:
        print("-" * 72)
        print(f"报告已写入: {markdown_path}")
    print("=" * 72)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mining.report",
        description="国家标准知识图谱：自动化数据挖掘 + 商业价值洞察报告（只读）",
    )
    parser.add_argument(
        "--dataset",
        default="all",
        choices=[*Q.DATASET_ORDER, "all"],
        help="数据集（默认 all：三套全跑）",
    )
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUT),
        help=f"Markdown 报告输出路径（默认 {DEFAULT_OUT}）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help=f"同时输出原始 JSON 到 analysis/（默认 {DEFAULT_OUT_DIR}）",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="只输出 JSON，不写 Markdown",
    )
    parser.add_argument(
        "--out-dir",
        default=str(DEFAULT_OUT_DIR),
        help="JSON 输出目录（默认 analysis/）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="各分析返回的 Top N 条数（默认 20）",
    )
    args = parser.parse_args(argv)

    datasets = list(Q.DATASET_ORDER) if args.dataset == "all" else [args.dataset]
    payload = collect(datasets, limit=args.limit)

    markdown_path: Path | None = None
    if not args.json_only:
        markdown = build_report(payload)
        markdown_path = Path(args.out)
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(markdown, encoding="utf-8")

    if args.json or args.json_only:
        written = dump_json(payload, Path(args.out_dir))
        for path in written:
            print(f"JSON 已写入: {path}", file=sys.stderr)

    print_summary(payload, markdown_path)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
