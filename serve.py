#!/usr/bin/env python3
"""国家标准知识图谱本地服务：SQLite 图查询 API + 静态网页。

支持三个相互独立的数据集（各自一个 SQLite，不合并）：
  compulsory  : 强制性 / 现行          -> data/graph.sqlite
  recommended : 推荐性 / 现行          -> data_recommended/graph.sqlite
  guidance    : 指导性技术文件 / 现行  -> data_guidance/graph.sqlite

所有 /api/* 接口都接受 ?dataset=<name> 参数（缺省为启动参数 --dataset，默认 compulsory）；
网页顶部可切换数据集。

用法:
    .venv/bin/python serve.py            # 默认 http://127.0.0.1:8765（compulsory）
    .venv/bin/python serve.py --dataset recommended
    .venv/bin/python serve.py --port 9000 --open
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sqlite3
import sys
import traceback
import urllib.parse
import webbrowser
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

# 数据集 -> 独立图数据库（与 build_graph.py 保持一致）
DATASETS: dict[str, dict[str, Any]] = {
    "compulsory": {
        "label": "强制性",
        "subtitle": "强制性 · 现行",
        "db": BASE_DIR / "data" / "graph.sqlite",
    },
    "recommended": {
        "label": "推荐性",
        "subtitle": "推荐性 · 现行",
        "db": BASE_DIR / "data_recommended" / "graph.sqlite",
    },
    "guidance": {
        "label": "指导性技术文件",
        "subtitle": "指导性技术文件 · 现行",
        "db": BASE_DIR / "data_guidance" / "graph.sqlite",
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

BRIEF_PROP_KEYS = {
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


@contextmanager
def db(dataset: str | None = None):
    name = dataset or DEFAULT_DATASET
    path = DATASETS[name]["db"]
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def dataset_available(name: str) -> bool:
    return name in DATASETS and DATASETS[name]["db"].exists()


def api_datasets() -> dict:
    """列出所有数据集及其构建情况，供网页顶部切换器使用。"""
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
    return {"default": DEFAULT_DATASET, "datasets": items}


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
    node_type = row["type"]
    return {
        "id": row["id"],
        "type": node_type,
        "label": row["label"],
        "props": brief_props(node_type, props),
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


def search_items(query: str, node_type: str, limit: int, dataset: str) -> list[dict]:
    q = query.strip()
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like = f"%{escaped}%"
    with db(dataset) as conn:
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


def api_stats(dataset: str = DEFAULT_DATASET) -> dict:
    with db(dataset) as conn:
        node_counts = {
            row[0]: row[1]
            for row in conn.execute("SELECT type, COUNT(*) FROM nodes GROUP BY type")
        }
        edge_counts = {
            row[0]: row[1]
            for row in conn.execute("SELECT type, COUNT(*) FROM edges GROUP BY type")
        }
        meta_row = conn.execute(
            "SELECT value FROM meta WHERE key = 'meta'"
        ).fetchone()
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


def api_node(node_id: str, dataset: str = DEFAULT_DATASET) -> dict | None:
    with db(dataset) as conn:
        row = conn.execute(
            "SELECT id, type, label, props FROM nodes WHERE id = ?", (node_id,)
        ).fetchone()
        if row is None:
            return None
        node = public_node(row)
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
    node["relations"] = relations
    return node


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
            count = int(props.get("standard_count", 0) or 0)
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
                -int(item["_nprops"].get("issue_date", "0000-00-00").replace("-", "") or 0)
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
                date_score = -int(raw_date)
        return (
            0 if item["_ntype"] == "standard" else 1,
            date_score,
            item["_nlabel"],
        )

    entries.sort(key=ics_key)


def api_expand(node_id: str, limit: int, dataset: str = DEFAULT_DATASET) -> dict | None:
    with db(dataset) as conn:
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
        node = {
            "id": item["_nid"],
            "type": item["_ntype"],
            "label": item["_nlabel"],
            "props": brief_props(item["_ntype"], item["_nprops"]),
        }
        nodes[node["id"]] = node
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
        for node in list(nodes.values()):
            if node["type"] != "ics":
                continue
            parent_code = node["props"].get("parent")
            if not parent_code:
                continue
            parent_id = f"ics:{parent_code}"
            if parent_id not in nodes and parent_id in ics_map:
                nodes[parent_id] = ics_map[parent_id]
                added_ancestors = True
            if parent_id in nodes:
                edge_key = (node["id"], "ICS_CHILD_OF", parent_id)
                if edge_key not in edges:
                    edges[edge_key] = {
                        "id": f"{node['id']}|ICS_CHILD_OF|{parent_id}",
                        "source": node["id"],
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


def api_overview(
    mode: str, min_weight: int, limit: int, dataset: str = DEFAULT_DATASET
) -> dict:
    with db(dataset) as conn:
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
                src, dst = row["org_a"], row["org_b"]
                referenced.add(src)
                referenced.add(dst)
                edges.append(
                    {
                        "id": f"ov|{src}|{dst}",
                        "source": src,
                        "target": dst,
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


def json_response(handler: BaseHTTPRequestHandler, data: Any, status: int = 200) -> None:
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def error_response(handler: BaseHTTPRequestHandler, status: int, message: str) -> None:
    json_response(handler, {"error": message, "status": status}, status=status)


def parse_int(params: dict[str, list[str]], name: str, default: int, low: int, high: int) -> int:
    raw = (params.get(name) or [""])[0].strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(low, min(high, value))


class GraphHandler(BaseHTTPRequestHandler):
    server_version = "GBGraph/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # 简化访问日志，只保留方法/路径/状态
        sys.stderr.write(
            f"{datetime.now():%H:%M:%S} {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n"
        )

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        params = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/api/"):
            try:
                self.handle_api(path, params)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                error_response(self, 500, f"服务器内部错误: {exc}")
            return

        self.serve_static(path)

    def resolve_dataset(self, params: dict[str, list[str]]) -> str | None:
        name = (params.get("dataset") or [""])[0].strip() or DEFAULT_DATASET
        if name not in DATASETS:
            error_response(
                self, 400, f"未知数据集: {name}（可选：{' / '.join(DATASETS)}）"
            )
            return None
        if not dataset_available(name):
            error_response(
                self,
                404,
                f"数据集 {name} 尚未构建图数据库，请先运行 "
                f".venv/bin/python build_graph.py --dataset {name}",
            )
            return None
        return name

    def handle_api(self, path: str, params: dict[str, list[str]]) -> None:
        if path == "/api/health":
            json_response(
                self,
                {
                    "ok": True,
                    "dataset": DEFAULT_DATASET,
                    "datasets": {
                        name: dataset_available(name) for name in DATASETS
                    },
                },
            )
            return
        if path == "/api/datasets":
            json_response(self, api_datasets())
            return

        dataset = self.resolve_dataset(params)
        if dataset is None:
            return

        if path == "/api/stats":
            json_response(self, api_stats(dataset))
            return

        if path == "/api/search":
            q = (params.get("q") or [""])[0]
            node_type = (params.get("type") or [""])[0].strip()
            if node_type and node_type not in NODE_TYPE_LABELS:
                error_response(self, 400, f"未知节点类型: {node_type}")
                return
            limit = parse_int(params, "limit", 30, 1, 100)
            json_response(
                self,
                {
                    "query": q,
                    "type": node_type,
                    "dataset": dataset,
                    "items": search_items(q, node_type, limit, dataset),
                },
            )
            return

        if path == "/api/node":
            node_id = (params.get("id") or [""])[0]
            if not node_id:
                error_response(self, 400, "缺少参数 id")
                return
            data = api_node(node_id, dataset)
            if data is None:
                error_response(self, 404, f"节点不存在: {node_id}")
                return
            json_response(self, data)
            return

        if path == "/api/expand":
            node_id = (params.get("id") or [""])[0]
            if not node_id:
                error_response(self, 400, "缺少参数 id")
                return
            limit = parse_int(params, "limit", 160, 1, 600)
            data = api_expand(node_id, limit, dataset)
            if data is None:
                error_response(self, 404, f"节点不存在: {node_id}")
                return
            json_response(self, data)
            return

        if path == "/api/overview":
            mode = (params.get("mode") or ["org-ics"])[0].strip()
            if mode not in ("org-ics", "org"):
                error_response(self, 400, f"未知概览模式: {mode}")
                return
            min_weight = parse_int(params, "min_weight", 2, 1, 100)
            limit = parse_int(params, "limit", 240, 10, 600)
            json_response(self, api_overview(mode, min_weight, limit, dataset))
            return

        error_response(self, 404, f"未知 API: {path}")

    def serve_static(self, path: str) -> None:
        rel = urllib.parse.unquote(path)
        if rel in ("/", ""):
            rel = "/index.html"
        candidate = (WEB_DIR / rel.lstrip("/")).resolve()
        try:
            candidate.relative_to(WEB_DIR.resolve())
        except ValueError:
            error_response(self, 403, "禁止访问")
            return
        if not candidate.is_file():
            # 单页应用回退
            if not Path(rel).suffix:
                candidate = WEB_DIR / "index.html"
            else:
                error_response(self, 404, "文件不存在")
                return
        content = candidate.read_bytes()
        ctype, _encoding = mimetypes.guess_type(str(candidate))
        if ctype is None:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype in (
            "application/javascript",
            "application/json",
            "image/svg+xml",
        ):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(content)


def main() -> int:
    global DEFAULT_DATASET
    parser = argparse.ArgumentParser(description="国家标准知识图谱本地网页服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument(
        "--dataset",
        choices=sorted(DATASETS),
        default=DEFAULT_DATASET,
        help="默认数据集（compulsory / recommended / guidance），网页顶部仍可切换",
    )
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = parser.parse_args()
    DEFAULT_DATASET = args.dataset

    if not (WEB_DIR / "index.html").exists():
        print(f"错误：找不到网页文件 {WEB_DIR / 'index.html'}", file=sys.stderr)
        return 1

    available = [name for name in DATASETS if dataset_available(name)]
    if not available:
        print(
            "错误：找不到任何图数据库，请先运行 .venv/bin/python build_graph.py "
            "（或 --dataset all）",
            file=sys.stderr,
        )
        return 1
    if not dataset_available(DEFAULT_DATASET):
        print(
            f"警告：数据集 {DEFAULT_DATASET} 的图数据库不存在，已回退到 {available[0]}；"
            f"构建命令：.venv/bin/python build_graph.py --dataset {DEFAULT_DATASET}",
            file=sys.stderr,
        )
        DEFAULT_DATASET = available[0]

    server = ThreadingHTTPServer((args.host, args.port), GraphHandler)
    url = f"http://{args.host}:{args.port}/"
    print(f"国家标准知识图谱已启动: {url}")
    print(f"默认数据集: {DEFAULT_DATASET}（{DATASETS[DEFAULT_DATASET]['label']}）")
    print(f"可用数据集: {', '.join(available)}")
    print("按 Ctrl+C 停止服务")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止服务")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
