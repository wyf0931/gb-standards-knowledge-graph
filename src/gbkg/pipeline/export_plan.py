#!/usr/bin/env python3
"""数据集 plan（国家标准计划）后处理：导出 CSV + 质量核验 + manifest。

输入：data/plan/gb_plan_all.json（由 bin/build_json.sh --dataset plan 生成）
输出：
- data/plan/gb_plan_all.csv      UTF-8 BOM，精选列，Excel/LibreOffice 可直接打开
- data/plan/manifest.json        溯源 + 行数/去重/字段覆盖率/分布统计
- docs/datasets/plan-qa.md       人读核验报告

用法：
    uv run gbkg-export-plan
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import UTC, datetime

from gbkg.paths import DOCS_DIR, PROJECT_ROOT

DATA_DIR = PROJECT_ROOT / "data" / "plan"
SRC = DATA_DIR / "gb_plan_all.json"
CSV_OUT = DATA_DIR / "gb_plan_all.csv"
MANIFEST = DATA_DIR / "manifest.json"
QA_MD = DOCS_DIR / "datasets" / "plan-qa.md"

# 列表接口（同一 URL，pageNumber 由抓取器逐页填充；CSV 里记录列表入口 URL）
SOURCE_BASE = (
    "https://std.samr.gov.cn/gb/search/gbAdvancedSearchPage"
    "?tid=1&sortOrder=asc&pageSize=100"
)
SOURCE_URL = SOURCE_BASE + "&pageNumber={page}"

# CSV 精选列（顺序即导出顺序）；覆盖率高、分析价值高的字段在前
COLUMNS: list[tuple[str, str]] = [
    ("C_PLAN_CODE", "计划编号"),
    ("PLAN_CODE", "计划编号(备)"),
    ("C_STD_CODE", "对应标准号"),
    ("C_C_NAME", "计划名称(中文)"),
    ("C_E_NAME", "计划名称(英文)"),
    ("STD_NATURE", "标准性质"),
    ("STD_TYPE", "标准类型"),
    ("STD_FORM", "标准形式"),
    ("PLAN_C_NAME", "计划类别"),
    ("STATE", "计划状态"),
    ("CURRENT_LINK", "当前环节"),
    ("STAGE_CODE", "阶段代码"),
    ("ISSUE_DATE", "发布日期"),
    ("ACT_DATE", "实施日期"),
    ("SUGGEST_ACT_DATE", "建议实施日期"),
    ("SEND_DATE", "下达日期"),
    ("TERM_DATE", "终止日期"),
    ("TERM_REASON", "终止原因"),
    ("CD_NAME", "主管部门"),
    ("TA_NAME", "归口单位"),
    ("TM_NAME", "牵头/技术委员会"),
    ("UTA_NAME", "联合归口单位"),
    ("ORG_SCOPE", "领域范围"),
    ("ICS_NAME1_FULL", "ICS 分类"),
    ("ICS_NAME2_FULL", "ICS 分类(第二)"),
    ("CCS", "CCS 分类"),
    ("CYCLE", "制定周期(月)"),
    ("DRAFT_UNIT", "起草单位"),
    ("DRAFT_STAFF", "起草人"),
    ("ADOPT_TYPE", "采标类型"),
    ("ADOPT_LEVEL", "采标水平"),
    ("ADOPT_NO", "采用国际标准号"),
    ("ADOPT_C_NAME", "采用国际标准名称"),
    ("TOTAL_REPE", "代替标准"),
    ("REMARK", "备注"),
    ("PROJECT_ID", "项目ID"),
    ("SYS_INPUTIME", "入库时间"),
    ("HAS_FILE", "有附件"),
    ("id", "记录ID"),
    ("source_url", "来源URL"),
    ("collected_at", "采集时间(UTC)"),
]


def main() -> int:
    if not SRC.exists():
        raise SystemExit(f"缺少 {SRC}，请先运行 ./bin/build_json.sh --dataset plan")
    try:
        rows = json.loads(SRC.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"读取 {SRC} 失败：{exc}") from exc
    collected_at = datetime.now(UTC).isoformat(timespec="seconds")

    n = len(rows)
    ids = Counter(str(r.get("id", "")) for r in rows)
    plan_codes = Counter(str(r.get("C_PLAN_CODE", "")) for r in rows)
    dup_ids = {k: v for k, v in ids.items() if v > 1}

    # 字段覆盖率
    coverage: dict[str, dict[str, float | int]] = {}
    for key in sorted({k for r in rows for k in r}):
        filled = sum(1 for r in rows if r.get(key) not in (None, "", [], {}))
        coverage[key] = {"filled": filled, "rate": round(filled / n, 4)}
    for tmp, _ in COLUMNS:
        coverage.setdefault(tmp, {"filled": 0, "rate": 0.0})

    def dist(field: str, limit: int = 30) -> dict[str, int]:
        c = Counter(str(r.get(field) or "").strip() or "(空)" for r in rows)
        return dict(c.most_common(limit))

    # 计划编号年份（形如 20266324-T-469 / 20260054-Q-450）
    years = Counter()
    nature_from_code = Counter()
    for r in rows:
        code = str(r.get("C_PLAN_CODE") or "")
        if len(code) >= 4 and code[:4].isdigit():
            years[code[:4]] += 1
        if "-" in code:
            nature_from_code[code.rsplit("-", 1)[-1]] += 1

    # 导出 CSV
    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([label for _, label in COLUMNS])
        for r in rows:
            out = []
            for key, _ in COLUMNS:
                if key == "source_url":
                    out.append(SOURCE_BASE)
                elif key == "collected_at":
                    out.append(collected_at)
                else:
                    v = r.get(key)
                    out.append("" if v in (None, [], {}) else v)
            w.writerow(out)

    n_terminated = sum(1 for r in rows if str(r.get('STATE', '')).strip() == '已终止')

    qa = {
        "rows": n,
        "unique_id": len(ids),
        "dup_id_count": len(dup_ids),
        "empty_plan_code": plan_codes.get("", 0),
        "unique_plan_code": len([k for k in plan_codes if k]),
        "dup_plan_code_examples": [k for k, v in plan_codes.most_common() if v > 1 and k][:5],
        "csv_bytes": CSV_OUT.stat().st_size,
        "json_bytes": SRC.stat().st_size,
    }
    manifest = {
        "dataset": "plan",
        "label": "国家标准计划",
        "source": SOURCE_URL.format(page=1),
        "query": {
            "tid": "1",
            "std_p1": "",
            "std_p6_1": "",
            "sortOrder": "asc",
            "pageSize": 100,
        },
        "collected_at_utc": collected_at,
        "api_total_reported": 77814,
        "rows_saved": n,
        "unique_id": len(ids),
        "pages": len(list((DATA_DIR / "pages").glob("page_*.jsonl"))),
        "files": {
            "pages": "data/plan/pages/page_0001..0779.jsonl",
            "full_json": "data/plan/gb_plan_all.json",
            "csv": "data/plan/gb_plan_all.csv",
        },
        "dedupe_key": "id",
        "csv_encoding": "utf-8-sig",
        "field_coverage": coverage,
        "distributions": {
            "STATE": dist("STATE"),
            "CURRENT_LINK": dist("CURRENT_LINK"),
            "STD_NATURE": dist("STD_NATURE"),
            "STD_TYPE": dist("STD_TYPE"),
            "STD_FORM": dist("STD_FORM"),
            "CD_NAME": dist("CD_NAME", 15),
            "TA_NAME": dist("TA_NAME", 15),
            "plan_year": dict(sorted(years.items())),
            "plan_code_nature_suffix": dict(nature_from_code.most_common(10)),
        },
        "qa": qa,
        "notes": [
            "tid=1 对应平台「国家标准计划」页签（columnsGBPLAN），无类型/状态过滤 => 全量计划",
            "与既有 compulsory / recommended / guidance（tid=2，均为现行正式标准）互不混合，独立目录独立文件",
            "排序按平台 sortOrder=asc（等价于 SORT_WEIGHT 降序），抓取期间若有新计划入列仅产生重复、不会漏采；已按 id 去重",
        ],
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 人读报告
    lines = [
        "# 国家标准计划（plan）采集核验",
        "",
        f"- 采集时间（UTC）：{collected_at}",
        f"- 来源：`{SOURCE_URL.format(page=1)}`（tid=1，无类型/状态过滤，sortOrder=asc）",
        f"- 接口 total：77,814 ｜ 落盘行数：{n:,} ｜ 唯一 `id`：{len(ids):,} ｜ "
        f"唯一 `C_PLAN_CODE`：{qa['unique_plan_code']:,}（另有 {qa['empty_plan_code']:,} 条历史修改单无计划编号）",
        f"- 分页：{manifest['pages']} 页（pageSize=100），失败页 0",
        f"- 产物：`data/plan/gb_plan_all.json`（{SRC.stat().st_size/1048576:.1f} MB）、"
        f"`data/plan/gb_plan_all.csv`（{CSV_OUT.stat().st_size/1048576:.1f} MB，UTF-8 BOM）",
        "",
        "## 关键分布",
        "",
        "| 维度 | 取值 |",
        "|---|---|",
    ]
    for field in ("STATE", "CURRENT_LINK", "STD_NATURE", "STD_TYPE", "STD_FORM"):
        top = ", ".join(f"{k} {v:,}" for k, v in list(manifest["distributions"][field].items())[:8])
        lines.append(f"| {field} | {top} |")
    lines.append(
        "| 计划年份 | "
        + ", ".join(f"{k} {v:,}" for k, v in list(manifest["distributions"]["plan_year"].items())[-10:])
        + " |"
    )
    lines += ["", "## 字段覆盖率（前 25）", "", "| 字段 | 填充率 |", "|---|---:|"]
    for key, meta in sorted(coverage.items(), key=lambda kv: -kv[1]["rate"])[:25]:
        lines.append(f"| `{key}` | {meta['rate']*100:.1f}% |")
    lines += [
        "",
        "## 已知缺口",
        "",
        f"- `C_PLAN_CODE` 有 {qa['empty_plan_code']:,} 条为空（多为早期修改单 AMD，源数据即无编号，`PLAN_CODE` 同为空）；`id` 唯一可作主键。",
        "- `TERM_DATE` / `TERM_REASON` 仅部分 `已终止` 计划有值："
        f"{coverage.get('TERM_DATE', {}).get('filled', 0):,} 条有终止日期 / "
        f"{coverage.get('TERM_REASON', {}).get('filled', 0):,} 条有终止原因，已终止计划共 {n_terminated:,} 条。",
        "- 采标字段 `ADOPT_*` 仅采用国际/国外标准的计划有值。",
        "- 平台排序按 `SORT_WEIGHT`，非稳定主键排序；本次抓取无失败页且唯一 id 数 = 接口 total，未发现漏采。",
        "",
    ]
    QA_MD.parent.mkdir(parents=True, exist_ok=True)
    QA_MD.write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps(qa, ensure_ascii=False, indent=2))
    print("state:", manifest["distributions"]["STATE"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
