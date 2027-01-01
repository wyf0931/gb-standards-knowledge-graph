#!/usr/bin/env python3
"""由各数据集的 GB JSON 构建轻量级图数据库（每个数据集一个独立的 SQLite）。

数据集（互不混合，各写各的库）：
  compulsory  : data/compulsory/gb_compulsory_current_all.json   -> data/compulsory/graph.sqlite
  recommended : data/recommended/gb_recommended_current_all.json -> data/recommended/graph.sqlite
  guidance    : data/guidance/gb_guidance_current_all.json       -> data/guidance/graph.sqlite

图模型（属性图 Property Graph，SQLite 存储）：
节点 nodes(id, type, label, props)
  标准        standard      id = std:<STD_CODE4>
  机构        organization  id = org:<名称>（主管部门 CD_NAME + 归口单位 TA_NAME 按名称合并）
  起草单位    draft_unit    id = unit:<名称>
  起草人      person        id = person:<DRAFT_STAFF_INFO 中的 32 位 ID>
  ICS 分类    ics           id = ics:<ICS 代码>（层级：一级 / 二级 / 三级）
边 edges(src, dst, type, props)
  ADMINISTERED_BY     标准 -> 机构（主管部门，来自 CD_NAME）
  OVERSEEN_BY         标准 -> 机构（归口单位，来自 TA_NAME）
  DRAFTED_BY_UNIT     标准 -> 起草单位（DRAFT_UNIT，按顿号等分隔）
  DRAFTED_BY_PERSON   标准 -> 起草人（DRAFT_STAFF_INFO）
  CLASSIFIED_AS       标准 -> ICS 最深分类节点（ICS_NAME1_FULL）
  ICS_CHILD_OF        ICS 子级 -> ICS 父级

用法:
    .venv/bin/python build_graph.py
    .venv/bin/python build_graph.py --dataset recommended
    .venv/bin/python build_graph.py --dataset guidance
    .venv/bin/python build_graph.py --dataset all
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# 数据集 -> (源 JSON, 输出 SQLite, 展示名)，每个数据集完全独立
DATASETS: dict[str, dict] = {
    "compulsory": {
        "label": "强制性",
        "source": BASE_DIR / "data" / "compulsory" / "gb_compulsory_current_all.json",
        "db": BASE_DIR / "data" / "compulsory" / "graph.sqlite",
    },
    "recommended": {
        "label": "推荐性",
        "source": BASE_DIR / "data" / "recommended" / "gb_recommended_current_all.json",
        "db": BASE_DIR / "data" / "recommended" / "graph.sqlite",
    },
    "guidance": {
        "label": "指导性技术文件",
        "source": BASE_DIR / "data" / "guidance" / "gb_guidance_current_all.json",
        "db": BASE_DIR / "data" / "guidance" / "graph.sqlite",
    },
}

# 以下两个路径在 configure_dataset() 中按 --dataset 重写（默认 compulsory）
SOURCE_JSON = DATASETS["compulsory"]["source"]
DB_PATH = DATASETS["compulsory"]["db"]
CURRENT_DATASET = "compulsory"

# 起草单位分隔符：中文顿号为主；兼容制表符/分号/换行。
# 注意：'/' 不切分（例如 "A有限公司/国家检测中心" 是同一机构的双重名称）。
UNIT_SEPARATORS = set("、\t\r\n;；")

NODE_TYPES = ("standard", "organization", "draft_unit", "person", "ics")
EDGE_TYPES = (
    "ADMINISTERED_BY",
    "OVERSEEN_BY",
    "DRAFTED_BY_UNIT",
    "DRAFTED_BY_PERSON",
    "CLASSIFIED_AS",
    "ICS_CHILD_OF",
)


def clean_text(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_unit_name(value: str, repair_paren: bool = False) -> str:
    """规范起草单位名称：统一全角括号、合并空白、去掉句末「等」。"""
    name = re.sub(r"\s+", " ", value).strip()
    name = name.replace("(", "（").replace(")", "）")
    if repair_paren and name.count("（") > name.count("）"):
        # 源字段括号不平衡且缺失右括号（如截断的 "宝马（中国"），补齐右括号
        name += "）" * (name.count("（") - name.count("）"))
    name = re.sub(r"等$", "", name).strip()
    return name


def normalize_person_name(value: str) -> str:
    """规范起草人姓名：中文名去空白（如「张  琦」->「张琦」），含字母则保留单空格。"""
    name = str(value).strip()
    if re.search(r"[A-Za-z]", name):
        return re.sub(r"\s+", " ", name)
    return re.sub(r"\s+", "", name)


def split_cd_names(raw: str) -> list[str]:
    """CD_NAME 主管部门：唯一含「、」的值是联合主管部门，按「、」拆成多个机构。"""
    name = clean_text(raw)
    if not name:
        return []
    return [part.strip() for part in name.split("、") if part.strip()]


def split_draft_units(raw: str) -> tuple[list[str], bool]:
    """拆分 DRAFT_UNIT，返回 (单位列表, 括号是否平衡)。

    在括号平衡的字段中，括号内的顿号不切分：
      例 "林德集团（苏州、宁波、厦门）公司" 保持为一个机构。
    若字段括号不平衡（源数据缺失右括号），无法可靠追踪层级，则回退为全部按分隔符切分。
    末尾「等」会去掉（如 "XX有限公司"）。
    """
    if not raw:
        return [], True
    s = str(raw).replace("\r\n", "\n").replace("\r", "\n")

    depth = 0
    balanced = True
    for ch in s:
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth -= 1
            if depth < 0:
                balanced = False
        if depth < 0:
            depth = 0
    if depth != 0:
        balanced = False

    raw_tokens: list[str]
    if balanced:
        raw_tokens = []
        buf: list[str] = []
        depth = 0
        for ch in s:
            if ch in "（(":
                depth += 1
                buf.append(ch)
            elif ch in "）)":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif ch in UNIT_SEPARATORS and depth == 0:
                raw_tokens.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
        raw_tokens.append("".join(buf))
    else:
        raw_tokens = re.split(r"[、\t\r\n;；]+", s)

    result: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        name = normalize_unit_name(token, repair_paren=not balanced)
        if len(name) < 2:
            continue
        if name not in seen:
            seen.add(name)
            result.append(name)
    return result, balanced


def parse_ics_path(raw: str) -> list[tuple[str, str]]:
    """解析 ICS_NAME1_FULL，如 '29_电气工程/29.120_电工器件/29.120.30_插头...'。"""
    path: list[tuple[str, str]] = []
    for seg in (raw or "").split("/"):
        seg = seg.strip()
        if not seg:
            continue
        if "_" not in seg:
            raise ValueError(f"无法解析的 ICS 段: {seg!r}")
        code, name = seg.split("_", 1)
        code = code.strip()
        name = name.strip()
        if not code and not name:
            # 源数据中的空占位段（如 "03_社会学.../_"），忽略但保留已有上级路径
            continue
        if not code or not name:
            raise ValueError(f"无法解析的 ICS 段: {seg!r}")
        path.append((code, name))
    return path


def add_edge(
    edges: dict[tuple[str, str, str], dict],
    src: str,
    dst: str,
    edge_type: str,
    props: dict | None = None,
) -> None:
    key = (src, dst, edge_type)
    if key not in edges:
        edges[key] = props or {}


def choose_label(counter: Counter, fallback: str) -> str:
    if not counter:
        return fallback
    return counter.most_common(1)[0][0]


def configure_dataset(name: str) -> dict:
    global SOURCE_JSON, DB_PATH, CURRENT_DATASET
    ds = DATASETS[name]
    SOURCE_JSON = ds["source"]
    DB_PATH = ds["db"]
    CURRENT_DATASET = name
    return ds


def build_graph() -> int:
    ds = DATASETS[CURRENT_DATASET]
    if not SOURCE_JSON.exists():
        print(
            f"错误：找不到源数据 {SOURCE_JSON}，请先运行 "
            f"fetch_gb.py --dataset {CURRENT_DATASET} 并生成全量 JSON",
            file=sys.stderr,
        )
        return 1

    try:
        records = json.loads(SOURCE_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：读取源数据失败 {SOURCE_JSON}: {exc}", file=sys.stderr)
        return 1
    if not isinstance(records, list):
        print(f"错误：源数据格式不是数组: {SOURCE_JSON}", file=sys.stderr)
        return 1
    print(f"读取源数据: {len(records)} 条标准（数据集 {CURRENT_DATASET} / {ds['label']}）")

    # 累积器
    standards: dict[str, dict] = {}
    orgs: dict[str, dict] = defaultdict(
        lambda: {
            "cd_codes": set(),
            "ta_codes": set(),
            "roles": set(),
            "standard_ids": set(),
        }
    )
    units: dict[str, dict] = defaultdict(lambda: {"standard_ids": set()})
    persons: dict[str, dict] = defaultdict(
        lambda: {"names": Counter(), "standard_ids": set()}
    )
    ics_nodes: dict[str, dict] = defaultdict(
        lambda: {"names": Counter(), "standard_ids": set(), "children": set()}
    )
    edges: dict[tuple[str, str, str], dict] = {}

    stats = Counter()
    parse_warnings: list[str] = []

    for rec in records:
        code4 = clean_text(rec.get("STD_CODE4"))
        if not code4:
            stats["skip_no_code4"] += 1
            continue
        std_id = f"std:{code4}"
        raw_code3 = clean_text(rec.get("STD_CODE3")) or code4
        name = clean_text(rec.get("C_C_NAME"))
        if not name:
            name = clean_text(rec.get("C_NAME")) or raw_code3

        standards[std_id] = {
            "std_code4": code4,
            "std_code3": raw_code3,
            "name": name,
            "en_name": clean_text(rec.get("C_E_NAME")),
            "issue_date": clean_text(rec.get("ISSUE_DATE")),
            "act_date": clean_text(rec.get("ACT_DATE")),
            "state": clean_text(rec.get("STATE2")),
            "type": clean_text(rec.get("STD_TYPE")),
            "nature": clean_text(rec.get("STD_NATURE")),
            "ccs": clean_text(rec.get("CCS")),
            "ics": clean_text(rec.get("ICS")),
            "plan_code": clean_text(rec.get("C_PLAN_CODE")),
            "org_scope": clean_text(rec.get("ORG_SCOPE")),
            "domain": clean_text(rec.get("STD_DOMAIN")),
        }

        # 1) 主管部门 CD_NAME（联合部门按「、」拆分）
        cd_code = clean_text(rec.get("CD_CODE"))
        cd_names = split_cd_names(rec.get("CD_NAME") or "")
        if not cd_names:
            stats["std_without_cd"] += 1
        for org_name in cd_names:
            acc = orgs[org_name]
            acc["roles"].add("主管部门")
            if cd_code:
                acc["cd_codes"].add(cd_code)
            acc["standard_ids"].add(std_id)
            add_edge(edges, std_id, f"org:{org_name}", "ADMINISTERED_BY")

        # 2) 归口单位 TA_NAME（不按「、」拆分，绝不能拆：
        #    "全国测量、控制和实验室电器设备安全标准化技术委员会" 本身含顿号）
        ta_name = clean_text(rec.get("TA_NAME"))
        ta_code = clean_text(rec.get("TA_CODE"))
        if not ta_name:
            stats["std_without_ta"] += 1
        else:
            acc = orgs[ta_name]
            acc["roles"].add("归口单位")
            if ta_code:
                acc["ta_codes"].add(ta_code)
            acc["standard_ids"].add(std_id)
            add_edge(
                edges,
                std_id,
                f"org:{ta_name}",
                "OVERSEEN_BY",
                {"ta_code": ta_code} if ta_code else None,
            )

        # 3) 起草单位 DRAFT_UNIT
        raw_units = str(rec.get("DRAFT_UNIT") or "")
        if not raw_units.strip():
            stats["std_without_draft_unit"] += 1
        else:
            unit_names, balanced = split_draft_units(raw_units)
            if not balanced:
                stats["fields_unbalanced_parens"] += 1
                parse_warnings.append(
                    f"{code4} DRAFT_UNIT 括号不平衡，已回退为全部按「、」切分"
                )
            if not unit_names:
                stats["std_without_draft_unit"] += 1
            for unit_name in unit_names:
                units[unit_name]["standard_ids"].add(std_id)
                add_edge(edges, std_id, f"unit:{unit_name}", "DRAFTED_BY_UNIT")

        # 4) ICS_NAME1_FULL 层级分类
        raw_ics = clean_text(rec.get("ICS_NAME1_FULL"))
        if not raw_ics:
            stats["std_without_ics"] += 1
        else:
            try:
                path = parse_ics_path(raw_ics)
            except ValueError as exc:
                stats["ics_parse_error"] += 1
                parse_warnings.append(f"{code4}: {exc}")
                path = []
            if not path and raw_ics:
                stats["ics_only_empty_segment"] += 1
            if path:
                for idx, (ics_code, ics_name) in enumerate(path):
                    node = ics_nodes[ics_code]
                    node["names"][ics_name] += 1
                    parent_code = path[idx - 1][0] if idx > 0 else ""
                    node["parent"] = parent_code
                    node["level"] = ics_code.count(".") + 1
                    node["root_code"] = ics_code.split(".", 1)[0]
                    if parent_code:
                        # 父子层级关系（child -> parent），节点稍后统一创建
                        add_edge(
                            edges,
                            f"ics:{ics_code}",
                            f"ics:{parent_code}",
                            "ICS_CHILD_OF",
                        )
                leaf_code = path[-1][0]
                ics_nodes[leaf_code]["standard_ids"].add(std_id)
                add_edge(
                    edges,
                    std_id,
                    f"ics:{leaf_code}",
                    "CLASSIFIED_AS",
                    {"raw": raw_ics},
                )

        # 5) 起草人 DRAFT_STAFF_INFO（以哈希 ID 为唯一键，避免同名混淆）
        raw_staff_info = rec.get("DRAFT_STAFF_INFO")
        info: dict = {}
        if isinstance(raw_staff_info, str) and raw_staff_info.strip():
            try:
                parsed = json.loads(raw_staff_info)
                if isinstance(parsed, dict):
                    info = parsed
                else:
                    stats["staff_info_not_object"] += 1
            except json.JSONDecodeError:
                stats["staff_info_bad_json"] += 1
                parse_warnings.append(f"{code4}: DRAFT_STAFF_INFO JSON 解析失败")

        if not info:
            stats["std_without_staff_info"] += 1
            if clean_text(rec.get("DRAFT_STAFF")):
                stats["std_with_staff_text_but_no_info"] += 1
        else:
            seen_persons: set[str] = set()
            for raw_person_name, raw_pid in info.items():
                pid = clean_text(raw_pid).upper()
                person_name = normalize_person_name(str(raw_person_name))
                if not pid or not person_name:
                    stats["staff_invalid_items"] += 1
                    continue
                if pid in seen_persons:
                    continue
                seen_persons.add(pid)
                acc = persons[pid]
                acc["names"][person_name] += 1
                acc["standard_ids"].add(std_id)
                add_edge(edges, std_id, f"person:{pid}", "DRAFTED_BY_PERSON")

    # 组装节点
    nodes: dict[str, dict] = {}

    for std_id, props in standards.items():
        nodes[std_id] = {
            "type": "standard",
            "label": props["std_code3"],
            "props": props,
        }

    for org_name, acc in orgs.items():
        props = {
            "name": org_name,
            "roles": sorted(acc["roles"]),
            "cd_codes": sorted(acc["cd_codes"]),
            "ta_codes": sorted(acc["ta_codes"]),
            "codes": sorted(acc["cd_codes"] | acc["ta_codes"]),
            "standard_count": len(acc["standard_ids"]),
        }
        nodes[f"org:{org_name}"] = {
            "type": "organization",
            "label": org_name,
            "props": props,
        }

    for unit_name, acc in units.items():
        props = {"name": unit_name, "standard_count": len(acc["standard_ids"])}
        nodes[f"unit:{unit_name}"] = {
            "type": "draft_unit",
            "label": unit_name,
            "props": props,
        }

    for pid, acc in persons.items():
        aliases = sorted(acc["names"].keys())
        label = choose_label(acc["names"], aliases[0] if aliases else pid)
        props = {
            "person_id": pid,
            "name": label,
            "aliases": aliases,
            "standard_count": len(acc["standard_ids"]),
        }
        nodes[f"person:{pid}"] = {"type": "person", "label": label, "props": props}

    ics_children: dict[str, list[str]] = defaultdict(list)
    for ics_code, acc in ics_nodes.items():
        parent_code = acc.get("parent", "")
        if parent_code:
            ics_children[parent_code].append(ics_code)

    def ics_subtree_count(code: str) -> int:
        return len(ics_nodes[code]["standard_ids"]) + sum(
            ics_subtree_count(child) for child in ics_children.get(code, [])
        )

    for ics_code, acc in ics_nodes.items():
        label = choose_label(acc["names"], ics_code)
        level = int(acc.get("level", ics_code.count(".") + 1))
        parent_code = acc.get("parent", "")
        props = {
            "code": ics_code,
            "name": label,
            "level": level,
            "parent": parent_code,
            "root_code": acc.get("root_code", ics_code.split(".", 1)[0]),
            "standard_count": len(acc["standard_ids"]),
            "subtree_standard_count": ics_subtree_count(ics_code),
        }
        nodes[f"ics:{ics_code}"] = {"type": "ics", "label": label, "props": props}

    # 全图度数（无向视角的关联边数）
    degree: Counter[str] = Counter()
    for src, dst, _edge_type in edges:
        degree[src] += 1
        degree[dst] += 1
    for node_id, node in nodes.items():
        node["props"]["degree"] = degree.get(node_id, 0)

    # 清理指向不存在节点的边（正常情况下不应出现）
    missing_edges = [
        key
        for key in edges
        if key[0] not in nodes or key[1] not in nodes
    ]
    for key in missing_edges:
        edges.pop(key, None)
    if missing_edges:
        parse_warnings.append(f"移除指向不存在节点的边 {len(missing_edges)} 条")

    # 写入 SQLite（先写临时文件，成功后原子替换）
    tmp_db = DB_PATH.with_suffix(".sqlite.tmp")
    for suffix in ("", "-journal", "-wal", "-shm"):
        candidate = Path(str(DB_PATH) + suffix)
        if candidate.exists():
            candidate.unlink()
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    try:
        conn.executescript(
            """
            PRAGMA synchronous = OFF;
            PRAGMA journal_mode = MEMORY;
            CREATE TABLE nodes (
                id    TEXT PRIMARY KEY,
                type  TEXT NOT NULL,
                label TEXT NOT NULL,
                props TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE edges (
                src   TEXT NOT NULL,
                dst   TEXT NOT NULL,
                type  TEXT NOT NULL,
                props TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (src, dst, type)
            );
            CREATE TABLE meta (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        conn.executemany(
            "INSERT INTO nodes (id, type, label, props) VALUES (?, ?, ?, ?)",
            [
                (
                    node_id,
                    node["type"],
                    node["label"],
                    json.dumps(
                        node["props"], ensure_ascii=False, separators=(",", ":")
                    ),
                )
                for node_id, node in nodes.items()
            ],
        )

        conn.executemany(
            "INSERT INTO edges (src, dst, type, props) VALUES (?, ?, ?, ?)",
            [
                (
                    src,
                    dst,
                    edge_type,
                    json.dumps(props, ensure_ascii=False, separators=(",", ":")),
                )
                for (src, dst, edge_type), props in edges.items()
            ],
        )

        conn.executescript(
            """
            CREATE INDEX idx_nodes_type ON nodes(type);
            CREATE INDEX idx_nodes_label ON nodes(label);
            CREATE INDEX idx_edges_src ON edges(src);
            CREATE INDEX idx_edges_dst ON edges(dst);
            CREATE INDEX idx_edges_type ON edges(type);
            """
        )

        meta = {
            "built_at": datetime.now().isoformat(timespec="seconds"),
            "dataset": CURRENT_DATASET,
            "label": ds["label"],
            "source_file": str(SOURCE_JSON.relative_to(BASE_DIR)),
            "schema_version": 1,
            "node_types": list(NODE_TYPES),
            "edge_types": list(EDGE_TYPES),
            "counts": {
                "standards": len(standards),
                "organizations": len(orgs),
                "draft_units": len(units),
                "persons": len(persons),
                "ics_nodes": len(ics_nodes),
                "nodes": len(nodes),
                "edges": len(edges),
            },
            "stats": dict(stats),
            "warnings": parse_warnings[:50],
            "warnings_total": len(parse_warnings),
        }
        conn.executemany(
            "INSERT INTO meta (key, value) VALUES (?, ?)",
            [
                ("counts", json.dumps(meta["counts"], ensure_ascii=False)),
                ("stats", json.dumps(meta["stats"], ensure_ascii=False)),
                ("meta", json.dumps(meta, ensure_ascii=False)),
            ],
        )
        conn.commit()
        conn.execute("PRAGMA optimize")
    finally:
        conn.close()

    tmp_db.replace(DB_PATH)

    counts = meta["counts"]
    print("\n图数据库构建完成:", DB_PATH)
    print(f"  数据集        : {CURRENT_DATASET}（{ds['label']}）")
    print(f"  标准节点      : {counts['standards']}")
    print(f"  机构节点      : {counts['organizations']}（CD_NAME 与 TA_NAME 按名称合并）")
    print(f"  起草单位节点  : {counts['draft_units']}")
    print(f"  起草人节点    : {counts['persons']}（按 DRAFT_STAFF_INFO 的哈希 ID 去重）")
    print(f"  ICS 分类节点  : {counts['ics_nodes']}")
    print(f"  节点总数      : {counts['nodes']}")
    print(f"  边总数        : {counts['edges']}")
    print("\n数据质量统计:")
    for key in (
        "std_without_cd",
        "std_without_ta",
        "std_without_draft_unit",
        "std_without_ics",
        "std_without_staff_info",
        "std_with_staff_text_but_no_info",
        "fields_unbalanced_parens",
        "ics_only_empty_segment",
        "ics_parse_error",
        "staff_invalid_items",
        "skip_no_code4",
    ):
        if stats.get(key):
            print(f"  {key}: {stats[key]}")
    if parse_warnings:
        print(f"\n解析提示（前 5 条 / 共 {len(parse_warnings)} 条）:")
        for warning in parse_warnings[:5]:
            print("  -", warning)
    return 0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="由 GB JSON 构建 SQLite 属性图（按数据集）")
    p.add_argument(
        "--dataset",
        choices=[*sorted(DATASETS), "all"],
        default="compulsory",
        help="数据集：compulsory（默认）/ recommended / guidance / all=依次全部构建",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.dataset == "all":
        rc = 0
        for name in DATASETS:
            print(f"\n========== 数据集 {name} ==========")
            configure_dataset(name)
            rc = max(rc, build_graph())
        return rc
    configure_dataset(args.dataset)
    return build_graph()


if __name__ == "__main__":
    raise SystemExit(main())
