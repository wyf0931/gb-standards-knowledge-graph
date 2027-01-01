#!/usr/bin/env python3
"""国家标准知识图谱命令行（人类与 agent 共用的只读入口）。

子命令:
    search     按关键词搜索节点（标准号 / 标准名 / 机构 / 起草单位 / 起草人 / ICS）
    node       节点全量属性 + 分组关联
    expand     节点一跳子图（含 ICS 祖先链）
    neighbors  扁平邻居列表（可按边类型 / 方向过滤）
    path       两节点间最短关联路径
    stats      数据集统计与热门入口
    overview   聚合全景网络（机构 × ICS / 机构协作）
    mine       数据挖掘工具（需 mining/ 包；缺失时提示降级）
    sql        只读 SQL（SELECT / WITH，自动强制 LIMIT）

通用选项: --dataset、--db、--json、--limit
退出码: 0 成功 / 1 运行时错误 / 2 参数错误 / 3 数据缺失（数据集未构建、节点不存在等）

用法:
    .venv/bin/python kg_cli.py stats
    .venv/bin/python kg_cli.py search GB1002 --limit 5
    .venv/bin/python kg_cli.py node std:GB1002-2024 --json
    .venv/bin/python kg_cli.py sql "SELECT type, COUNT(*) c FROM nodes GROUP BY type"
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from typing import Any

import kg_core

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_DATA = 3

MAX_COL_WIDTH = 52


# --------------------------------------------------------------------------- #
# 终端排版工具（中文按 2 列宽计算，保证表格对齐）
# --------------------------------------------------------------------------- #
def display_width(text: str) -> int:
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def truncate(text: Any, width: int) -> str:
    raw = "" if text is None else str(text)
    if display_width(raw) <= width:
        return raw
    out = ""
    used = 0
    for ch in raw:
        step = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if used + step > width - 1:
            break
        out += ch
        used += step
    return out + "…"


def pad(text: Any, width: int) -> str:
    raw = truncate(text, width)
    return raw + " " * max(0, width - display_width(raw))


def render_table(headers: list[str], rows: list[list[Any]], indent: str = "") -> str:
    if not rows:
        return indent + "（无数据）"
    cells = [[("" if cell is None else str(cell)) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in cells:
        for idx, cell in enumerate(row):
            if idx < len(widths):
                widths[idx] = min(MAX_COL_WIDTH, max(widths[idx], display_width(cell)))
    lines = [indent + "  ".join(pad(h, widths[i]) for i, h in enumerate(headers)).rstrip()]
    lines.append(indent + "  ".join("-" * widths[i] for i in range(len(headers))))
    for row in cells:
        lines.append(indent + "  ".join(pad(c, widths[i]) for i, c in enumerate(row)).rstrip())
    return "\n".join(lines)


def kv_block(pairs: list[tuple[str, Any]], indent: str = "") -> str:
    if not pairs:
        return ""
    width = max(display_width(str(k)) for k, _ in pairs)
    return "\n".join(
        f"{indent}{pad(k, width)} : {'' if v is None else v}" for k, v in pairs
    )


def section(title: str) -> str:
    return f"\n■ {title}"


# --------------------------------------------------------------------------- #
# 子命令实现（返回 (exit_code, payload)）
# --------------------------------------------------------------------------- #
def cmd_search(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    limit = kg_core.clamp_int(getattr(args, "limit", None) or 30, 1, 100, 30)
    payload = kg_core.search(
        dataset=dataset, q=args.query, type=args.type or "", limit=limit, db_path=db_path
    )
    if args.json:
        return EXIT_OK, payload
    lines = [
        f"数据集 {payload['dataset']}｜关键词 {payload['query'] or '（空）'}"
        f"｜类型 {payload['type'] or '全部'}｜命中 {payload['count']} 条"
    ]
    lines.append(
        render_table(
            ["ID", "类型", "标签", "摘要", "度"],
            [
                [
                    item["id"],
                    item["type"],
                    item["label"],
                    item.get("subtitle", ""),
                    item.get("degree", 0),
                ]
                for item in payload["items"]
            ],
        )
    )
    return EXIT_OK, {"_text": "\n".join(lines), **payload}


def cmd_node(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    result = kg_core.node(dataset=dataset, id=args.id, db_path=db_path)
    if result is None:
        return EXIT_DATA, {"error": f"节点不存在: {args.id}", "dataset": dataset, "id": args.id}
    if args.json:
        return EXIT_OK, result
    lines = [
        f"[{result['type_label']}] {result['label']}",
        kv_block(
            [
                ("id", result["id"]),
                ("type", result["type"]),
                ("摘要", result.get("subtitle", "")),
            ]
        ),
    ]
    lines.append(section("属性"))
    lines.append(
        kv_block([(k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                  for k, v in result["props"].items()])
    )
    for rel in result.get("relations", []):
        lines.append(
            section(
                f"{rel['edge_label']}（{rel['edge_type']}，{rel['direction']}，共 {rel['count']} 个）"
            )
        )
        lines.append(
            render_table(
                ["ID", "类型", "标签", "摘要"],
                [
                    [n["id"], n["type"], n["label"], n.get("subtitle", "")]
                    for n in rel["neighbors"]
                ],
            )
        )
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_expand(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    limit = kg_core.clamp_int(getattr(args, "limit", None) or 160, 1, 600, 160)
    result = kg_core.expand(dataset=dataset, id=args.id, limit=limit, db_path=db_path)
    if result is None:
        return EXIT_DATA, {"error": f"节点不存在: {args.id}", "dataset": dataset, "id": args.id}
    if args.json:
        return EXIT_OK, result
    lines = [
        f"中心 {result['center']}｜邻居 {result['total_incident']} 条"
        f"｜节点 {len(result['nodes'])}｜边 {len(result['edges'])}"
        f"｜{'已截断' if result['truncated'] else '完整'}"
    ]
    lines.append(section("节点"))
    lines.append(
        render_table(
            ["ID", "类型", "标签"],
            [[n["id"], n["type"], n["label"]] for n in result["nodes"]],
        )
    )
    lines.append(section("边"))
    lines.append(
        render_table(
            ["源", "目标", "类型"],
            [[e["source"], e["target"], e["type"]] for e in result["edges"]],
        )
    )
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_neighbors(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    limit = kg_core.clamp_int(getattr(args, "limit", None) or 80, 1, 600, 80)
    result = kg_core.neighbors(
        dataset=dataset,
        id=args.id,
        edge_type=args.edge_type or None,
        direction=args.direction,
        limit=limit,
        db_path=db_path,
    )
    if result is None:
        return EXIT_DATA, {"error": f"节点不存在: {args.id}", "dataset": dataset, "id": args.id}
    if args.json:
        return EXIT_OK, result
    lines = [
        f"{result['label']}（{result['node']}）｜边类型 {result['edge_type'] or '全部'}"
        f"｜方向 {result['direction']}｜邻居 {result['count']} 个"
        f"｜{'已截断' if result['truncated'] else '完整'}"
    ]
    lines.append(
        render_table(
            ["边类型", "方向", "类型", "标签", "摘要"],
            [
                [n["edge_type"], n["direction"], n["type"], n["label"], n.get("subtitle", "")]
                for n in result["neighbors"]
            ],
        )
    )
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_path(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    result = kg_core.path(
        dataset=dataset, src=args.src, dst=args.dst, max_hops=args.max_hops, db_path=db_path
    )
    if not result.get("found"):
        code = EXIT_DATA
        text = result.get("error", "未找到路径")
        return code, {"error": text, **result}
    if args.json:
        return EXIT_OK, result
    lines = [f"{result['src']} → {result['dst']}｜{result['hops']} 跳"]
    chain = [f"0. {result['nodes'][0]['label']}  ({result['nodes'][0]['id']})"]
    for idx, edge in enumerate(result["edges"], start=1):
        node = result["nodes"][idx]
        chain.append(
            f"   --{edge['edge_label']}({edge['type']})--> "
            f"{node['label']}  ({node['id']})"
        )
        chain.append(f"{idx}. {node['label']}  ({node['id']})")
    lines.append("\n".join(chain))
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_stats(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    result = kg_core.stats(dataset=dataset, db_path=db_path)
    if args.json:
        return EXIT_OK, result
    meta = result.get("meta") or {}
    lines = [
        f"数据集 {result['dataset']}（{result['dataset_label']}）"
        f"｜构建于 {meta.get('built_at', '未知')}"
    ]
    lines.append(section("节点"))
    lines.append(
        render_table(
            ["类型", "中文", "数量"],
            [
                [t, result["node_type_labels"].get(t, ""), c]
                for t, c in sorted(result["node_counts"].items(), key=lambda kv: -kv[1])
            ],
        )
    )
    lines.append(section("边"))
    lines.append(
        render_table(
            ["类型", "中文", "数量"],
            [
                [t, result["edge_type_labels"].get(t, ""), c]
                for t, c in sorted(result["edge_counts"].items(), key=lambda kv: -kv[1])
            ],
        )
    )
    quality = result.get("quality") or {}
    if quality:
        lines.append(section("数据质量"))
        lines.append(kv_block([(k, v) for k, v in quality.items()]))
    tops = [
        ("热门机构", result["top"]["organizations"]),
        ("热门起草单位", result["top"]["draft_units"]),
        ("高产起草人", result["top"]["persons"]),
        ("ICS 一级领域", result["top"]["ics_level1"]),
    ]
    for title, items in tops:
        lines.append(section(f"Top {title}"))
        lines.append(
            render_table(
                ["ID", "标签", "摘要"],
                [[item["id"], item["label"], item.get("subtitle", "")] for item in items],
            )
        )
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_overview(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    limit = kg_core.clamp_int(getattr(args, "limit", None) or 240, 10, 600, 240)
    result = kg_core.overview(
        dataset=dataset,
        mode=args.mode,
        min_weight=args.min_weight,
        limit=limit,
        db_path=db_path,
    )
    if args.json:
        return EXIT_OK, result
    labels = {node["id"]: node["label"] for node in result["nodes"]}
    lines = [
        f"数据集 {dataset}｜模式 {result['mode']}｜权重下限 {result['min_weight']}"
        f"｜节点 {len(result['nodes'])}｜边 {len(result['edges'])}",
        f"说明：{result['note']}",
    ]
    rows = [
        [edge["props"].get("weight", 0), labels.get(edge["source"], edge["source"]),
         labels.get(edge["target"], edge["target"]), edge["type"]]
        for edge in sorted(
            result["edges"], key=lambda e: -int(e["props"].get("weight", 0) or 0)
        )
    ]
    lines.append(section("Top 关联（按权重）"))
    lines.append(render_table(["权重", "源", "目标", "类型"], rows[:40]))
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_sql(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    limit = kg_core.clamp_int(
        getattr(args, "limit", None) or kg_core.SQL_DEFAULT_ROWS,
        1,
        kg_core.SQL_MAX_ROWS,
        kg_core.SQL_DEFAULT_ROWS,
    )
    result = kg_core.sql(dataset=dataset, sql=args.statement, limit=limit, db_path=db_path)
    if args.json:
        return EXIT_OK, result
    lines = [
        f"数据集 {result['dataset']}｜{result['row_count']} 行"
        f"（上限 {result['limit']}）｜{'已截断' if result['truncated'] else '完整'}"
    ]
    lines.append(render_table(result["columns"], result["rows"]))
    return EXIT_OK, {"_text": "\n".join(lines), **result}


def cmd_mine(args: argparse.Namespace, dataset: str, db_path: str | None) -> tuple[int, dict]:
    from mcp_server import call_mining, discover_mining_specs, load_mining

    module = load_mining()
    if module is None:
        return EXIT_DATA, {
            "error": "mining/ 包不可用：数据挖掘扩展尚未安装，"
                     "请先实现 mining/ 包（暴露 mine_* 函数或 TOOLS/mcp_tools()）",
            "dataset": dataset,
            "available": False,
        }
    specs = discover_mining_specs(module)
    if args.tool is None or args.list:
        payload = {
            "dataset": dataset,
            "available": True,
            "tools": [
                {
                    "name": spec["name"],
                    "description": spec.get("description") or "",
                }
                for spec in specs
            ],
        }
        if args.json:
            return EXIT_OK, payload
        return EXIT_OK, {
            "_text": "可用挖掘工具：\n"
            + render_table(
                ["工具", "说明"],
                [[spec["name"], (spec.get("description") or "").splitlines()[0]
                  if spec.get("description") else ""] for spec in specs],
            ),
            **payload,
        }

    wanted = args.tool if args.tool.startswith("kg_mine_") else f"kg_mine_{args.tool}"
    spec = next((item for item in specs if item["name"] == wanted), None)
    if spec is None:
        return EXIT_USAGE, {
            "error": f"未知挖掘工具: {args.tool}（可用：{', '.join(s['name'] for s in specs) or '无'}）"
        }
    params: dict[str, Any] = {}
    if args.params:
        try:
            params = json.loads(args.params)
        except json.JSONDecodeError as exc:
            return EXIT_USAGE, {"error": f"--params 不是合法 JSON: {exc}"}
        if not isinstance(params, dict):
            return EXIT_USAGE, {"error": "--params 必须是 JSON 对象"}
    result = call_mining(spec["handler"], wanted, params, dataset, db_path)
    if args.json:
        return EXIT_OK, {"tool": wanted, "dataset": dataset, "result": result}
    if isinstance(result, (dict, list)):
        text = json.dumps(result, ensure_ascii=False, indent=2)
    else:
        text = str(result)
    return EXIT_OK, {"tool": wanted, "dataset": dataset, "result": result, "_text": text}


COMMANDS = {
    "search": cmd_search,
    "node": cmd_node,
    "expand": cmd_expand,
    "neighbors": cmd_neighbors,
    "path": cmd_path,
    "stats": cmd_stats,
    "overview": cmd_overview,
    "mine": cmd_mine,
    "sql": cmd_sql,
}


# --------------------------------------------------------------------------- #
# argparse
# --------------------------------------------------------------------------- #
def add_common(parser: argparse.ArgumentParser, suppress: bool) -> None:
    """通用选项；子命令用 SUPPRESS 默认值，使顶层同名选项不被覆盖。"""
    default = argparse.SUPPRESS if suppress else None
    parser.add_argument(
        "--dataset",
        choices=sorted(kg_core.DATASETS),
        default=default,
        help="数据集：compulsory(强制性) / recommended(推荐性) / guidance(指导性技术文件)",
    )
    parser.add_argument(
        "--db", default=default, help="覆盖默认数据集的 SQLite 路径（只读）"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS if suppress else False,
        help="输出机器可读 JSON（agent 友好）",
    )
    parser.add_argument(
        "--limit", type=int, default=default, help="返回条数上限（各子命令有默认值与上限）"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kg_cli.py",
        description=(
            "国家标准知识图谱只读命令行：搜索/详情/子图/邻居/路径/统计/全景/挖掘/只读 SQL。"
            "不写库、不联网。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  kg_cli.py stats\n"
            "  kg_cli.py search GB1002 --limit 5\n"
            "  kg_cli.py node std:GB1002-2024 --json\n"
            "  kg_cli.py neighbors org:工业和信息化部 --edge-type ADMINISTERED_BY --limit 20\n"
            "  kg_cli.py path std:GB1002-2024 org:工业和信息化部\n"
            "  kg_cli.py overview --mode org --min-weight 50 --limit 30\n"
            "  kg_cli.py sql \"SELECT type, COUNT(*) c FROM nodes GROUP BY type\"\n"
            "退出码：0 成功 / 1 运行时错误 / 2 参数错误 / 3 数据缺失"
        ),
    )
    add_common(parser, suppress=False)
    sub = parser.add_subparsers(dest="command", metavar="<子命令>")

    p_search = sub.add_parser("search", help="搜索节点")
    p_search.add_argument("query", help="关键词（标准号/标准名/机构/起草单位/起草人/ICS）")
    p_search.add_argument("--type", choices=sorted(kg_core.NODE_TYPE_LABELS), help="限定节点类型")
    add_common(p_search, suppress=True)

    p_node = sub.add_parser("node", help="节点详情 + 分组关联")
    p_node.add_argument("id", help="节点 ID，如 std:GB1002-2024")
    add_common(p_node, suppress=True)

    p_expand = sub.add_parser("expand", help="节点一跳子图（含 ICS 祖先链）")
    p_expand.add_argument("id", help="中心节点 ID")
    add_common(p_expand, suppress=True)

    p_neighbors = sub.add_parser("neighbors", help="扁平邻居列表")
    p_neighbors.add_argument("id", help="节点 ID")
    p_neighbors.add_argument(
        "--edge-type", choices=sorted(kg_core.EDGE_TYPE_LABELS), help="限定边类型"
    )
    p_neighbors.add_argument(
        "--direction", choices=["both", "in", "out"], default="both", help="边方向（默认 both）"
    )
    add_common(p_neighbors, suppress=True)

    p_path = sub.add_parser("path", help="两节点最短关联路径")
    p_path.add_argument("src", help="起点节点 ID")
    p_path.add_argument("dst", help="终点节点 ID")
    p_path.add_argument("--max-hops", type=int, default=4, help="最大跳数（1-6，默认 4）")
    add_common(p_path, suppress=True)

    p_stats = sub.add_parser("stats", help="数据集统计与热门入口")
    add_common(p_stats, suppress=True)

    p_overview = sub.add_parser("overview", help="聚合全景网络")
    p_overview.add_argument(
        "--mode", choices=["org-ics", "org"], default="org-ics", help="聚合模式（默认 org-ics）"
    )
    p_overview.add_argument("--min-weight", type=int, default=2, help="边权重下限（默认 2）")
    add_common(p_overview, suppress=True)

    p_mine = sub.add_parser("mine", help="数据挖掘工具（需 mining/ 包）")
    p_mine.add_argument("tool", nargs="?", help="挖掘工具名（可省，省略时列出全部）")
    p_mine.add_argument("--list", action="store_true", help="列出可用挖掘工具")
    p_mine.add_argument("--params", help='JSON 对象形式的工具参数，如 \'{"top": 10}\'')
    add_common(p_mine, suppress=True)

    p_sql = sub.add_parser("sql", help="只读 SQL（SELECT/WITH，自动强制 LIMIT）")
    p_sql.add_argument("statement", help="单条 SELECT/WITH 语句")
    add_common(p_sql, suppress=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return EXIT_USAGE

    dataset = getattr(args, "dataset", None) or kg_core.DEFAULT_DATASET
    db_override = getattr(args, "db", None)
    args.json = bool(getattr(args, "json", False))

    try:
        dataset, resolved = kg_core.resolve_db(dataset, db_override)
    except kg_core.DatasetError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return EXIT_DATA
    db_path = str(resolved)

    handler = COMMANDS[args.command]
    try:
        code, payload = handler(args, dataset, db_path)
    except kg_core.QueryError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        if args.json:
            print(json.dumps({"error": str(exc), "dataset": dataset}, ensure_ascii=False))
        return EXIT_USAGE
    except kg_core.DatasetError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return EXIT_DATA
    except BrokenPipeError:
        return EXIT_OK
    except Exception as exc:  # noqa: BLE001 - CLI 兜底：打印后以非零码退出
        print(f"内部错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        body = {k: v for k, v in payload.items() if k != "_text"}
        print(json.dumps(body, ensure_ascii=False, indent=2))
    elif "_text" in payload:
        print(payload["_text"])
    elif "error" in payload:
        print(f"错误：{payload['error']}", file=sys.stderr)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if code != EXIT_OK and payload.get("error"):
        print(f"错误：{payload['error']}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
