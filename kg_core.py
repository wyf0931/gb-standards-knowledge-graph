#!/usr/bin/env python3
"""国家标准知识图谱：只读 SQLite 图查询核心层。

单一事实源（SSOT）：`serve.py`（HTTP API）、`kg_cli.py`（CLI）、`mcp_server.py`
（MCP stdio server）三套入口全部复用本模块的查询实现，保证口径、返回结构一致。

数据集（各自独立 SQLite，不合并）：
    compulsory  -> data/compulsory/graph.sqlite
    recommended -> data/recommended/graph.sqlite
    guidance    -> data/guidance/graph.sqlite

安全边界：所有连接一律 `mode=ro`（只读），`sql()` 额外做语句白名单 + 强制 LIMIT
+ 执行步数/时间上限，永不写库。
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent

# 数据集 -> 独立图数据库（与 build_graph.py / serve.py 保持一致）
DATASETS: dict[str, dict[str, Any]] = {
    "compulsory": {
        "label": "强制性",
        "subtitle": "强制性 · 现行",
        "db": BASE_DIR / "data" / "compulsory" / "graph.sqlite",
    },
    "recommended": {
        "label": "推荐性",
        "subtitle": "推荐性 · 现行",
        "db": BASE_DIR / "data" / "recommended" / "graph.sqlite",
    },
    "guidance": {
        "label": "指导性技术文件",
        "subtitle": "指导性技术文件 · 现行",
        "db": BASE_DIR / "data" / "guidance" / "graph.sqlite",
    },
}
DEFAULT_DATASET = "compulsory"

NODE_TYPE_LABELS = {
    "standard": "国家标准",
    "organization": "机构（主管/归口）",
    "draft_unit": "起草单位",
    "person": "起草人",
    "ics": "ICS 分类",
}
EDGE_TYPE_LABELS = {
    "ADMINISTERED_BY": "主管部门",
    "OVERSEEN_BY": "归口单位",
    "DRAFTED_BY_UNIT": "起草单位",
    "DRAFTED_BY_PERSON": "起草人",
    "CLASSIFIED_AS": "ICS 分类",
    "ICS_CHILD_OF": "上级 ICS",
    "ORG_ICS": "涉及标准数",
    "ORG_ORG": "共同参与标准数",
}
TYPE_CODES = {
    "standard": 1,
    "organization": 2,
    "ics": 3,
    "draft_unit": 4,
    "person": 5,
}

BRIEF_PROP_KEYS: dict[str, tuple[str, ...]] = {
    "standard": (
        "std_code4",
        "std_code3",
        "name",
        "issue_date",
        "act_date",
        "state",
        "type",
        "nature",
        "degree",
    ),
    "organization": ("name", "roles", "standard_count", "degree"),
    "draft_unit": ("name", "standard_count", "degree"),
    "person": ("name", "standard_count", "degree"),
    "ics": (
        "code",
        "name",
        "level",
        "parent",
        "root_code",
        "standard_count",
        "subtree_standard_count",
        "degree",
    ),
}

# 每次查询的执行上限（步数 + 墙钟秒），防止任意 SQL 拖垮服务
SQL_MAX_ROWS = 1000
SQL_DEFAULT_ROWS = 100
SQL_MAX_STEPS = 20_000_000
SQL_TIME_BUDGET = 5.0


class DatasetError(LookupError):
    """数据集不存在或未构建。"""


class QueryError(ValueError):
    """SQL 被拒绝或查询失败。"""


# --------------------------------------------------------------------------- #
# 连接与数据集
# --------------------------------------------------------------------------- #
def dataset_names() -> list[str]:
    return list(DATASETS)


def resolve_db(dataset: str | None = None, db_path: str | Path | None = None) -> tuple[str, Path]:
    """返回 (数据集名, 数据库路径)。`db_path` 覆盖该数据集的默认库（--db 参数）。"""
    name = dataset or DEFAULT_DATASET
    if name not in DATASETS:
        raise DatasetError(
            f"未知数据集: {name}（可选：{' / '.join(DATASETS)}）"
        )
    path = Path(db_path).expanduser() if db_path else DATASETS[name]["db"]
    if not path.exists():
        raise DatasetError(
            f"数据集 {name} 尚未构建图数据库（{path}），请先运行 "
            f".venv/bin/python build_graph.py --dataset {name}"
        )
    return name, path


def dataset_available(name: str) -> bool:
    return name in DATASETS and Path(DATASETS[name]["db"]).exists()


@contextmanager
def db(dataset: str | None = None, db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """只读连接（mode=ro），永不写库。"""
    _name, path = resolve_db(dataset, db_path)
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def available_datasets() -> list[str]:
    return [name for name in DATASETS if dataset_available(name)]


# --------------------------------------------------------------------------- #
# 基础解析（与 build_graph.py 写入的 props 键对齐）
# --------------------------------------------------------------------------- #
def parse_json(raw: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}


def brief_props(node_type: str, props: dict) -> dict:
    keep = BRIEF_PROP_KEYS.get(node_type, ())
    bprops = {k: props[k] for k in keep if k in props}
    bprops.setdefault("degree", props.get("degree", 0))
    return bprops


def brief_node(row: sqlite3.Row) -> dict:
    props = parse_json(row["props"])
    return {
        "id": row["id"],
        "type": row["type"],
        "label": row["label"],
        "props": brief_props(row["type"], props),
    }


def node_subtitle(node_type: str, props: dict) -> str:
    if node_type == "standard":
        return " · ".join(
            part
            for part in (
                props.get("issue_date") or "日期未知",
                props.get("type", ""),
                props.get("state", ""),
            )
            if part
        )
    if node_type == "organization":
        roles = "/".join(props.get("roles") or [])
        return f"{roles} · {props.get('standard_count', 0)} 项标准"
    if node_type == "ics":
        code = props.get("code", "")
        direct = props.get("standard_count", 0)
        subtree = props.get("subtree_standard_count", direct)
        return f"ICS {code} · 直接 {direct} 项 / 含下级 {subtree} 项"
    return f"参与 {props.get('standard_count', 0)} 项标准"


def public_node(row: sqlite3.Row) -> dict:
    props = parse_json(row["props"])
    node_type = row["type"]
    return {
        "id": row["id"],
        "type": node_type,
        "type_label": NODE_TYPE_LABELS.get(node_type, node_type),
        "label": row["label"],
        "props": props,
        "subtitle": node_subtitle(node_type, props),
    }


# --------------------------------------------------------------------------- #
# search / node / expand / neighbors / path / stats / overview
# --------------------------------------------------------------------------- #
def search_items(
    query: str, node_type: str, limit: int, dataset: str = DEFAULT_DATASET,
    db_path: str | Path | None = None,
) -> list[dict]:
    q = query.strip()
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like = f"%{escaped}%"
    with db(dataset, db_path) as conn:
        rows = conn.execute(
            """
            SELECT n.id, n.type, n.label, n.props
            FROM nodes n
            WHERE (? = '' OR n.type = ?)
              AND (
                ? = ''
                OR n.label LIKE ? ESCAPE '\\'
                OR n.id LIKE ? ESCAPE '\\'
              )
            ORDER BY
              CASE WHEN n.label = ? THEN 0 ELSE 1 END,
              CASE n.type
                WHEN 'standard' THEN 1
                WHEN 'organization' THEN 2
                WHEN 'ics' THEN 3
                WHEN 'draft_unit' THEN 4
                ELSE 5
              END,
              CAST(COALESCE(json_extract(n.props, '$.degree'), 0) AS INTEGER) DESC,
              n.label
            LIMIT ?
            """,
            (node_type, node_type, q, like, like, q, limit),
        ).fetchall()
    items = []
    for row in rows:
        props = parse_json(row["props"])
        items.append(
            {
                "id": row["id"],
                "type": row["type"],
                "type_label": NODE_TYPE_LABELS.get(row["type"], row["type"]),
                "label": row["label"],
                "subtitle": node_subtitle(row["type"], props),
                "degree": props.get("degree", 0),
            }
        )
    return items


def search(
    dataset: str = DEFAULT_DATASET,
    q: str = "",
    type: str = "",
    limit: int = 30,
    db_path: str | Path | None = None,
) -> dict:
    """全文（标签/ID 子串）搜索节点。返回 {dataset, query, type, items}。"""
    name, _ = resolve_db(dataset, db_path)
    node_type = (type or "").strip()
    if node_type and node_type not in NODE_TYPE_LABELS:
        raise QueryError(
            f"未知节点类型: {node_type}（可选：{' / '.join(NODE_TYPE_LABELS)}）"
        )
    limit = clamp_int(limit, 1, 100, 30)
    items = search_items(q, node_type, limit, name, db_path)
    return {"dataset": name, "query": q, "type": node_type, "count": len(items), "items": items}


def node(
    dataset: str = DEFAULT_DATASET,
    id: str = "",
    db_path: str | Path | None = None,
) -> dict | None:
    """节点全量属性 + 分组关联（每组最多 24 个邻居）。"""
    name, _ = resolve_db(dataset, db_path)
    return api_node(id, name, db_path)


def api_node(
    node_id: str, dataset: str = DEFAULT_DATASET, db_path: str | Path | None = None
) -> dict | None:
    with db(dataset, db_path) as conn:
        row = conn.execute(
            "SELECT id, type, label, props FROM nodes WHERE id = ?", (node_id,)
        ).fetchone()
        if row is None:
            return None
        result = public_node(row)
        incident = conn.execute(
            """
            SELECT
              e.type AS etype,
              CASE WHEN e.src = ? THEN 'out' ELSE 'in' END AS direction,
              e.src AS esrc,
              e.dst AS edst,
              n.id AS nid,
              n.type AS ntype,
              n.label AS nlabel,
              n.props AS nprops
            FROM edges e
            JOIN nodes n
              ON n.id = CASE WHEN e.src = ? THEN e.dst ELSE e.src END
            WHERE e.src = ? OR e.dst = ?
            """,
            (node_id, node_id, node_id, node_id),
        ).fetchall()

    groups: dict[tuple[str, str, str], list[dict]] = {}
    for rec in incident:
        key = (rec["etype"], rec["direction"], rec["ntype"])
        nprops = parse_json(rec["nprops"])
        neighbor = {
            "id": rec["nid"],
            "type": rec["ntype"],
            "type_label": NODE_TYPE_LABELS.get(rec["ntype"], rec["ntype"]),
            "label": rec["nlabel"],
            "subtitle": node_subtitle(rec["ntype"], nprops),
            "degree": nprops.get("degree", 0),
            "_sort_date": nprops.get("issue_date", ""),
            "_sort_count": nprops.get("standard_count", 0),
        }
        groups.setdefault(key, []).append(neighbor)

    relations = []
    for (etype, direction, ntype), neighbors in groups.items():
        # 标准按发布日期倒序；其他按关联标准数倒序
        if ntype == "standard":
            neighbors.sort(key=lambda item: (item["_sort_date"], item["label"]), reverse=True)
        else:
            neighbors.sort(
                key=lambda item: (-item["_sort_count"], item["label"])
            )
        for item in neighbors:
            item.pop("_sort_date", None)
            item.pop("_sort_count", None)
        relations.append(
            {
                "edge_type": etype,
                "edge_label": EDGE_TYPE_LABELS.get(etype, etype),
                "direction": direction,
                "neighbor_type": ntype,
                "neighbor_type_label": NODE_TYPE_LABELS.get(ntype, ntype),
                "count": len(neighbors),
                "neighbors": neighbors[:24],
            }
        )
    relations.sort(key=lambda item: (-item["count"], item["edge_label"]))
    result["relations"] = relations
    return result


def sort_incident_entries(center_type: str, entries: list[dict]) -> None:
    if center_type == "standard":
        edge_priority = {
            "ADMINISTERED_BY": 0,
            "OVERSEEN_BY": 1,
            "CLASSIFIED_AS": 2,
            "DRAFTED_BY_UNIT": 3,
            "DRAFTED_BY_PERSON": 4,
        }

        def key(item: dict) -> tuple:
            props = item["_nprops"]
            count = to_int(props.get("standard_count"))
            return (
                edge_priority.get(item["_etype"], 9),
                -count,
                item["_nlabel"],
            )

        entries.sort(key=key)
        return

    if center_type in ("organization", "draft_unit", "person"):
        entries.sort(
            key=lambda item: (
                -to_int(str(item["_nprops"].get("issue_date", "") or "").replace("-", ""))
                if item["_ntype"] == "standard"
                else 0,
                item["_nlabel"],
            )
        )
        return

    # ics：标准优先，其次父子层级
    def ics_key(item: dict) -> tuple:
        props = item["_nprops"]
        date_score = 0
        if item["_ntype"] == "standard":
            raw_date = str(props.get("issue_date", "") or "").replace("-", "")
            if raw_date.isdigit():
                date_score = -to_int(raw_date)
        return (
            0 if item["_ntype"] == "standard" else 1,
            date_score,
            item["_nlabel"],
        )

    entries.sort(key=ics_key)


def api_expand(
    node_id: str, limit: int, dataset: str = DEFAULT_DATASET, db_path: str | Path | None = None
) -> dict | None:
    """节点及其邻居子图（含 ICS 祖先链补全）。"""
    with db(dataset, db_path) as conn:
        center_row = conn.execute(
            "SELECT id, type, label, props FROM nodes WHERE id = ?", (node_id,)
        ).fetchone()
        if center_row is None:
            return None
        center = brief_node(center_row)
        rows = conn.execute(
            """
            SELECT
              e.type AS etype,
              e.src AS esrc,
              e.dst AS edst,
              e.props AS eprops,
              n.id AS nid,
              n.type AS ntype,
              n.label AS nlabel,
              n.props AS nprops
            FROM edges e
            JOIN nodes n
              ON n.id = CASE WHEN e.src = ? THEN e.dst ELSE e.src END
            WHERE e.src = ? OR e.dst = ?
            """,
            (node_id, node_id, node_id),
        ).fetchall()
        ics_rows = conn.execute(
            "SELECT id, type, label, props FROM nodes WHERE type = 'ics'"
        ).fetchall()

    entries = []
    for rec in rows:
        nprops = parse_json(rec["nprops"])
        entries.append(
            {
                "_etype": rec["etype"],
                "_src": rec["esrc"],
                "_dst": rec["edst"],
                "_eprops": parse_json(rec["eprops"]),
                "_nid": rec["nid"],
                "_ntype": rec["ntype"],
                "_nlabel": rec["nlabel"],
                "_nprops": nprops,
            }
        )
    total_incident = len(entries)
    sort_incident_entries(center["type"], entries)
    if limit > 0:
        entries = entries[:limit]

    nodes: dict[str, dict] = {center["id"]: center}
    edges: dict[tuple[str, str, str], dict] = {}
    for item in entries:
        item_node = {
            "id": item["_nid"],
            "type": item["_ntype"],
            "label": item["_nlabel"],
            "props": brief_props(item["_ntype"], item["_nprops"]),
        }
        nodes[item_node["id"]] = item_node
        edge_key = (item["_src"], item["_etype"], item["_dst"])
        edges[edge_key] = {
            "id": f"{item['_src']}|{item['_etype']}|{item['_dst']}",
            "source": item["_src"],
            "target": item["_dst"],
            "type": item["_etype"],
            "props": item["_eprops"],
        }

    # 补全 ICS 祖先链，便于看清分类层级
    ics_map = {row["id"]: brief_node(row) for row in ics_rows}
    added_ancestors = True
    while added_ancestors:
        added_ancestors = False
        for anc in list(nodes.values()):
            if anc["type"] != "ics":
                continue
            parent_code = anc["props"].get("parent")
            if not parent_code:
                continue
            parent_id = f"ics:{parent_code}"
            if parent_id not in nodes and parent_id in ics_map:
                nodes[parent_id] = ics_map[parent_id]
                added_ancestors = True
            if parent_id in nodes:
                edge_key = (anc["id"], "ICS_CHILD_OF", parent_id)
                if edge_key not in edges:
                    edges[edge_key] = {
                        "id": f"{anc['id']}|ICS_CHILD_OF|{parent_id}",
                        "source": anc["id"],
                        "target": parent_id,
                        "type": "ICS_CHILD_OF",
                        "props": {},
                    }
                    added_ancestors = True

    return {
        "center": center["id"],
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "total_incident": total_incident,
        "truncated": total_incident > len(entries),
    }


def expand(
    dataset: str = DEFAULT_DATASET,
    id: str = "",
    limit: int = 160,
    db_path: str | Path | None = None,
) -> dict | None:
    name, _ = resolve_db(dataset, db_path)
    limit = clamp_int(limit, 1, 600, 160)
    return api_expand(id, limit, name, db_path)


def neighbors(
    dataset: str = DEFAULT_DATASET,
    id: str = "",
    edge_type: str | None = None,
    direction: str = "both",
    limit: int = 80,
    db_path: str | Path | None = None,
) -> dict | None:
    """节点的扁平邻居列表（可按边类型 / 方向过滤），0 跳即纯关系读取。"""
    name, _ = resolve_db(dataset, db_path)
    direction = (direction or "both").lower()
    if direction not in ("both", "in", "out"):
        raise QueryError(f"未知方向: {direction}（可选：both / in / out）")
    etype = (edge_type or "").strip() or None
    if etype and etype not in EDGE_TYPE_LABELS:
        raise QueryError(
            f"未知边类型: {etype}（可选：{' / '.join(EDGE_TYPE_LABELS)}）"
        )
    limit = clamp_int(limit, 1, 600, 80)

    where = ["(e.src = ? OR e.dst = ?)"]
    params: list[Any] = [id, id]
    if etype:
        where.append("e.type = ?")
        params.append(etype)
    if direction == "out":
        where.append("e.src = ?")
        params.append(id)
    elif direction == "in":
        where.append("e.dst = ?")
        params.append(id)

    with db(name, db_path) as conn:
        center_row = conn.execute(
            "SELECT id, type, label, props FROM nodes WHERE id = ?", (id,)
        ).fetchone()
        if center_row is None:
            return None
        # where 片段均为固定字面量，取值全部走参数绑定；先构建语句再执行
        query = _NEIGHBOR_SQL.format(where_clause=" AND ".join(where))
        rows = conn.execute(query, [id, *params]).fetchall()

    center = public_node(center_row)
    items: list[dict] = []
    for rec in rows:
        nprops = parse_json(rec["nprops"])
        is_out = rec["esrc"] == id
        items.append(
            {
                "id": rec["nid"],
                "type": rec["ntype"],
                "type_label": NODE_TYPE_LABELS.get(rec["ntype"], rec["ntype"]),
                "label": rec["nlabel"],
                "subtitle": node_subtitle(rec["ntype"], nprops),
                "edge_type": rec["etype"],
                "edge_label": EDGE_TYPE_LABELS.get(rec["etype"], rec["etype"]),
                "direction": "out" if is_out else "in",
                "degree": nprops.get("degree", 0),
                "edge_props": parse_json(rec["eprops"]),
            }
        )
    # 标准按发布日期倒序，其余按关联标准数倒序，最后按标签
    items.sort(
        key=lambda item: (
            0 if item["type"] == "standard" else 1,
            item["label"],
        )
    )
    total = len(items)
    return {
        "dataset": name,
        "node": center["id"],
        "type": center["type"],
        "label": center["label"],
        "edge_type": etype,
        "direction": direction,
        "count": total,
        "truncated": total > limit,
        "neighbors": items[:limit],
    }


def _adjacent(conn: sqlite3.Connection, ids: Sequence[str]) -> list[tuple[str, str, str]]:
    if not ids:
        return []
    marks = _marks(len(ids))
    query = _ADJACENT_SQL.format(marks=marks)
    rows = conn.execute(query, [*ids, *ids]).fetchall()
    return [(row[0], row[1], row[2]) for row in rows]


def path(
    dataset: str = DEFAULT_DATASET,
    src: str = "",
    dst: str = "",
    max_hops: int = 4,
    db_path: str | Path | None = None,
) -> dict:
    """两节点间最短路径（无向 BFS，按边数）。用于回答「它们如何关联」。"""
    name, _ = resolve_db(dataset, db_path)
    max_hops = clamp_int(max_hops, 1, 6, 4)
    with db(name, db_path) as conn:
        existing = {
            row[0]
            for row in conn.execute(
                "SELECT id FROM nodes WHERE id IN (?, ?)", (src, dst)
            ).fetchall()
        }
        missing = [nid for nid in (src, dst) if nid not in existing]
        if missing:
            return {
                "dataset": name,
                "src": src,
                "dst": dst,
                "found": False,
                "error": f"节点不存在: {', '.join(missing)}",
                "missing": missing,
                "hops": 0,
                "nodes": [],
                "edges": [],
            }
        if src == dst:
            row = conn.execute(
                "SELECT id, type, label FROM nodes WHERE id = ?", (src,)
            ).fetchone()
            return {
                "dataset": name,
                "src": src,
                "dst": dst,
                "found": True,
                "hops": 0,
                "nodes": [{"id": row[0], "type": row[1], "label": row[2]}],
                "edges": [],
            }

        # 逐层 BFS，edges 记录 (from, to, type)，便于回溯
        prev: dict[str, tuple[str, str]] = {}
        frontier = [src]
        visited = {src}
        found = False
        for _ in range(max_hops):
            nxt: list[str] = []
            for a, b, etype in _adjacent(conn, frontier):
                for node_id, other in ((a, b), (b, a)):
                    if node_id in frontier and other not in visited:
                        visited.add(other)
                        prev[other] = (node_id, etype)
                        nxt.append(other)
            if dst in visited:
                found = True
                break
            if not nxt:
                break
            frontier = nxt

        if not found:
            return {
                "dataset": name,
                "src": src,
                "dst": dst,
                "found": False,
                "hops": None,
                "max_hops": max_hops,
                "nodes": [],
                "edges": [],
                "error": f"{max_hops} 跳内未找到连通路径",
            }

        chain: list[str] = [dst]
        edge_chain: list[tuple[str, str, str]] = []
        cursor = dst
        while cursor != src:
            parent, etype = prev[cursor]
            edge_chain.append((parent, cursor, etype))
            chain.append(parent)
            cursor = parent
        chain.reverse()
        edge_chain.reverse()

        query = _NODE_LABEL_SQL.format(marks=_marks(len(chain)))
        meta = {
            row[0]: (row[1], row[2])
            for row in conn.execute(query, chain).fetchall()
        }
    return {
        "dataset": name,
        "src": src,
        "dst": dst,
        "found": True,
        "hops": len(edge_chain),
        "max_hops": max_hops,
        "nodes": [
            {
                "id": nid,
                "type": meta.get(nid, ("", ""))[0],
                "type_label": NODE_TYPE_LABELS.get(meta.get(nid, ("", ""))[0], ""),
                "label": meta.get(nid, ("", ""))[1],
            }
            for nid in chain
        ],
        "edges": [
            {
                "source": s,
                "target": t,
                "type": etype,
                "edge_label": EDGE_TYPE_LABELS.get(etype, etype),
            }
            for s, t, etype in edge_chain
        ],
    }


def api_stats(dataset: str = DEFAULT_DATASET, db_path: str | Path | None = None) -> dict:
    with db(dataset, db_path) as conn:
        node_counts = {
            row[0]: row[1]
            for row in conn.execute("SELECT type, COUNT(*) FROM nodes GROUP BY type")
        }
        edge_counts = {
            row[0]: row[1]
            for row in conn.execute("SELECT type, COUNT(*) FROM edges GROUP BY type")
        }
        meta_row = conn.execute("SELECT value FROM meta WHERE key = 'meta'").fetchone()
        meta = parse_json(meta_row[0]) if meta_row else {}
        top_orgs = conn.execute(
            """
            SELECT id, type, label, props FROM nodes
            WHERE type = 'organization'
            ORDER BY CAST(json_extract(props, '$.standard_count') AS INTEGER) DESC,
                     label
            LIMIT 8
            """
        ).fetchall()
        top_units = conn.execute(
            """
            SELECT id, type, label, props FROM nodes
            WHERE type = 'draft_unit'
            ORDER BY CAST(json_extract(props, '$.standard_count') AS INTEGER) DESC,
                     label
            LIMIT 8
            """
        ).fetchall()
        top_persons = conn.execute(
            """
            SELECT id, type, label, props FROM nodes
            WHERE type = 'person'
            ORDER BY CAST(json_extract(props, '$.standard_count') AS INTEGER) DESC,
                     label
            LIMIT 8
            """
        ).fetchall()
        top_ics = conn.execute(
            """
            SELECT id, type, label, props FROM nodes
            WHERE type = 'ics'
              AND CAST(json_extract(props, '$.level') AS INTEGER) = 1
            ORDER BY CAST(COALESCE(json_extract(props, '$.subtree_standard_count'), 0) AS INTEGER) DESC,
                     label
            LIMIT 8
            """
        ).fetchall()

    def pack(rows: list[sqlite3.Row]) -> list[dict]:
        result = []
        for row in rows:
            props = parse_json(row["props"])
            result.append(
                {
                    "id": row["id"],
                    "type": row["type"],
                    "label": row["label"],
                    "subtitle": node_subtitle(row["type"], props),
                }
            )
        return result

    return {
        "dataset": dataset,
        "dataset_label": DATASETS[dataset]["label"],
        "dataset_subtitle": DATASETS[dataset]["subtitle"],
        "node_counts": node_counts,
        "edge_counts": edge_counts,
        "node_type_labels": NODE_TYPE_LABELS,
        "edge_type_labels": EDGE_TYPE_LABELS,
        "meta": meta,
        "quality": meta.get("stats", {}),
        "top": {
            "organizations": pack(top_orgs),
            "draft_units": pack(top_units),
            "persons": pack(top_persons),
            "ics_level1": pack(top_ics),
        },
    }


def stats(dataset: str = DEFAULT_DATASET, db_path: str | Path | None = None) -> dict:
    name, _ = resolve_db(dataset, db_path)
    return api_stats(name, db_path)


def api_overview(
    mode: str,
    min_weight: int,
    limit: int,
    dataset: str = DEFAULT_DATASET,
    db_path: str | Path | None = None,
) -> dict:
    with db(dataset, db_path) as conn:
        if mode == "org":
            edge_rows = conn.execute(
                """
                WITH so AS (
                  SELECT DISTINCT src AS std, dst AS org
                  FROM edges
                  WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
                )
                SELECT a.org AS org_a, b.org AS org_b, COUNT(DISTINCT a.std) AS weight
                FROM so a
                JOIN so b ON a.std = b.std AND a.org < b.org
                GROUP BY a.org, b.org
                HAVING weight >= ?
                ORDER BY weight DESC, a.org, b.org
                LIMIT ?
                """,
                (min_weight, limit),
            ).fetchall()
            referenced: set[str] = set()
            edges = []
            for row in edge_rows:
                s_org, d_org = row["org_a"], row["org_b"]
                referenced.add(s_org)
                referenced.add(d_org)
                edges.append(
                    {
                        "id": f"ov|{s_org}|{d_org}",
                        "source": s_org,
                        "target": d_org,
                        "type": "ORG_ORG",
                        "props": {"weight": row["weight"]},
                    }
                )
            org_rows = conn.execute(
                "SELECT id, type, label, props FROM nodes WHERE type = 'organization'"
            ).fetchall()
            nodes = [
                brief_node(row) for row in org_rows if row["id"] in referenced
            ]
            note = (
                "机构协作网络：边表示两个机构共同主管/归口同一批标准，"
                "粗细为共同标准数。点击节点查看详情，双击可展开其标准子图。"
            )
        else:
            edge_rows = conn.execute(
                """
                SELECT
                  e_org.dst AS org_id,
                  json_extract(ics.props, '$.root_code') AS root_code,
                  COUNT(DISTINCT e_org.src) AS weight
                FROM edges e_org
                JOIN edges e_ics
                  ON e_ics.src = e_org.src AND e_ics.type = 'CLASSIFIED_AS'
                JOIN nodes ics ON ics.id = e_ics.dst
                WHERE e_org.type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
                GROUP BY e_org.dst, root_code
                HAVING weight >= ?
                ORDER BY weight DESC, e_org.dst, root_code
                LIMIT ?
                """,
                (min_weight, limit),
            ).fetchall()
            referenced = set()
            edges = []
            for row in edge_rows:
                org_id = row["org_id"]
                root_id = f"ics:{row['root_code']}"
                referenced.add(org_id)
                referenced.add(root_id)
                edges.append(
                    {
                        "id": f"ov|{org_id}|{root_id}",
                        "source": org_id,
                        "target": root_id,
                        "type": "ORG_ICS",
                        "props": {"weight": row["weight"]},
                    }
                )
            node_rows = conn.execute(
                """
                SELECT id, type, label, props FROM nodes
                WHERE type = 'organization'
                   OR (type = 'ics' AND CAST(json_extract(props, '$.level') AS INTEGER) = 1)
                """
            ).fetchall()
            nodes = [brief_node(row) for row in node_rows if row["id"] in referenced]
            note = (
                "机构 × ICS 一级领域：边表示该机构主管/归口且属于该领域（含下级分类）的标准数，"
                "仅展示权重 ≥ "
                f"{min_weight} 的关联。点击节点查看详情，双击展开其标准子图。"
            )
    return {
        "mode": mode,
        "nodes": nodes,
        "edges": edges,
        "note": note,
        "min_weight": min_weight,
    }


def overview(
    dataset: str = DEFAULT_DATASET,
    mode: str = "org-ics",
    min_weight: int = 2,
    limit: int = 240,
    db_path: str | Path | None = None,
) -> dict:
    """聚合全景网络：mode=org-ics（机构×ICS 一级领域）或 org（机构协作）。"""
    name, _ = resolve_db(dataset, db_path)
    mode = (mode or "org-ics").strip()
    if mode not in ("org-ics", "org"):
        raise QueryError(f"未知概览模式: {mode}（可选：org-ics / org）")
    min_weight = clamp_int(min_weight, 1, 100, 2)
    limit = clamp_int(limit, 10, 600, 240)
    return api_overview(mode, min_weight, limit, name, db_path)


def api_datasets(default_dataset: str | None = None) -> dict:
    """列出所有数据集及其构建情况。"""
    items: list[dict] = []
    for name, ds in DATASETS.items():
        entry: dict[str, Any] = {
            "id": name,
            "label": ds["label"],
            "subtitle": ds["subtitle"],
            "available": dataset_available(name),
        }
        if entry["available"]:
            try:
                with db(name) as conn:
                    row = conn.execute(
                        "SELECT value FROM meta WHERE key = 'meta'"
                    ).fetchone()
                meta = parse_json(row[0]) if row else {}
                entry["built_at"] = meta.get("built_at")
                entry["counts"] = meta.get("counts", {})
            except sqlite3.Error:
                entry["available"] = False
        items.append(entry)
    return {"default": default_dataset or DEFAULT_DATASET, "datasets": items}


def datasets() -> list[dict]:
    return api_datasets()["datasets"]


# --------------------------------------------------------------------------- #
# 只读 SQL（白名单 + 强制 LIMIT）
# --------------------------------------------------------------------------- #
_FORBIDDEN = {
    "ABORT", "ALTER", "ANALYZE", "ATTACH", "BEGIN", "COMMIT", "CREATE",
    "DELETE", "DETACH", "DROP", "GRANT", "INSERT", "REINDEX", "RELEASE",
    "REPLACE", "REVOKE", "ROLLBACK", "SAVEPOINT", "TRUNCATE", "UPDATE",
    "VACUUM", "LOAD_EXTENSION",
}
_ALLOWED_PREFIX = ("SELECT", "WITH")


def _strip_sql_noise(sql: str) -> str:
    """去掉字符串字面量 / 引号标识符 / 注释，只留下可比较的语法骨架。"""
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < n:
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
        elif ch == "[":
            while i < n and sql[i] != "]":
                i += 1
            i += 1
            out.append(" ")
        elif sql.startswith("--", i):
            while i < n and sql[i] != "\n":
                i += 1
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


# 语句模板集中在此，动态部分只允许占位符替换（取值一律走参数绑定）
_NEIGHBOR_SQL = """
SELECT e.type AS etype, e.src AS esrc, e.dst AS edst, e.props AS eprops,
       n.id AS nid, n.type AS ntype, n.label AS nlabel, n.props AS nprops
FROM edges e
JOIN nodes n ON n.id = CASE WHEN e.src = ? THEN e.dst ELSE e.src END
WHERE {where_clause}
"""
_ADJACENT_SQL = "SELECT src, dst, type FROM edges WHERE src IN ({marks}) OR dst IN ({marks})"
_NODE_LABEL_SQL = "SELECT id, type, label FROM nodes WHERE id IN ({marks})"
_LIMIT_WRAP = "SELECT * FROM (\n{body}\n) LIMIT {limit}"


def _marks(count: int) -> str:
    """生成 count 个绑定占位符（? 由常量生成，不接受外部输入）。"""
    return ",".join(["?"] * count)


def check_readonly_sql(sql: str) -> str:
    """校验单条只读查询；不合法时抛 QueryError。返回去掉结尾分号的 SQL。"""
    raw = (sql or "").strip()
    if not raw:
        raise QueryError("SQL 不能为空")
    skeleton = _strip_sql_noise(raw)
    body = skeleton.strip().rstrip(";").strip()
    if ";" in body:
        raise QueryError("只允许单条语句（检测到多个分号）")
    tokens = [token.upper() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", skeleton)]
    if not tokens:
        raise QueryError("SQL 不包含可识别的语句")
    if tokens[0] not in _ALLOWED_PREFIX:
        raise QueryError(
            f"只允许只读查询（必须以 {' / '.join(_ALLOWED_PREFIX)} 开头），"
            f"收到: {tokens[0]}"
        )
    bad = sorted({token for token in tokens if token in _FORBIDDEN})
    if bad:
        raise QueryError(f"检测到非只读关键字: {', '.join(bad)}；本工具仅支持 SELECT/WITH")
    if "SQLITE_MASTER" in tokens or "PRAGMA" in tokens:
        raise QueryError("禁止访问 PRAGMA / sqlite_master 之外的元信息写操作")
    return raw.rstrip().rstrip(";").strip()


def sql(
    dataset: str = DEFAULT_DATASET,
    sql: str = "",
    limit: int = SQL_DEFAULT_ROWS,
    db_path: str | Path | None = None,
) -> dict:
    """执行只读 SQL：白名单校验 + 外层强制 LIMIT + 步数/时间上限。

    兼容 `sql("SELECT ...")` 这种省略 dataset 的写法：当 dataset 本身看起来
    是 SQL 语句（含空白且以 SELECT/WITH 开头）时自动纠正。
    """
    statement, chosen = sql or "", dataset or DEFAULT_DATASET
    if not statement.strip() and chosen not in DATASETS:
        # 省略 dataset 的调用：把首参当作语句，随后交给白名单校验
        chosen, statement = DEFAULT_DATASET, chosen
    dataset, sql = chosen, statement
    name, path = resolve_db(dataset, db_path)
    body = check_readonly_sql(sql)
    limit = clamp_int(limit, 1, SQL_MAX_ROWS, SQL_DEFAULT_ROWS)
    # body 已通过白名单校验且 limit 为整数，仅做只读包装
    wrapped = _LIMIT_WRAP.format(body=body, limit=limit + 1)  # nosec B608

    deadline = time.monotonic() + SQL_TIME_BUDGET
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    steps = {"n": 0}

    def guard() -> int:
        steps["n"] += 1
        if steps["n"] * 10_000 > SQL_MAX_STEPS:
            return 1
        return 1 if time.monotonic() > deadline else 0

    try:
        conn.set_progress_handler(guard, 10_000)
        try:
            cursor = conn.execute(wrapped)
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description or ()]
        except sqlite3.Error as exc:
            raise QueryError(f"SQL 执行失败: {exc}") from exc
    finally:
        conn.close()

    truncated = len(rows) > limit
    payload_rows = [
        [safe_value(row[idx]) for idx in range(len(columns))] for row in rows[:limit]
    ]
    return {
        "dataset": name,
        "sql": body,
        "limit": limit,
        "columns": columns,
        "rows": payload_rows,
        "row_count": len(payload_rows),
        "truncated": truncated,
    }


def safe_value(value: Any) -> Any:
    if value is None or isinstance(value, (int, float, str)):
        return value
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).decode("utf-8", "replace")
    return str(value)


def to_int(value: Any, default: int = 0) -> int:
    """宽松取整：props 里的数值可能缺失或写成字符串，绝不抛异常。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def schema_doc() -> dict:
    """数据模型自描述：供 agent 自助理解表结构 / 节点与边类型。"""
    return {
        "tables": {
            "nodes": "id TEXT PRIMARY KEY, type TEXT, label TEXT, props JSON",
            "edges": "src TEXT, dst TEXT, type TEXT, props JSON, PRIMARY KEY(src,dst,type)",
            "meta": "key TEXT PRIMARY KEY, value JSON",
        },
        "node_types": NODE_TYPE_LABELS,
        "edge_types": EDGE_TYPE_LABELS,
        "id_conventions": {
            "standard": "std:<STD_CODE4>，如 std:GB1002-2024",
            "organization": "org:<机构名称>",
            "draft_unit": "unit:<单位名称>",
            "person": "person:<哈希ID>",
            "ics": "ics:<ICS代码>，如 ics:29 / ics:29.120",
        },
        "datasets": {
            name: {
                "label": ds["label"],
                "db": str(Path(ds["db"]).relative_to(BASE_DIR)),
                "available": dataset_available(name),
            }
            for name, ds in DATASETS.items()
        },
    }
