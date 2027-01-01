"""国家标准知识图谱 —— 只读分析查询层（纯函数，返回 JSON 可序列化的 dict/list）。

设计约束
--------
1. **只读**：所有连接使用 ``file:...?mode=ro`` URI 并额外 ``PRAGMA query_only=ON``，
   绝不写库、不建临时表、不建索引。
2. **纯函数**：每个函数只依赖 ``dataset``（+ 少量可选参数），返回纯 dict；
   结果可由 ``json.dumps`` 序列化，不返回 sqlite3.Row / datetime / set。
3. **带证据**：返回值同时给出 ``query_timings``（每条 SQL 的耗时与行数），
   便于报告标注每个数字的来源与成本。
4. **可缓存**：内部结果按 (函数名, 参数) 缓存为 JSON 字符串，命中后反序列化，
   既避免重复扫描大库，又保证调用方拿到的是可安全修改的独立副本。
   ``clear_cache()`` 可清空。
5. **无动态 SQL**：所有语句都是模块级常量字符串，变量一律走 ``?`` 参数
   （集合型参数用 ``json_each(?)`` 展开），避免注入与解析计划抖动。

数据集
------
compulsory   强制性 / 现行                 data/compulsory/graph.sqlite
recommended  推荐性 / 现行                 data/recommended/graph.sqlite
guidance     指导性技术文件 / 现行         data/guidance/graph.sqlite

三套库结构同构、互不混合（标准号无交集，由 :func:`cross_dataset_overview` 校验）。
"""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

__all__ = [
    "DATASETS",
    "DATASET_ORDER",
    "ANALYSES",
    "dataset_path",
    "dataset_label",
    "clear_cache",
    "dataset_inventory",
    "ics_coverage",
    "org_collaboration",
    "draft_unit_hotspots",
    "person_network",
    "orphans_and_quality",
    "revision_watch",
    "value_opportunities",
    "cross_dataset_overview",
    "analyse_dataset",
]

BASE_DIR = Path(__file__).resolve().parent.parent

DATASETS: dict[str, dict] = {
    "compulsory": {
        "label": "强制性",
        "db": BASE_DIR / "data" / "compulsory" / "graph.sqlite",
        "std_prefix": "GB",
    },
    "recommended": {
        "label": "推荐性",
        "db": BASE_DIR / "data" / "recommended" / "graph.sqlite",
        "std_prefix": "GB/T",
    },
    "guidance": {
        "label": "指导性技术文件",
        "db": BASE_DIR / "data" / "guidance" / "graph.sqlite",
        "std_prefix": "GB/Z",
    },
}

DATASET_ORDER: tuple[str, ...] = ("compulsory", "recommended", "guidance")

NODE_LABELS = {
    "standard": "标准",
    "organization": "机构（主管/归口）",
    "draft_unit": "起草单位",
    "person": "起草人",
    "ics": "ICS 分类",
}

EDGE_LABELS = {
    "ADMINISTERED_BY": "主管机构",
    "OVERSEEN_BY": "归口机构",
    "DRAFTED_BY_UNIT": "起草单位",
    "DRAFTED_BY_PERSON": "起草人",
    "CLASSIFIED_AS": "ICS 分类归属",
    "ICS_CHILD_OF": "ICS 层级",
}


# --------------------------------------------------------------------------
# 基础设施：只读连接、耗时探针、结果缓存
# --------------------------------------------------------------------------


def dataset_path(dataset: str) -> Path:
    if dataset not in DATASETS:
        raise ValueError(f"未知数据集 {dataset!r}，可选：{', '.join(DATASET_ORDER)}")
    return Path(DATASETS[dataset]["db"])


def dataset_label(dataset: str) -> str:
    if dataset not in DATASETS:
        raise ValueError(f"未知数据集 {dataset!r}，可选：{', '.join(DATASET_ORDER)}")
    return DATASETS[dataset]["label"]


class Probe:
    """记录每条 SQL 的耗时与行数（报告需要标注查询成本）。"""

    __slots__ = ("conn", "timings", "_t0")

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.timings: list[dict] = []
        self._t0 = time.perf_counter()

    def q(self, label: str, sql: str, args: tuple | list = ()) -> list[tuple]:
        start = time.perf_counter()
        rows = self.conn.execute(sql, args).fetchall()
        self.timings.append(
            {
                "query": label,
                "ms": round((time.perf_counter() - start) * 1000, 1),
                "rows": len(rows),
            }
        )
        return rows

    def scalar(self, label: str, sql: str, args: tuple | list = (), default=0):
        rows = self.q(label, sql, args)
        if not rows or rows[0] is None or rows[0][0] is None:
            return default
        return rows[0][0]

    @property
    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self._t0) * 1000, 1)


@contextmanager
def _open(dataset: str):
    path = dataset_path(dataset)
    if not path.exists():
        raise FileNotFoundError(
            f"数据集 {dataset} 的图数据库不存在：{path}\n"
            f"请先运行：python build_graph.py --dataset {dataset}"
        )
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15)
    try:
        conn.execute("PRAGMA query_only = ON")
        probe = Probe(conn)
        yield conn, probe
    finally:
        conn.close()


_CACHE: dict[tuple, str] = {}


def clear_cache() -> None:
    """清空进程内结果缓存（测试与长跑服务中的显式刷新使用）。"""
    _CACHE.clear()


def _cached(key: tuple, build):
    payload = _CACHE.get(key)
    if payload is None:
        payload = json.dumps(build(), ensure_ascii=False, default=str)
        _CACHE[key] = payload
    try:
        return json.loads(payload)
    except (TypeError, ValueError):  # 缓存只由本模块写入，理论上不可达
        _CACHE.pop(key, None)
        return json.loads(json.dumps(build(), ensure_ascii=False, default=str))


def _pct(part, whole) -> float:
    if not whole:
        return 0.0
    return round(part / whole * 100, 1)


def _ratio(num: float, den: float) -> float | None:
    if not den:
        return None
    return round(num / den, 2)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _head(dataset: str) -> dict:
    return {"dataset": dataset, "dataset_label": dataset_label(dataset)}


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[mid], 1)
    return round((ordered[mid - 1] + ordered[mid]) / 2, 1)


# --------------------------------------------------------------------------
# 模块级 SQL 常量（无动态拼接；集合参数用 json_each(?) 展开）
# --------------------------------------------------------------------------

_SQL_COUNT_STANDARDS = "SELECT COUNT(*) FROM nodes WHERE type = 'standard'"

_SQL_NODE_TYPES = "SELECT type, COUNT(*) FROM nodes GROUP BY type ORDER BY 2 DESC"

_SQL_EDGE_TYPES = "SELECT type, COUNT(*) FROM edges GROUP BY type ORDER BY 2 DESC"

_SQL_META = "SELECT value FROM meta WHERE key = 'meta'"

_SQL_STATES = """
SELECT json_extract(props, '$.state') AS k, COUNT(*) AS c
FROM nodes WHERE type = 'standard' GROUP BY k ORDER BY c DESC
"""

_SQL_STD_TYPES = """
SELECT json_extract(props, '$.type') AS k, COUNT(*) AS c
FROM nodes WHERE type = 'standard' GROUP BY k ORDER BY c DESC
"""

_SQL_DATE_SPAN = """
SELECT MIN(json_extract(props, '$.issue_date')),
       MAX(json_extract(props, '$.issue_date')),
       MIN(NULLIF(json_extract(props, '$.act_date'), '')),
       MAX(NULLIF(json_extract(props, '$.act_date'), '')),
       SUM(CASE WHEN json_extract(props, '$.act_date') IS NULL
                  OR json_extract(props, '$.act_date') = '' THEN 1 ELSE 0 END)
FROM nodes WHERE type = 'standard'
"""

_SQL_STD_CODES = (
    "SELECT json_extract(props, '$.std_code4') FROM nodes WHERE type = 'standard'"
)

_SQL_ICS_ROOT_COUNTS = """
SELECT json_extract(n.props, '$.root_code') AS code, COUNT(DISTINCT e.src) AS standards
FROM edges e JOIN nodes n ON n.id = e.dst
WHERE e.type = 'CLASSIFIED_AS' AND n.type = 'ics'
GROUP BY code
"""

_SQL_ICS_LEVEL2_COUNTS = """
SELECT json_extract(n.props, '$.code') AS code,
       json_extract(n.props, '$.root_code') AS root,
       COUNT(DISTINCT e.src) AS standards
FROM edges e JOIN nodes n ON n.id = e.dst
WHERE e.type = 'CLASSIFIED_AS' AND n.type = 'ics'
  AND json_extract(n.props, '$.level') = 2
GROUP BY code
"""

_SQL_COUNT_CLASSIFIED = (
    "SELECT COUNT(DISTINCT src) FROM edges WHERE type = 'CLASSIFIED_AS'"
)

_SQL_ICS_NAME_INDEX = """
SELECT json_extract(props, '$.code') AS code,
       label,
       json_extract(props, '$.level') AS level,
       json_extract(props, '$.root_code') AS root
FROM nodes WHERE type = 'ics'
"""

_SQL_ORG_LIST = """
SELECT id, label,
       json_extract(props, '$.roles') AS roles,
       json_extract(props, '$.standard_count') AS standards
FROM nodes WHERE type = 'organization'
ORDER BY standards DESC, id
"""

_SQL_ORG_PAIRS = """
WITH so AS (
    SELECT DISTINCT src AS std, dst AS org FROM edges
    WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
)
SELECT a.org, b.org, COUNT(DISTINCT a.std) AS shared
FROM so a JOIN so b ON a.std = b.std AND a.org < b.org
GROUP BY a.org, b.org
ORDER BY shared DESC, a.org, b.org
LIMIT ?
"""

_SQL_ORG_PAIR_TOTAL = """
WITH so AS (
    SELECT DISTINCT src AS std, dst AS org FROM edges
    WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
)
SELECT COUNT(*) FROM (
    SELECT a.org, b.org FROM so a JOIN so b ON a.std = b.std AND a.org < b.org
    GROUP BY a.org, b.org
)
"""

_SQL_ORGS_PER_STANDARD = """
SELECT n, COUNT(*) FROM (
    SELECT src, COUNT(DISTINCT dst) AS n FROM edges
    WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY') GROUP BY src
) GROUP BY n ORDER BY n
"""

_SQL_ORG_PARTNERS = """
WITH so AS (
    SELECT DISTINCT src AS std, dst AS org FROM edges
    WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
)
SELECT a.org, COUNT(DISTINCT b.org) AS partners, COUNT(DISTINCT a.std) AS standards
FROM so a JOIN so b ON a.std = b.std AND a.org <> b.org
WHERE a.org IN (SELECT value FROM json_each(?))
GROUP BY a.org
"""

_SQL_JOINT_ADMIN = """
SELECT src, COUNT(DISTINCT dst) AS n FROM edges
WHERE type = 'ADMINISTERED_BY' GROUP BY src HAVING n > 1
ORDER BY n DESC, src LIMIT 5
"""

_SQL_JOINT_ADMIN_DETAIL = """
SELECT e.src, e.dst, n.label, s.label FROM edges e
JOIN nodes n ON n.id = e.dst
JOIN nodes s ON s.id = e.src
WHERE e.type = 'ADMINISTERED_BY' AND e.src IN (SELECT value FROM json_each(?))
"""

_SQL_TOP10_ORG_COVERAGE = """
WITH so AS (
    SELECT DISTINCT src AS std, dst AS org FROM edges
    WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
),
t AS (
    SELECT dst FROM edges WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY')
    GROUP BY dst ORDER BY COUNT(DISTINCT src) DESC LIMIT 10
)
SELECT COUNT(DISTINCT a.std) FROM so a JOIN t ON t.dst = a.org
"""

_SQL_ID_LABELS = "SELECT id, label FROM nodes WHERE id IN (SELECT value FROM json_each(?))"

_SQL_UNIT_DIST = """
SELECT c, COUNT(*) FROM (
    SELECT dst, COUNT(*) AS c FROM edges WHERE type = 'DRAFTED_BY_UNIT' GROUP BY dst
) GROUP BY c ORDER BY c DESC
"""

_SQL_UNIT_TOP = """
SELECT id, label, json_extract(props, '$.standard_count') AS c
FROM nodes WHERE type = 'draft_unit'
ORDER BY c DESC, id LIMIT ?
"""

_SQL_UNIT_CROSS_DOMAIN = """
SELECT e.dst, COUNT(DISTINCT json_extract(n.props, '$.root_code')) AS roots,
       COUNT(DISTINCT e.src) AS standards
FROM edges e
JOIN edges ce ON ce.src = e.src AND ce.type = 'CLASSIFIED_AS'
JOIN nodes n ON n.id = ce.dst
WHERE e.type = 'DRAFTED_BY_UNIT'
GROUP BY e.dst HAVING roots >= 3
ORDER BY roots DESC, standards DESC LIMIT ?
"""

_SQL_UNIT_DOMAIN_LEADERS = """
WITH x AS (
    SELECT json_extract(n.props, '$.root_code') AS root, e.dst AS unit, COUNT(*) AS c
    FROM edges e
    JOIN edges ce ON ce.src = e.src AND ce.type = 'CLASSIFIED_AS'
    JOIN nodes n ON n.id = ce.dst
    WHERE e.type = 'DRAFTED_BY_UNIT'
    GROUP BY 1, 2
), y AS (
    SELECT root, unit, c, SUM(c) OVER (PARTITION BY root) AS tot,
           ROW_NUMBER() OVER (PARTITION BY root ORDER BY c DESC, unit) AS rn
    FROM x
)
SELECT root, unit, c, tot FROM y WHERE rn = 1 ORDER BY tot DESC LIMIT 12
"""

_SQL_UNITS_PER_STD = """
SELECT n, COUNT(*) FROM (
    SELECT src, COUNT(*) AS n FROM edges WHERE type = 'DRAFTED_BY_UNIT' GROUP BY src
) GROUP BY n ORDER BY n
"""

_SQL_STD_WITH_UNIT = (
    "SELECT COUNT(DISTINCT src) FROM edges WHERE type = 'DRAFTED_BY_UNIT'"
)

_SQL_STD_WITH_PERSON = (
    "SELECT COUNT(DISTINCT src) FROM edges WHERE type = 'DRAFTED_BY_PERSON'"
)

_SQL_PERSON_DIST = """
SELECT json_extract(props, '$.standard_count') AS c, COUNT(*) AS persons
FROM nodes WHERE type = 'person' GROUP BY c ORDER BY c DESC
"""

_SQL_PERSON_TOP = """
SELECT id, label, json_extract(props, '$.standard_count') AS c
FROM nodes WHERE type = 'person'
ORDER BY c DESC, id LIMIT ?
"""

_SQL_PERSON_CROSS_ORG = """
WITH p AS (SELECT src AS std, dst AS person FROM edges WHERE type = 'DRAFTED_BY_PERSON'),
     o AS (SELECT DISTINCT src AS std, dst AS org FROM edges
           WHERE type IN ('ADMINISTERED_BY', 'OVERSEEN_BY'))
SELECT p.person, COUNT(DISTINCT o.org) AS orgs, COUNT(DISTINCT p.std) AS standards
FROM p JOIN o ON o.std = p.std
GROUP BY p.person HAVING standards >= 3
ORDER BY orgs DESC, standards DESC LIMIT ?
"""

_SQL_PERSON_CROSS_DOMAIN = """
WITH p AS (SELECT src AS std, dst AS person FROM edges WHERE type = 'DRAFTED_BY_PERSON')
SELECT p.person, COUNT(DISTINCT json_extract(n.props, '$.root_code')) AS roots,
       COUNT(DISTINCT p.std) AS standards
FROM p
JOIN edges ce ON ce.src = p.std AND ce.type = 'CLASSIFIED_AS'
JOIN nodes n ON n.id = ce.dst
GROUP BY p.person HAVING roots >= 3
ORDER BY roots DESC, standards DESC LIMIT ?
"""

_SQL_NO_UNIT = """
SELECT COUNT(*) FROM nodes n WHERE n.type = 'standard'
AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'DRAFTED_BY_UNIT')
"""

_SQL_NO_PERSON = """
SELECT COUNT(*) FROM nodes n WHERE n.type = 'standard'
AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'DRAFTED_BY_PERSON')
"""

_SQL_NO_ICS = """
SELECT COUNT(*) FROM nodes n WHERE n.type = 'standard'
AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'CLASSIFIED_AS')
"""

_SQL_NO_ORG = """
SELECT COUNT(*) FROM nodes n WHERE n.type = 'standard'
AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'ADMINISTERED_BY')
"""

_SQL_COMPLETE_THREE_WAY = """
SELECT COUNT(*) FROM nodes n WHERE n.type = 'standard'
AND EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'DRAFTED_BY_UNIT')
AND EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'DRAFTED_BY_PERSON')
AND EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'CLASSIFIED_AS')
"""

_SQL_ACT_BEFORE_ISSUE = """
SELECT COUNT(*) FROM nodes WHERE type = 'standard'
AND json_extract(props, '$.act_date') <> ''
AND json_extract(props, '$.act_date') < json_extract(props, '$.issue_date')
"""

_SQL_YEAR_MISMATCH = """
SELECT COUNT(*) FROM nodes WHERE type = 'standard'
AND json_extract(props, '$.issue_date') <> ''
AND substr(label, -4) <> substr(json_extract(props, '$.issue_date'), 1, 4)
"""

_SQL_DUP_NAMES = """
SELECT json_extract(props, '$.name') AS n, COUNT(*) AS c
FROM nodes WHERE type = 'standard' GROUP BY n HAVING c > 1 ORDER BY c DESC LIMIT 3
"""

_SQL_UNKNOWN_ICS = (
    "SELECT COUNT(*) FROM nodes WHERE type = 'ics' AND label = '未知'"
)

_SQL_BAD_ICS_ROOT = """
SELECT COUNT(*) FROM nodes WHERE type = 'ics'
AND (json_extract(props, '$.root_code') IS NULL
     OR length(json_extract(props, '$.root_code')) <> 2)
"""

# 源库 `props.state` 的实际取值集合只有两者（已用 SELECT DISTINCT 核实三库）：
# 「现行」/「即将废止」。凡是表头写「现行标准」的清单都必须显式按此过滤。
STATE_CURRENT = "现行"
STATE_DEPRECATING = "即将废止"

_SQL_DEPRECATING = """
SELECT COUNT(*) FROM nodes WHERE type = 'standard'
AND json_extract(props, '$.state') = '即将废止'
"""

_SQL_NO_UNIT_EXAMPLES = """
SELECT n.label FROM nodes n WHERE n.type = 'standard'
AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'DRAFTED_BY_UNIT')
ORDER BY n.label LIMIT 3
"""

_SQL_NO_ICS_EXAMPLES = """
SELECT n.label FROM nodes n WHERE n.type = 'standard'
AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.src = n.id AND e.type = 'CLASSIFIED_AS')
ORDER BY n.label LIMIT 3
"""

_SQL_YEAR_MISMATCH_EXAMPLES = """
SELECT label, json_extract(props, '$.issue_date') FROM nodes
WHERE type = 'standard' AND json_extract(props, '$.issue_date') <> ''
AND substr(label, -4) <> substr(json_extract(props, '$.issue_date'), 1, 4)
ORDER BY label LIMIT 3
"""

_SQL_STD_DATES = """
SELECT id, label, json_extract(props, '$.name'),
       json_extract(props, '$.issue_date'), json_extract(props, '$.act_date'),
       json_extract(props, '$.state'), json_extract(props, '$.type')
FROM nodes WHERE type = 'standard'
"""

_SQL_STD_DOMAINS = """
SELECT e.src, json_extract(n.props, '$.root_code')
FROM edges e JOIN nodes n ON n.id = e.dst
WHERE e.type = 'CLASSIFIED_AS'
"""


# --------------------------------------------------------------------------
# ICS 领域画像（ics_coverage 的底层数据，按数据集缓存一次）
# --------------------------------------------------------------------------


def _ics_profile(dataset: str) -> dict:
    def build() -> dict:
        with _open(dataset) as (_conn, probe):
            standards = probe.scalar("标准总数", _SQL_COUNT_STANDARDS)
            classified = probe.scalar("已分类标准数", _SQL_COUNT_CLASSIFIED)
            roots = probe.q("ICS 一级领域标准数", _SQL_ICS_ROOT_COUNTS)
            level2 = probe.q("ICS 二级领域标准数", _SQL_ICS_LEVEL2_COUNTS)
            names = probe.q("ICS 名称索引", _SQL_ICS_NAME_INDEX)
        profile = {
            **_head(dataset),
            "standards": standards,
            "classified": classified,
            "roots": {code: count for code, count in roots if code},
            "level2": {code: count for code, _root, count in level2 if code},
            "level2_root": {code: root for code, root, _c in level2 if code},
            "root_names": {},
            "level2_names": {},
            "root_fallback_names": {},
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }
        fallback: dict[str, str] = {}
        for code, label, level, root in names:
            if not code:
                continue
            if level == 1:
                profile["root_names"][code] = label
            elif level == 2:
                profile["level2_names"][code] = label
                if root:
                    fallback.setdefault(root, label)
        profile["root_fallback_names"] = fallback
        return profile

    return _cached(("_ics_profile", dataset), build)


def _org_rows(dataset: str) -> list[dict]:
    def build() -> list[dict]:
        with _open(dataset) as (_conn, probe):
            rows = probe.q("机构列表", _SQL_ORG_LIST)
        out = []
        for row in rows:
            try:
                roles = json.loads(row[2]) if row[2] else []
            except (TypeError, ValueError):
                roles = []
            out.append(
                {
                    "id": row[0],
                    "name": row[1],
                    "roles": roles,
                    "standards": row[3] or 0,
                }
            )
        return out

    return _cached(("_org_rows", dataset), build)


# --------------------------------------------------------------------------
# 1. 数据资产盘点
# --------------------------------------------------------------------------


def dataset_inventory(dataset: str) -> dict:
    """数据集规模、节点/边类型分布、状态分布、日期跨度、构建期清洗统计。"""

    def build() -> dict:
        with _open(dataset) as (_conn, probe):
            nodes = probe.q("节点类型分布", _SQL_NODE_TYPES)
            edges = probe.q("边类型分布", _SQL_EDGE_TYPES)
            meta = probe.q("构建元信息", _SQL_META)
            states = probe.q("标准状态分布", _SQL_STATES)
            types = probe.q("标准类型分布", _SQL_STD_TYPES)
            span = probe.q("发布/实施日期跨度", _SQL_DATE_SPAN)[0]
        node_total = sum(c for _t, c in nodes)
        edge_total = sum(c for _t, c in edges)
        meta_obj: dict = {}
        if meta:
            try:
                meta_obj = json.loads(meta[0][0])
            except json.JSONDecodeError:
                meta_obj = {}
        return {
            **_head(dataset),
            "built_at": meta_obj.get("built_at", ""),
            "source_file": meta_obj.get("source_file", ""),
            "standards": next((c for t, c in nodes if t == "standard"), 0),
            "nodes": node_total,
            "edges": edge_total,
            "node_types": [
                {
                    "type": t,
                    "label": NODE_LABELS.get(t, t),
                    "count": c,
                    "pct": _pct(c, node_total),
                }
                for t, c in nodes
            ],
            "edge_types": [
                {
                    "type": t,
                    "label": EDGE_LABELS.get(t, t),
                    "count": c,
                    "pct": _pct(c, edge_total),
                }
                for t, c in edges
            ],
            "by_state": [{"state": s or "（空）", "count": c} for s, c in states],
            "by_standard_type": [
                {"type": t or "（空）", "count": c} for t, c in types
            ],
            "date_span": {
                "issue_min": span[0] or "",
                "issue_max": span[1] or "",
                "act_min": span[2] or "",
                "act_max": span[3] or "",
                "act_date_missing": span[4] or 0,
            },
            "source_stats": meta_obj.get("stats", {}),
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }

    return _cached(("dataset_inventory", dataset), build)


def cross_dataset_overview() -> dict:
    """三套数据集横向盘点：规模、标准号前缀、交集校验、ICS 一级领域分布矩阵。"""

    def build() -> dict:
        profiles = {ds: _ics_profile(ds) for ds in DATASET_ORDER}
        inventories = {ds: dataset_inventory(ds) for ds in DATASET_ORDER}
        codes: dict[str, set[str]] = {}
        overlap_timings = []
        for ds in DATASET_ORDER:
            with _open(ds) as (_conn, probe):
                rows = probe.q("标准号集合", _SQL_STD_CODES)
            codes[ds] = {row[0] for row in rows if row[0]}
            overlap_timings.extend(probe.timings)

        overlaps = []
        for i, a in enumerate(DATASET_ORDER):
            for b in DATASET_ORDER[i + 1 :]:
                shared = codes[a] & codes[b]
                overlaps.append(
                    {
                        "pair": f"{a}+{b}",
                        "label": f"{dataset_label(a)} ∩ {dataset_label(b)}",
                        "shared_codes": len(shared),
                        "examples": sorted(shared)[:3],
                    }
                )

        totals = {
            ds: {
                "standards": inventories[ds]["standards"],
                "nodes": inventories[ds]["nodes"],
                "edges": inventories[ds]["edges"],
                "classified": profiles[ds]["classified"],
                "root_domains": len(profiles[ds]["roots"]),
                "level2_domains": len(profiles[ds]["level2"]),
            }
            for ds in DATASET_ORDER
        }

        comp_total = profiles["compulsory"]["classified"]
        rec_total = profiles["recommended"]["classified"]
        all_codes = sorted(
            set().union(*(profiles[ds]["roots"].keys() for ds in DATASET_ORDER)),
            key=lambda c: (
                -(profiles["compulsory"]["roots"].get(c, 0)),
                -(profiles["recommended"]["roots"].get(c, 0)),
                c,
            ),
        )
        domains = []
        for code in all_codes:
            comp = profiles["compulsory"]["roots"].get(code, 0)
            rec = profiles["recommended"]["roots"].get(code, 0)
            gui = profiles["guidance"]["roots"].get(code, 0)
            ratio = (
                _ratio(comp / comp_total, rec / rec_total)
                if (rec and comp_total and rec_total)
                else None
            )
            domains.append(
                {
                    "code": code,
                    "name": profiles["recommended"]["root_names"].get(
                        code,
                        profiles["compulsory"]["root_names"].get(
                            code,
                            profiles["compulsory"]["root_fallback_names"].get(
                                code, "（ICS 名称缺失）"
                            ),
                        ),
                    ),
                    "compulsory": comp,
                    "recommended": rec,
                    "guidance": gui,
                    "compulsory_share_pct": _pct(comp, comp_total),
                    "recommended_share_pct": _pct(rec, rec_total),
                    "density_ratio": ratio,
                }
            )

        return {
            "generated_at": _now(),
            "totals": totals,
            "prefixes": {ds: DATASETS[ds]["std_prefix"] for ds in DATASET_ORDER},
            "overlaps": overlaps,
            "domains": domains,
            "query_timings": overlap_timings,
        }

    return _cached(("cross_dataset_overview",), build)


# --------------------------------------------------------------------------
# 2. ICS 领域覆盖：强制性密度 vs 推荐性覆盖
# --------------------------------------------------------------------------


def ics_coverage(dataset: str) -> dict:
    """ICS 一级/二级领域 × 标准数，识别「强制性密度高、推荐性覆盖低」的领域。

    密度口径：某领域在一套数据集内的占比（领域标准数 / 该库已分类标准数）；
    ``density_ratio = 强制性占比 ÷ 推荐性占比``，用占比而非绝对数以抵消三套库
    总量差异（1,861 : 45,493 : 935）。>2 记「强制性主导」，<0.67 记「推荐性主导」。
    """

    def build() -> dict:
        profile = _ics_profile(dataset)
        profs = {ds: _ics_profile(ds) for ds in DATASET_ORDER}
        comp_total = profs["compulsory"]["classified"]
        rec_total = profs["recommended"]["classified"]

        rows = []
        for code, standards in sorted(
            profile["roots"].items(), key=lambda kv: (-kv[1], kv[0])
        ):
            comp = profs["compulsory"]["roots"].get(code, 0)
            rec = profs["recommended"]["roots"].get(code, 0)
            gui = profs["guidance"]["roots"].get(code, 0)
            ratio = (
                _ratio(comp / comp_total, rec / rec_total)
                if (rec and comp_total and rec_total)
                else None
            )
            if comp and not rec:
                verdict = "仅强制性存在"
            elif ratio is None:
                verdict = "无强制性基线"
            elif ratio >= 2:
                verdict = "强制性主导"
            elif ratio <= 0.67:
                verdict = "推荐性主导"
            else:
                verdict = "双轨均衡"
            rows.append(
                {
                    "code": code,
                    "name": profile["root_names"].get(
                        code,
                        profs["compulsory"]["root_names"].get(
                            code,
                            profile["root_fallback_names"].get(
                                code, "（ICS 名称缺失）"
                            ),
                        ),
                    ),
                    "standards": standards,
                    "share_pct": _pct(standards, profile["classified"]),
                    "compulsory": comp,
                    "recommended": rec,
                    "guidance": gui,
                    "compulsory_share_pct": _pct(comp, comp_total),
                    "recommended_share_pct": _pct(rec, rec_total),
                    "density_ratio": ratio,
                    "verdict": verdict,
                }
            )

        gaps = [r for r in rows if r["verdict"] == "强制性主导" and r["compulsory"] >= 20]
        gaps.sort(key=lambda r: (-(r["density_ratio"] or 0), -r["compulsory"]))
        rec_heavy = [r for r in rows if r["verdict"] == "推荐性主导"]
        rec_heavy.sort(key=lambda r: -r["recommended"])

        l2 = []
        l2_zero = []
        for code, comp in profs["compulsory"]["level2"].items():
            rec = profs["recommended"]["level2"].get(code, 0)
            gui = profs["guidance"]["level2"].get(code, 0)
            ratio = (
                _ratio(comp / comp_total, rec / rec_total)
                if (rec and comp_total and rec_total)
                else None
            )
            if comp >= 10 and rec == 0:
                l2_zero.append(
                    {
                        "code": code,
                        "name": profs["compulsory"]["level2_names"].get(
                            code, "（ICS 名称缺失）"
                        ),
                        "compulsory": comp,
                    }
                )
            if comp < 10:
                continue
            l2.append(
                {
                    "code": code,
                    "name": profile["level2_names"].get(
                        code,
                        profs["compulsory"]["level2_names"].get(code, "（ICS 名称缺失）"),
                    ),
                    "root": profs["compulsory"]["level2_root"].get(code, ""),
                    "compulsory": comp,
                    "recommended": rec,
                    "guidance": gui,
                    "density_ratio": ratio,
                    "compulsory_only": rec == 0,
                }
            )
        l2.sort(key=lambda r: (-(r["density_ratio"] or 999), -r["compulsory"]))
        l2_zero.sort(key=lambda r: -r["compulsory"])

        comp_in_gaps = sum(r["compulsory"] for r in gaps)
        return {
            **_head(dataset),
            "anchor": dataset,
            "totals": {
                "standards": profile["standards"],
                "classified": profile["classified"],
                "unclassified": profile["standards"] - profile["classified"],
                "unclassified_pct": _pct(
                    profile["standards"] - profile["classified"], profile["standards"]
                ),
                "classified_by_dataset": {
                    ds: profs[ds]["classified"] for ds in DATASET_ORDER
                },
                "root_domains": len(profile["roots"]),
                "level2_domains": len(profile["level2"]),
            },
            "domains": rows,
            "gaps": gaps,
            "gap_summary": {
                "domains": len(gaps),
                "compulsory_standards": comp_in_gaps,
                "compulsory_share_pct": _pct(comp_in_gaps, comp_total),
                "top_domain": gaps[0]["name"] if gaps else "",
                "top_ratio": gaps[0]["density_ratio"] if gaps else None,
            },
            "recommended_heavy": rec_heavy[:8],
            "level2_gaps": l2[:12],
            "level2_compulsory_only": {
                "count": len(l2_zero),
                "compulsory_standards": sum(r["compulsory"] for r in l2_zero),
                "examples": [f"{r['code']} {r['name']}" for r in l2_zero[:5]],
            },
            "query_timings": profile["query_timings"],
            "elapsed_ms": profile["elapsed_ms"],
        }

    return _cached(("ics_coverage", dataset), build)


# --------------------------------------------------------------------------
# 3. 机构协作（主管/归口网络）
# --------------------------------------------------------------------------


def org_collaboration(dataset: str, limit: int = 20) -> dict:
    """机构共同主管/归口网络：共享标准数 Top N 对、枢纽机构、角色结构。"""

    def build() -> dict:
        limit_ = max(1, int(limit))
        orgs = _org_rows(dataset)
        org_name = {o["id"]: o["name"] for o in orgs}
        top_ids = [o["id"] for o in orgs[:limit_]]
        ids_param = json.dumps(top_ids, ensure_ascii=False)
        with _open(dataset) as (_conn, probe):
            standards = probe.scalar("标准总数", _SQL_COUNT_STANDARDS)
            pairs = probe.q("机构共享标准 Top 对", _SQL_ORG_PAIRS, (limit_,))
            pair_total = probe.scalar("协作对总数", _SQL_ORG_PAIR_TOTAL)
            per_std = probe.q("每标准的机构数分布", _SQL_ORGS_PER_STANDARD)
            partners = {
                row[0]: {"partners": row[1], "standards": row[2]}
                for row in probe.q("枢纽机构伙伴数", _SQL_ORG_PARTNERS, (ids_param,))
            }
            joint = probe.q("联合主管部门案例", _SQL_JOINT_ADMIN)
            joint_orgs: dict[str, dict] = {}
            if joint:
                detail_ids = json.dumps([row[0] for row in joint], ensure_ascii=False)
                for sid, org, org_label, std_label in probe.q(
                    "联合主管部门明细", _SQL_JOINT_ADMIN_DETAIL, (detail_ids,)
                ):
                    slot = joint_orgs.setdefault(
                        sid, {"orgs": [], "name": std_label, "std_label": org_label}
                    )
                    slot["orgs"].append(org_name.get(org, org))
            top10_cov = probe.scalar(
                "Top10 机构覆盖标准数", _SQL_TOP10_ORG_COVERAGE
            )

        multi_role = [o for o in orgs if len(o["roles"]) > 1]
        hubs = []
        for org in orgs[:limit_]:
            stat = partners.get(org["id"], {})
            hubs.append(
                {
                    "org": org["id"],
                    "name": org["name"],
                    "roles": org["roles"],
                    "standards": org["standards"],
                    "standards_pct": _pct(org["standards"], standards),
                    "partners": stat.get("partners", 0),
                }
            )

        return {
            **_head(dataset),
            "totals": {
                "standards": standards,
                "organizations": len(orgs),
                "pairs": pair_total,
                "multi_role_orgs": len(multi_role),
                "joint_admin_standards": len(joint),
                "top10_coverage_pct": _pct(top10_cov, standards),
            },
            "pairs": [
                {
                    "a": a,
                    "a_name": org_name.get(a, a),
                    "b": b,
                    "b_name": org_name.get(b, b),
                    "shared": shared,
                    "shared_pct": _pct(shared, standards),
                }
                for a, b, shared in pairs
            ],
            "hubs": hubs,
            "orgs_per_standard": [{"orgs": n, "standards": c} for n, c in per_std],
            "joint_admin_cases": [
                {
                    "std": sid,
                    "name": joint_orgs.get(sid, {}).get("name", sid),
                    "orgs": joint_orgs.get(sid, {}).get("orgs", []),
                    "count": n,
                }
                for sid, n in joint
            ],
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }

    return _cached(("org_collaboration", dataset, limit), build)


# --------------------------------------------------------------------------
# 4. 起草单位集中度
# --------------------------------------------------------------------------


def _standards_with_unit(dataset: str) -> int:
    def build() -> int:
        with _open(dataset) as (_conn, probe):
            return probe.scalar("有起草单位的标准数", _SQL_STD_WITH_UNIT)

    return _cached(("_standards_with_unit", dataset), build)


def _standards_with_person(dataset: str) -> int:
    def build() -> int:
        with _open(dataset) as (_conn, probe):
            return probe.scalar("有起草人的标准数", _SQL_STD_WITH_PERSON)

    return _cached(("_standards_with_person", dataset), build)


def draft_unit_hotspots(dataset: str, limit: int = 20) -> dict:
    """起草单位集中度：Top 单位、HHI、CR-n、跨领域单位、各领域龙头单位。"""

    def build() -> dict:
        limit_ = max(1, int(limit))
        roots = _ics_profile(dataset)["root_names"]
        with _open(dataset) as (_conn, probe):
            standards = probe.scalar("标准总数", _SQL_COUNT_STANDARDS)
            dist = probe.q("单位参与标准数分布", _SQL_UNIT_DIST)
            top = probe.q("Top 起草单位", _SQL_UNIT_TOP, (limit_,))
            cross = probe.q("跨 ICS 一级领域单位", _SQL_UNIT_CROSS_DOMAIN, (limit_,))
            leaders = probe.q("各领域龙头单位", _SQL_UNIT_DOMAIN_LEADERS)
            per_std = probe.q("每标准起草单位数分布", _SQL_UNITS_PER_STD)
            ids = {row[0] for row in cross} | {row[1] for row in leaders}
            unit_names: dict[str, str] = {}
            if ids:
                unit_names = dict(
                    probe.q(
                        "单位名称索引",
                        _SQL_ID_LABELS,
                        (json.dumps(sorted(ids), ensure_ascii=False),),
                    )
                )
        with_unit = _standards_with_unit(dataset)

        total_edges = sum(c * units for c, units in dist)
        total_units = sum(units for _c, units in dist)
        sum_c2 = sum(c * c * units for c, units in dist)
        hhi = round(sum_c2 / (total_edges**2), 6) if total_edges else 0.0
        sorted_counts = sorted(((c, units) for c, units in dist), reverse=True)
        cr: dict[str, float] = {}
        for k in (1, 10, 50, 100):
            remain, acc = k, 0
            for c, units in sorted_counts:
                if remain <= 0:
                    break
                take = min(remain, units)
                acc += take * c
                remain -= take
            cr[f"top{k}_share_pct"] = _pct(acc, total_edges)
        units_once = sum(units for c, units in dist if c == 1)
        per_std_median = _median([n for n, k in per_std for _ in range(k)])
        per_std_max = max((n for n, _k in per_std), default=0)

        return {
            **_head(dataset),
            "totals": {
                "standards": standards,
                "standards_with_unit": with_unit,
                "draft_units": total_units,
                "unit_links": total_edges,
                "avg_units_per_standard": round(total_edges / standards, 2)
                if standards
                else 0,
                "median_units_per_standard": per_std_median,
                "max_units_per_standard": per_std_max,
                "hhi": hhi,
                "units_with_one_standard": units_once,
                "units_with_one_standard_pct": _pct(units_once, total_units),
                "max_unit_standards": sorted_counts[0][0] if sorted_counts else 0,
                **cr,
            },
            "top_units": [
                {
                    "unit": uid,
                    "name": label,
                    "standards": c or 0,
                    "share_pct": _pct(c or 0, total_edges),
                }
                for uid, label, c in top
            ],
            "cross_domain": [
                {
                    "unit": uid,
                    "name": unit_names.get(uid, uid),
                    "domains": r,
                    "standards": s,
                }
                for uid, r, s in cross
            ],
            "domain_leaders": [
                {
                    "root": root,
                    "root_name": roots.get(root, root),
                    "unit": unit_names.get(unit, unit),
                    "links": c,
                    "domain_links": tot,
                    "share_pct": _pct(c, tot),
                }
                for root, unit, c, tot in leaders
            ],
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }

    return _cached(("draft_unit_hotspots", dataset, limit), build)


# --------------------------------------------------------------------------
# 5. 起草人网络
# --------------------------------------------------------------------------


def person_network(dataset: str, limit: int = 20) -> dict:
    """高产起草人、跨机构/跨领域起草人（按 DRAFT_STAFF_INFO 的哈希 ID 去重）。"""

    def build() -> dict:
        limit_ = max(1, int(limit))
        roots = _ics_profile(dataset)["root_names"]
        with _open(dataset) as (_conn, probe):
            standards = probe.scalar("标准总数", _SQL_COUNT_STANDARDS)
            dist = probe.q("起草人参与标准数分布", _SQL_PERSON_DIST)
            top = probe.q("高产起草人 Top", _SQL_PERSON_TOP, (limit_,))
            cross_org = probe.q("跨机构起草人", _SQL_PERSON_CROSS_ORG, (limit_,))
            cross_domain = probe.q(
                "跨领域起草人", _SQL_PERSON_CROSS_DOMAIN, (limit_,)
            )
            ids = (
                {row[0] for row in top}
                | {row[0] for row in cross_org}
                | {row[0] for row in cross_domain}
            )
            names: dict[str, str] = {}
            if ids:
                names = dict(
                    probe.q(
                        "起草人姓名索引",
                        _SQL_ID_LABELS,
                        (json.dumps(sorted(ids), ensure_ascii=False),),
                    )
                )
        with_person = _standards_with_person(dataset)

        persons = sum(p for _c, p in dist)
        edges_total = sum((c or 0) * p for c, p in dist)
        once = sum(p for c, p in dist if c == 1)
        sorted_dist = sorted(((c or 0, p) for c, p in dist), reverse=True)
        remain, acc = 10, 0
        for c, p in sorted_dist:
            if remain <= 0:
                break
            take = min(remain, p)
            acc += take * c
            remain -= take
        top10_share = _pct(acc, edges_total)

        return {
            **_head(dataset),
            "totals": {
                "standards": standards,
                "standards_with_person": with_person,
                "persons": persons,
                "person_links": edges_total,
                "persons_with_one_standard": once,
                "persons_with_one_standard_pct": _pct(once, persons),
                "max_person_standards": sorted_dist[0][0] if sorted_dist else 0,
                "top10_link_share_pct": top10_share,
                "prolific_10plus": sum(p for c, p in dist if (c or 0) >= 10),
                "prolific_5plus": sum(p for c, p in dist if (c or 0) >= 5),
            },
            "top_persons": [
                {
                    "person": pid,
                    "name": label,
                    "standards": c or 0,
                    "share_pct": _pct(c or 0, edges_total),
                }
                for pid, label, c in top
            ],
            "cross_org": [
                {
                    "person": pid,
                    "name": names.get(pid, pid),
                    "orgs": orgs,
                    "standards": s,
                }
                for pid, orgs, s in cross_org
            ],
            "cross_domain": [
                {
                    "person": pid,
                    "name": names.get(pid, pid),
                    "domains": r,
                    "standards": s,
                }
                for pid, r, s in cross_domain
            ],
            "domain_names": roots,
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }

    return _cached(("person_network", dataset, limit), build)


# --------------------------------------------------------------------------
# 6. 孤儿标准与数据质量
# --------------------------------------------------------------------------

_FIELDS = (
    ("en_name", "英文名称"),
    ("ccs", "中国标准分类号 CCS"),
    ("ics", "ICS 号字段"),
    ("plan_code", "计划编号"),
    ("org_scope", "行业/领域归属"),
    ("issue_date", "发布日期"),
    ("act_date", "实施日期"),
    ("type", "标准类型"),
)

_MISSING_SQL = """
SELECT
  SUM(CASE WHEN json_extract(props, '$.en_name') IS NULL
            OR json_extract(props, '$.en_name') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.ccs') IS NULL
            OR json_extract(props, '$.ccs') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.ics') IS NULL
            OR json_extract(props, '$.ics') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.plan_code') IS NULL
            OR json_extract(props, '$.plan_code') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.org_scope') IS NULL
            OR json_extract(props, '$.org_scope') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.issue_date') IS NULL
            OR json_extract(props, '$.issue_date') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.act_date') IS NULL
            OR json_extract(props, '$.act_date') = '' THEN 1 ELSE 0 END),
  SUM(CASE WHEN json_extract(props, '$.type') IS NULL
            OR json_extract(props, '$.type') = '' THEN 1 ELSE 0 END)
FROM nodes WHERE type = 'standard'
"""


def orphans_and_quality(dataset: str) -> dict:
    """无起草单位/无 ICS/无起草人的标准数、字段缺失率、源数据异常。"""

    def build() -> dict:
        with _open(dataset) as (_conn, probe):
            standards = probe.scalar("标准总数", _SQL_COUNT_STANDARDS)
            missing_rows = probe.q("字段缺失统计", _MISSING_SQL)[0]
            no_unit = probe.scalar("无起草单位的标准数", _SQL_NO_UNIT)
            no_person = probe.scalar("无起草人的标准数", _SQL_NO_PERSON)
            no_ics = probe.scalar("无 ICS 分类的标准数", _SQL_NO_ICS)
            no_org = probe.scalar("无主管/归口机构的标准数", _SQL_NO_ORG)
            complete = probe.scalar("三项齐全的标准数", _SQL_COMPLETE_THREE_WAY)
            act_before_issue = probe.scalar("实施早于发布的标准数", _SQL_ACT_BEFORE_ISSUE)
            year_mismatch = probe.scalar("标准号年份与发布年份不符", _SQL_YEAR_MISMATCH)
            dup_names = probe.q("同名标准", _SQL_DUP_NAMES)
            unknown_ics = probe.scalar("ICS 名称缺失节点数", _SQL_UNKNOWN_ICS)
            bad_root = probe.scalar("ICS 代码层级异常节点数", _SQL_BAD_ICS_ROOT)
            deprecating = probe.scalar("标记即将废止的标准数", _SQL_DEPRECATING)
            examples = {
                "no_unit": [r[0] for r in probe.q("无起草单位示例", _SQL_NO_UNIT_EXAMPLES)],
                "no_ics": [r[0] for r in probe.q("无 ICS 示例", _SQL_NO_ICS_EXAMPLES)],
                "year_mismatch": [
                    f"{code}({issue})"
                    for code, issue in probe.q(
                        "年份不符示例", _SQL_YEAR_MISMATCH_EXAMPLES
                    )
                ],
            }

        def item(key, label, count, severity, meaning):
            return {
                "key": key,
                "label": label,
                "count": count,
                "pct": _pct(count, standards),
                "severity": severity,
                "meaning": meaning,
            }

        return {
            **_head(dataset),
            "totals": {
                "standards": standards,
                "complete_three_way": complete,
                "complete_three_way_pct": _pct(complete, standards),
            },
            "orphans": [
                item(
                    "no_person",
                    "无起草人（DRAFT_STAFF_INFO 为空或无法哈希去重）",
                    no_person,
                    "高",
                    "无法建立专家/机构情报，也无法追溯「谁参与了这项标准」",
                ),
                item(
                    "no_ics",
                    "无 ICS 分类（ICS_NAME1_FULL 为空或不可解析）",
                    no_ics,
                    "中",
                    "领域统计系统性缺失，领域级覆盖率被低估",
                ),
                item(
                    "no_unit",
                    "无起草单位",
                    no_unit,
                    "中",
                    "无法回溯起草主体责任，招投标画像缺失",
                ),
                item(
                    "no_org",
                    "无主管/归口机构",
                    no_org,
                    "低",
                    "归口路径断链",
                ),
            ],
            "missing_fields": [
                {
                    "key": key,
                    "label": label,
                    "missing": (missing_rows[i] or 0) if missing_rows else 0,
                    "pct": _pct((missing_rows[i] or 0) if missing_rows else 0, standards),
                }
                for i, (key, label) in enumerate(_FIELDS)
            ],
            "anomalies": [
                item(
                    "act_before_issue",
                    "实施日期早于发布日期",
                    act_before_issue,
                    "中",
                    "源字段填写错误，或换版时未同步",
                ),
                item(
                    "year_mismatch",
                    "标准号年份与发布年份不一致",
                    year_mismatch,
                    "低",
                    "以标准号年份判断新旧会误判，须以 issue_date 为准",
                ),
                item(
                    "unknown_ics",
                    "ICS 节点名称为「未知」",
                    unknown_ics,
                    "低",
                    "源 ICS 名称缺失，领域标签不可读",
                ),
                item(
                    "bad_ics_root",
                    "ICS 代码层级异常（一级码非两位）",
                    bad_root,
                    "低",
                    "解析异常，需在清洗阶段修正",
                ),
                item(
                    "deprecating",
                    "状态为「即将废止」",
                    deprecating,
                    "高",
                    "替代关系的前置信号，是修订预警产品的核心输入",
                ),
            ],
            "duplicate_name_groups": [
                {"name": n, "count": c} for n, c in dup_names
            ],
            "examples": examples,
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }

    return _cached(("orphans_and_quality", dataset), build)


# --------------------------------------------------------------------------
# 7. 修订预警
# --------------------------------------------------------------------------

_BUCKETS = (
    ("gte20", "≥20 年", 20, None),
    ("y15_20", "15–20 年", 15, 20),
    ("y10_15", "10–15 年", 10, 15),
    ("y5_10", "5–10 年", 5, 10),
    ("lt5", "<5 年", 0, 5),
)


def _years_between(start: str, end: str) -> float | None:
    try:
        y1, m1, d1 = (int(x) for x in start.split("-"))
        y2, m2, d2 = (int(x) for x in end.split("-"))
    except (ValueError, AttributeError):
        return None
    return round(((date(y2, m2, d2) - date(y1, m1, d1)).days) / 365.25, 1)


def revision_watch(dataset: str, top: int = 20) -> dict:
    """按 act_date（缺失回退 issue_date）识别实施年限久远、可能面临修订的标准。

    基准日取本数据集内出现的最晚日期（max(act_date, issue_date)），
    使结果随数据快照固定、可复现，而不是随运行日期漂移。
    """

    def build() -> dict:
        top_ = max(1, int(top))
        with _open(dataset) as (_conn, probe):
            rows = probe.q("标准日期与状态", _SQL_STD_DATES)
            domain_rows = probe.q("标准所属 ICS 一级领域", _SQL_STD_DOMAINS)
        roots = _ics_profile(dataset)["root_names"]
        domain_of = {src: root for src, root in domain_rows if root}

        dated = []
        for sid, code, name, issue, act, state, stype in rows:
            eff = act or issue or ""
            dated.append(
                {
                    "std": sid,
                    "code": code,
                    "name": name or "",
                    "issue_date": issue or "",
                    "act_date": act or "",
                    "effective_date": eff,
                    "effective_basis": "实施日期" if act else "发布日期（实施日期缺失）",
                    "state": state or "",
                    "type": stype or "",
                    "domain": roots.get(domain_of.get(sid, ""), domain_of.get(sid, "")),
                    "domain_code": domain_of.get(sid, ""),
                }
            )

        reference = max(
            (d["effective_date"] for d in dated if len(d["effective_date"]) == 10),
            default="",
        )
        for d in dated:
            d["age_years"] = (
                _years_between(d["effective_date"], reference)
                if len(d["effective_date"]) == 10 and reference
                else None
            )

        standards = len(dated)
        buckets = []
        for key, label, lo, hi in _BUCKETS:
            members = [
                d
                for d in dated
                if d["age_years"] is not None
                and d["age_years"] >= lo
                and (hi is None or d["age_years"] < hi)
            ]
            buckets.append(
                {
                    "key": key,
                    "label": label,
                    "count": len(members),
                    "pct": _pct(len(members), standards),
                }
            )
        undated = sum(1 for d in dated if d["age_years"] is None)

        aged = [d for d in dated if d["age_years"] is not None and d["age_years"] >= 10]
        aged.sort(key=lambda d: (-(d["age_years"] or 0), d["code"]))
        # 「最老的 N 项」在报告里表头写死「现行标准」，因此必须只取 state = 现行；
        # 历史缺陷：曾混入 state = 即将废止 的项（如 GB 7916-1987），与表头口径不符。
        aged_current = [d for d in aged if d["state"] == STATE_CURRENT]

        by_domain: dict[str, dict] = {}
        for d in dated:
            if not d["domain_code"]:
                continue
            slot = by_domain.setdefault(
                d["domain_code"],
                {
                    "code": d["domain_code"],
                    "name": d["domain"],
                    "standards": 0,
                    "aged_10y": 0,
                },
            )
            slot["standards"] += 1
            if d["age_years"] is not None and d["age_years"] >= 10:
                slot["aged_10y"] += 1
        domain_rows_out = sorted(by_domain.values(), key=lambda r: -r["standards"])[:15]
        for slot in domain_rows_out:
            slot["aged_10y_pct"] = _pct(slot["aged_10y"], slot["standards"])

        deprecating = [d for d in dated if d["state"] == "即将废止"]
        dep_ages = [d["age_years"] for d in deprecating if d["age_years"] is not None]

        return {
            **_head(dataset),
            "reference_date": reference,
            "basis_note": "优先使用 act_date（实施日期）；缺失时回退 issue_date（发布日期）",
            "totals": {
                "standards": standards,
                "dated": standards - undated,
                "undated": undated,
                "aged_10y": len(aged),
                "aged_10y_pct": _pct(len(aged), standards),
                # 与「最老的 N 项现行标准」同口径（只算 state = 现行），供报告对账/脚注使用
                "aged_10y_current": len(aged_current),
                "aged_20y": sum(
                    1
                    for d in dated
                    if d["age_years"] is not None and d["age_years"] >= 20
                ),
                "median_age": _median(
                    [d["age_years"] for d in dated if d["age_years"] is not None]
                ),
                "deprecating": len(deprecating),
                "deprecating_median_age": _median(dep_ages),
            },
            "buckets": buckets,
            "oldest": aged_current[:top_],
            "by_domain": domain_rows_out,
            "query_timings": probe.timings,
            "elapsed_ms": probe.elapsed_ms,
        }

    return _cached(("revision_watch", dataset, top), build)


# --------------------------------------------------------------------------
# 8. 商业价值机会评分
# --------------------------------------------------------------------------

SCORE_WEIGHTS = {
    "evidence_strength": 0.40,
    "audience": 0.25,
    "monetization": 0.20,
    "effort_reverse": 0.15,
}
SCORE_FORMULA = (
    "score = 100 × (0.40×证据强度 + 0.25×客群规模 + 0.20×变现强度 + 0.15×(1−落地成本))"
)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _score(evidence: float, audience: float, monetization: float, effort: float) -> int:
    raw = (
        SCORE_WEIGHTS["evidence_strength"] * _clamp(evidence)
        + SCORE_WEIGHTS["audience"] * _clamp(audience)
        + SCORE_WEIGHTS["monetization"] * _clamp(monetization)
        + SCORE_WEIGHTS["effort_reverse"] * (1 - _clamp(effort))
    )
    return round(raw * 100)


def _priority(score: int) -> str:
    if score >= 70:
        return "P0"
    if score >= 55:
        return "P1"
    return "P2"


def _cost_label(effort: float) -> str:
    if effort <= 0.3:
        return "低"
    if effort <= 0.6:
        return "中"
    return "高"


def value_opportunities(dataset: str) -> dict:
    """把各项分析汇总为可排序的商业价值机会打分表。"""

    def build() -> dict:
        ics = ics_coverage(dataset)
        org = org_collaboration(dataset)
        units = draft_unit_hotspots(dataset)
        persons = person_network(dataset)
        quality = orphans_and_quality(dataset)
        watch = revision_watch(dataset)
        standards = quality["totals"]["standards"] or 1

        gap = ics["gap_summary"]
        aged = watch["totals"]
        rec_heavy = ics["recommended_heavy"]
        rec_total = ics["totals"]["classified_by_dataset"]["recommended"]
        opportunities = []

        opportunities.append(
            {
                "id": "O1",
                "name": "强制性主导领域的「合规缺口库」订阅",
                "thesis": "强制性标准重仓、推荐性标准稀薄的一级领域，企业无现成方法标准可用，"
                "合规咨询与自建规程需求集中。",
                "evidence": {
                    "gap_domains": gap["domains"],
                    "compulsory_standards_in_gaps": gap["compulsory_standards"],
                    "compulsory_share_pct": gap["compulsory_share_pct"],
                    "top_domain": gap["top_domain"],
                    "top_density_ratio": gap["top_ratio"],
                    "level2_compulsory_only": ics["level2_compulsory_only"]["count"],
                },
                "evidence_text": (
                    f"{gap['domains']} 个 ICS 一级领域的强制性占比 ≥ 推荐性 2 倍，"
                    f"覆盖 {gap['compulsory_standards']} 项强制性标准"
                    f"（占强制性已分类 {gap['compulsory_share_pct']}%）；"
                    f"头号领域「{gap['top_domain']}」密度比 {gap['top_ratio']}"
                ),
                "target_customers": [
                    "合规咨询机构",
                    "检测/认证机构",
                    "出口制造企业法务与 EHS 团队",
                ],
                "monetization": [
                    "领域缺口评估报告（按行业打包）",
                    "合规清单 API 按调用计费",
                    "年度订阅 + 变更推送",
                ],
                "effort": 0.35,
                "audience": 0.9,
                "monetization_strength": 0.85,
                "evidence_strength": gap["compulsory_share_pct"] / 100,
                "confidence": "高",
                "confidence_reason": "覆盖率差分直接来自三套库的 ICS 归属统计，口径一致、可逐项复核",
            }
        )

        opportunities.append(
            {
                "id": "O2",
                "name": "实施年限 ≥10 年标准的「修订预警」监控",
                "thesis": "存量老标准是替代/修订的高概率池，谁先感知谁先拿到换版咨询与检测重做订单。",
                "evidence": {
                    "aged_10y": aged["aged_10y"],
                    "aged_10y_pct": aged["aged_10y_pct"],
                    "aged_20y": aged["aged_20y"],
                    "median_age": aged["median_age"],
                    "deprecating": aged["deprecating"],
                    "reference_date": watch["reference_date"],
                },
                "evidence_text": (
                    f"{aged['aged_10y']} 项标准实施已满 10 年（{aged['aged_10y_pct']}%），"
                    f"其中 {aged['aged_20y']} 项满 20 年；"
                    f"另有 {aged['deprecating']} 项状态已为「即将废止」"
                ),
                "target_customers": [
                    "生产企业质量部",
                    "第三方检测机构",
                    "认证机构",
                    "标准化技术委员会",
                ],
                "monetization": [
                    "换版预警年费订阅",
                    "替代标准映射数据包",
                    "检测项目重估服务",
                ],
                "effort": 0.4,
                "audience": 0.85,
                "monetization_strength": 0.8,
                "evidence_strength": aged["aged_10y_pct"] / 100,
                "confidence": "中高",
                "confidence_reason": "年限是替代的强相关而非因果；图谱未存「替代关系」边，需另接公告数据确认",
            }
        )

        opportunities.append(
            {
                "id": "O3",
                "name": "「谁在写标准」起草单位与专家情报",
                "thesis": "起草单位与起草人是投标联合体、技术尽调、专家邀约的硬约束信息，集中度越高越可枚举。",
                "evidence": {
                    "draft_units": units["totals"]["draft_units"],
                    "unit_links": units["totals"]["unit_links"],
                    "hhi": units["totals"]["hhi"],
                    "top10_share_pct": units["totals"]["top10_share_pct"],
                    "top50_share_pct": units["totals"]["top50_share_pct"],
                    "cross_domain_units": len(units["cross_domain"]),
                    "top_unit": units["top_units"][0]["name"] if units["top_units"] else "",
                    "top_unit_standards": units["top_units"][0]["standards"]
                    if units["top_units"]
                    else 0,
                    "persons": persons["totals"]["persons"],
                    "prolific_10plus": persons["totals"]["prolific_10plus"],
                },
                "evidence_text": (
                    f"{units['totals']['draft_units']} 家起草单位、"
                    f"{persons['totals']['persons']} 位起草人；"
                    f"Top10 单位占 {units['totals']['top10_share_pct']}% 的起草关系，"
                    f"HHI={units['totals']['hhi']}；"
                    f"{persons['totals']['prolific_10plus']} 位专家参与 ≥10 项标准"
                ),
                "target_customers": [
                    "投标企业 BD/联合体组建",
                    "投资机构技术尽调",
                    "标准化服务机构",
                    "猎头/专家网络",
                ],
                "monetization": [
                    "机构-专家画像数据包",
                    "投标对手情报订阅",
                    "专家邀约撮合佣金",
                ],
                "effort": 0.3,
                "audience": 0.75,
                "monetization_strength": 0.75,
                "evidence_strength": _clamp(units["totals"]["top50_share_pct"] / 100 * 1.6),
                "confidence": "高",
                "confidence_reason": "单位/专家关系为结构化边，可直接导出名单；人员按哈希 ID 去重，避免同名混淆",
            }
        )

        opportunities.append(
            {
                "id": "O4",
                "name": "「找谁立项」归口路径与机构协作图谱",
                "thesis": "标准立项的第一道门是归口技术委员会；图谱把标准-机构-领域路径固化成可查询产品。",
                "evidence": {
                    "organizations": org["totals"]["organizations"],
                    "pairs": org["totals"]["pairs"],
                    "top10_coverage_pct": org["totals"]["top10_coverage_pct"],
                    "multi_role_orgs": org["totals"]["multi_role_orgs"],
                    "joint_admin_standards": org["totals"]["joint_admin_standards"],
                    "top_hub": org["hubs"][0]["name"] if org["hubs"] else "",
                    "top_hub_standards": org["hubs"][0]["standards"] if org["hubs"] else 0,
                },
                "evidence_text": (
                    f"{org['totals']['organizations']} 家机构、"
                    f"{org['totals']['pairs']} 组共享标准关系；"
                    f"Top10 机构覆盖 {org['totals']['top10_coverage_pct']}% 的标准；"
                    f"头部枢纽「{org['hubs'][0]['name'] if org['hubs'] else ''}」"
                    f"关联 {org['hubs'][0]['standards'] if org['hubs'] else 0} 项标准"
                ),
                "target_customers": [
                    "拟立项企业",
                    "地方标准化研究院",
                    "行业协会",
                    "产业园区招商",
                ],
                "monetization": ["归口路径查询 SaaS", "立项可行性报告", "机构影响力榜单"],
                "effort": 0.45,
                "audience": 0.65,
                "monetization_strength": 0.6,
                "evidence_strength": _clamp(
                    org["totals"]["top10_coverage_pct"] / 100 * 1.5
                ),
                "confidence": "中",
                "confidence_reason": (
                    f"协作对以「主管↔归口」配对为主（联合主管仅 "
                    f"{org['totals']['joint_admin_standards']} 例），跨机构网络真实密度低于表象"
                ),
            }
        )

        opportunities.append(
            {
                "id": "O5",
                "name": "缺失字段补全与数据质检外包",
                "thesis": "「无起草人」「无 ICS」是系统性缺口，补全后的数据可直接卖成更贵的合规与专家数据集。",
                "evidence": {
                    "standards": standards,
                    "no_person": quality["orphans"][0]["count"],
                    "no_person_pct": quality["orphans"][0]["pct"],
                    "no_ics": quality["orphans"][1]["count"],
                    "no_unit": quality["orphans"][2]["count"],
                    "complete_three_way_pct": quality["totals"]["complete_three_way_pct"],
                    "deprecating": quality["anomalies"][4]["count"],
                },
                "evidence_text": (
                    f"{quality['orphans'][0]['count']} 项标准（{quality['orphans'][0]['pct']}%）无起草人，"
                    f"{quality['orphans'][1]['count']} 项无 ICS，"
                    f"仅 {quality['totals']['complete_three_way_pct']}% 的标准三维齐全"
                ),
                "target_customers": [
                    "数据买家（合规/风控）",
                    "标准化研究院",
                    "监管科技公司",
                ],
                "monetization": [
                    "补全后的增强数据集",
                    "数据质检报告",
                    "按条计价的数据清洗服务",
                ],
                "effort": 0.55,
                "audience": 0.6,
                "monetization_strength": 0.55,
                "evidence_strength": _clamp(quality["orphans"][0]["count"] / standards),
                "confidence": "中高",
                "confidence_reason": "缺口规模可精确计数；补全手段（公告页解析）未在本仓库验证",
            }
        )

        opportunities.append(
            {
                "id": "O6",
                "name": "推荐性主导领域的「参标/竞品标准」机会图",
                "thesis": "推荐性标准密集而强制性薄弱的领域（如信息技术），是团体标准与企业标准参标、"
                "竞品技术路线解读的主战场。",
                "evidence": {
                    "domains": len(rec_heavy),
                    "recommended_standards": sum(r["recommended"] for r in rec_heavy),
                    "top_domain": rec_heavy[0]["name"] if rec_heavy else "",
                    "top_domain_recommended": rec_heavy[0]["recommended"] if rec_heavy else 0,
                    "top_domain_compulsory": rec_heavy[0]["compulsory"] if rec_heavy else 0,
                },
                "evidence_text": (
                    f"{len(rec_heavy)} 个领域推荐性占比不足强制性的 2/3，"
                    f"合计 {sum(r['recommended'] for r in rec_heavy)} 项推荐性标准；"
                    f"头号领域「{rec_heavy[0]['name'] if rec_heavy else ''}」"
                    f"推荐性 {rec_heavy[0]['recommended'] if rec_heavy else 0} / "
                    f"强制性 {rec_heavy[0]['compulsory'] if rec_heavy else 0}"
                ),
                "target_customers": [
                    "科技企业标准部",
                    "产业联盟/团体标准组织",
                    "券商与产业研究员",
                ],
                "monetization": ["参标机会榜单", "竞品标准路线报告", "团体标准立项服务"],
                "effort": 0.5,
                "audience": 0.7,
                "monetization_strength": 0.6,
                "evidence_strength": _clamp(
                    sum(r["recommended"] for r in rec_heavy) / max(1, rec_total)
                ),
                "confidence": "中",
                "confidence_reason": "仅覆盖 6–8 个头部领域（截断），且未纳入团体标准/企业标准数据",
            }
        )

        for opp in opportunities:
            opp["score"] = _score(
                opp["evidence_strength"],
                opp["audience"],
                opp["monetization_strength"],
                opp["effort"],
            )
            opp["priority"] = _priority(opp["score"])
            opp["cost"] = _cost_label(opp["effort"])
            opp["audience_score"] = round(opp["audience"], 2)
            opp["monetization_score"] = round(opp["monetization_strength"], 2)
            opp["evidence_score"] = round(opp["evidence_strength"], 2)
            opp["effort_score"] = round(opp["effort"], 2)

        opportunities.sort(key=lambda o: (-o["score"], o["id"]))
        return {
            **_head(dataset),
            "scoring": {
                "formula": SCORE_FORMULA,
                "weights": SCORE_WEIGHTS,
                "priority_rule": "score ≥70 → P0；55–69 → P1；<55 → P2",
                "inputs_note": "证据强度按数据集实测比例计算（原始数值见各机会 evidence 字段）；"
                "客群规模、变现强度、落地成本为 0–1 的人工标定值，属主观假设",
            },
            "opportunities": opportunities,
            "evidence_snapshot": {
                "ics_gap": gap,
                "revision": {
                    "aged_10y": aged["aged_10y"],
                    "aged_10y_pct": aged["aged_10y_pct"],
                    "deprecating": aged["deprecating"],
                },
                "orgs": org["totals"],
                "units": units["totals"],
                "persons": persons["totals"],
                "quality": quality["totals"],
            },
            "query_timings": [],
            "elapsed_ms": 0.0,
        }

    return _cached(("value_opportunities", dataset), build)


# --------------------------------------------------------------------------
# 汇总入口
# --------------------------------------------------------------------------

ANALYSES = (
    ("inventory", "数据资产盘点", dataset_inventory),
    ("ics_coverage", "ICS 领域覆盖", ics_coverage),
    ("org_collaboration", "机构协作网络", org_collaboration),
    ("draft_units", "起草单位集中度", draft_unit_hotspots),
    ("persons", "起草人网络", person_network),
    ("quality", "孤儿与质量", orphans_and_quality),
    ("revision", "修订预警", revision_watch),
    ("opportunities", "商业价值机会", value_opportunities),
)


def analyse_dataset(dataset: str, limit: int = 20) -> dict:
    """一次性跑完某数据集的全部分析（结果均走缓存，重复调用几乎零成本）。"""
    started = time.perf_counter()
    result = {
        "dataset": dataset,
        "dataset_label": dataset_label(dataset),
        "generated_at": _now(),
        "results": {},
    }
    for key, title, fn in ANALYSES:
        if key in ("draft_units", "persons", "org_collaboration"):
            value = fn(dataset, limit)  # type: ignore[misc]
        else:
            value = fn(dataset)  # type: ignore[misc]
        value["title"] = title
        result["results"][key] = value
    result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result
