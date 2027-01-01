#!/usr/bin/env python3
"""`gbkg.core` 只读查询核心的单元测试（纯标准库 unittest，无第三方依赖）。

只读打开真实图库（`mode=ro`），大库（recommended）仅做小 limit 查询，
整套用例耗时以毫秒计。运行：

    uv run python -m unittest tests.test_kg_core -v
"""

from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:  # 未安装（可编辑）时兜底
    sys.path.insert(0, str(ROOT / "src"))

from gbkg import core as kg_core  # noqa: E402


def require(value, message="期望非空结果，实际为 None"):
    """把 `dict | None` 收窄为非空值：查询返回 None 时给出明确失败信息。"""
    if value is None:
        raise AssertionError(message)
    return value

# 稳定的锚点节点（强制性数据集，GB 1002-2024 单相插头插座）
ANCHOR = "std:GB1002-2024"


class KGCoreTestCase(unittest.TestCase):
    """公共基线：确认图库可用，避免测试在缺数据时给出误导性失败。"""

    @classmethod
    def setUpClass(cls) -> None:
        missing = [name for name in kg_core.DATASETS if not kg_core.dataset_available(name)]
        if missing:
            raise unittest.SkipTest(f"数据集未构建，跳过：{', '.join(missing)}")
        cls.node = kg_core.node(id=ANCHOR)
        if cls.node is None:  # 锚点节点是全部用例的前提
            raise unittest.SkipTest(f"锚点节点 {ANCHOR} 不存在，跳过")


class TestSearch(KGCoreTestCase):
    def test_search_by_standard_code(self) -> None:
        result = kg_core.search(q="GB1002", limit=5)
        self.assertEqual(result["dataset"], "compulsory")
        self.assertEqual(result["query"], "GB1002")
        self.assertEqual(result["type"], "")
        self.assertGreaterEqual(result["count"], 1)
        self.assertLessEqual(result["count"], len(result["items"]))
        ids = [item["id"] for item in result["items"]]
        self.assertIn(ANCHOR, ids)
        item = result["items"][ids.index(ANCHOR)]
        self.assertEqual(item["type"], "standard")
        self.assertEqual(item["type_label"], "国家标准")
        self.assertTrue(item["label"])
        self.assertIsInstance(item["subtitle"], str)
        self.assertIsInstance(item["degree"], int)

    def test_search_respects_limit_and_type_filter(self) -> None:
        all_items = kg_core.search(q="GB", limit=5)
        self.assertLessEqual(len(all_items["items"]), 5)
        typed = kg_core.search(q="GB", type="standard", limit=5)
        self.assertEqual(typed["type"], "standard")
        self.assertTrue(typed["items"], "按 standard 过滤应至少命中一条")
        self.assertTrue(all(item["type"] == "standard" for item in typed["items"]))
        for item in typed["items"]:
            self.assertTrue(item["id"].startswith("std:"), item["id"])

    def test_search_clamps_limit(self) -> None:
        self.assertLessEqual(len(kg_core.search(q="GB", limit=10_000)["items"]), 100)
        self.assertEqual(kg_core.search(q="GB", limit=0)["count"], 1)

    def test_search_empty_query_lists_nodes(self) -> None:
        result = kg_core.search(q="", type="ics", limit=3)
        self.assertTrue(result["items"])
        self.assertTrue(all(item["type"] == "ics" for item in result["items"]))

    def test_search_escapes_like_wildcards(self) -> None:
        # `%` / `_` 必须被转义为字面量，不得退化成「匹配一切」
        self.assertEqual(kg_core.search(q="%", limit=10)["count"], 0)
        self.assertEqual(kg_core.search(q="_", limit=10)["count"], 0)

    def test_search_unknown_type_raises(self) -> None:
        with self.assertRaises(kg_core.QueryError):
            kg_core.search(q="GB", type="spaceship")


class TestNode(KGCoreTestCase):
    def test_node_returns_props_and_relations(self) -> None:
        payload = require(self.node, f"{ANCHOR} 查询返回 None")
        self.assertEqual(payload["id"], ANCHOR)
        self.assertEqual(payload["type"], "standard")
        self.assertEqual(payload["type_label"], "国家标准")
        self.assertIsInstance(payload["props"], dict)
        self.assertTrue(payload["props"].get("name"), "标准节点应带 name 属性")
        self.assertIsInstance(payload["relations"], list)
        self.assertTrue(payload["relations"], f"{ANCHOR} 应至少有一组关联")
        for group in payload["relations"]:
            self.assertIn("edge_type", group)
            self.assertIn(group["edge_type"], kg_core.EDGE_TYPE_LABELS)
            self.assertIsInstance(group["neighbors"], list)
            self.assertLessEqual(len(group["neighbors"]), 24)
            self.assertGreaterEqual(group["count"], len(group["neighbors"]))

    def test_node_missing_returns_none(self) -> None:
        self.assertIsNone(kg_core.node(id="std:不存在的标准-9999"))


class TestExpand(KGCoreTestCase):
    def test_expand_one_hop_subgraph(self) -> None:
        limit = 12
        sub = require(kg_core.expand(id=ANCHOR, limit=limit))
        self.assertEqual(sub["center"], ANCHOR)
        ids = [node["id"] for node in sub["nodes"]]
        self.assertIn(ANCHOR, ids)
        # limit 约束的是「中心节点的一跳邻居数」；ICS 祖先链为额外补全，不计入 limit
        direct = [
            edge for edge in sub["edges"] if ANCHOR in (edge["source"], edge["target"])
        ]
        self.assertEqual(len(direct), min(limit, sub["total_incident"]))
        self.assertEqual(sub["truncated"], sub["total_incident"] > len(direct))
        # 子图结构自洽：所有边端点都在 nodes 中，边类型合法
        id_set = set(ids)
        for edge in sub["edges"]:
            self.assertIn(edge["source"], id_set)
            self.assertIn(edge["target"], id_set)
            self.assertIn(edge["type"], kg_core.EDGE_TYPE_LABELS)
        self.assertEqual(len(sub["edges"]), len(set(ids)) - 1, "子图应按树状展开")

    def test_expand_missing_returns_none(self) -> None:
        self.assertIsNone(kg_core.expand(id="std:不存在的标准-9999"))


class TestNeighbors(KGCoreTestCase):
    def test_neighbors_default_both_directions(self) -> None:
        result = require(kg_core.neighbors(id=ANCHOR, limit=5))
        self.assertEqual(result["node"], ANCHOR)
        self.assertEqual(result["direction"], "both")
        self.assertIsNone(result["edge_type"])
        self.assertLessEqual(len(result["neighbors"]), 5)
        self.assertGreaterEqual(result["count"], len(result["neighbors"]))
        self.assertEqual(result["truncated"], result["count"] > len(result["neighbors"]))
        for item in result["neighbors"]:
            self.assertIn(item["direction"], ("in", "out"))
            self.assertIn(item["edge_type"], kg_core.EDGE_TYPE_LABELS)

    def test_neighbors_filter_by_edge_type_and_direction(self) -> None:
        result = require(
            kg_core.neighbors(
                id=ANCHOR, edge_type="DRAFTED_BY_PERSON", direction="out", limit=3
            )
        )
        self.assertEqual(result["edge_type"], "DRAFTED_BY_PERSON")
        self.assertEqual(result["direction"], "out")
        self.assertTrue(result["neighbors"])
        for item in result["neighbors"]:
            self.assertEqual(item["edge_type"], "DRAFTED_BY_PERSON")
            self.assertEqual(item["direction"], "out")
            self.assertEqual(item["type"], "person")

    def test_neighbors_rejects_bad_filters(self) -> None:
        with self.assertRaises(kg_core.QueryError):
            kg_core.neighbors(id=ANCHOR, direction="up")
        with self.assertRaises(kg_core.QueryError):
            kg_core.neighbors(id=ANCHOR, edge_type="NOT_AN_EDGE")

    def test_neighbors_missing_returns_none(self) -> None:
        self.assertIsNone(kg_core.neighbors(id="std:不存在的标准-9999"))


class TestPath(KGCoreTestCase):
    def test_path_between_adjacent_nodes(self) -> None:
        neighbor = require(kg_core.neighbors(id=ANCHOR, limit=1))["neighbors"][0]
        result = kg_core.path(src=ANCHOR, dst=neighbor["id"])
        self.assertTrue(result["found"])
        self.assertEqual(result["hops"], 1)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(len(result["edges"]), 1)
        ids = [node["id"] for node in result["nodes"]]
        self.assertEqual(ids, [ANCHOR, neighbor["id"]])
        self.assertIn(result["edges"][0]["type"], kg_core.EDGE_TYPE_LABELS)

    def test_path_self_is_zero_hops(self) -> None:
        result = kg_core.path(src=ANCHOR, dst=ANCHOR)
        self.assertTrue(result["found"])
        self.assertEqual(result["hops"], 0)
        self.assertEqual(len(result["nodes"]), 1)
        self.assertEqual(result["edges"], [])

    def test_path_reports_missing_node(self) -> None:
        missing = "std:不存在的标准-9999"
        result = kg_core.path(src=ANCHOR, dst=missing)
        self.assertFalse(result["found"])
        self.assertIn(missing, result["missing"])
        self.assertEqual(result["nodes"], [])
        self.assertTrue(result["error"])


class TestStatsAndOverview(KGCoreTestCase):
    def test_stats_shape_and_counts(self) -> None:
        result = kg_core.stats()
        self.assertEqual(result["dataset"], "compulsory")
        self.assertEqual(result["dataset_label"], "强制性")
        self.assertGreater(result["node_counts"]["standard"], 0)
        self.assertGreater(result["edge_counts"]["CLASSIFIED_AS"], 0)
        for key in ("node_type_labels", "edge_type_labels", "top"):
            self.assertIn(key, result)
        self.assertEqual(
            set(result["node_type_labels"]), set(kg_core.NODE_TYPE_LABELS)
        )
        for items in result["top"].values():
            self.assertLessEqual(len(items), 10)
            for item in items:
                self.assertIn("id", item)
                self.assertIn("label", item)

    def test_stats_other_datasets_are_reachable(self) -> None:
        self.assertEqual(kg_core.stats(dataset="guidance")["node_counts"]["standard"], 943)

    def test_overview_small_limit(self) -> None:
        limit = 10
        result = kg_core.overview(mode="org-ics", min_weight=2, limit=limit)
        self.assertEqual(result["mode"], "org-ics")
        self.assertEqual(result["min_weight"], 2)
        # limit 约束的是聚合边数；每条边引入至多 2 个节点
        self.assertLessEqual(len(result["edges"]), limit)
        self.assertLessEqual(len(result["nodes"]), 2 * limit)
        ids = {node["id"] for node in result["nodes"]}
        self.assertTrue(ids)
        for edge in result["edges"]:
            self.assertIn(edge["source"], ids)
            self.assertIn(edge["target"], ids)
            self.assertGreaterEqual(edge["props"].get("weight", 0), 2)

    def test_overview_org_mode(self) -> None:
        limit = 10
        result = kg_core.overview(mode="org", min_weight=50, limit=limit)
        self.assertEqual(result["mode"], "org")
        self.assertLessEqual(len(result["edges"]), limit)
        self.assertTrue(result["edges"], "min_weight=50 下仍应有机构协作边")
        for node in result["nodes"]:
            self.assertEqual(node["type"], "organization")

    def test_overview_rejects_bad_mode(self) -> None:
        with self.assertRaises(kg_core.QueryError):
            kg_core.overview(mode="matrix")


class TestSqlReadOnly(KGCoreTestCase):
    def test_sql_select_returns_columns_and_rows(self) -> None:
        result = kg_core.sql(sql="SELECT type, COUNT(*) AS c FROM nodes GROUP BY type", limit=5)
        self.assertEqual(result["dataset"], "compulsory")
        self.assertEqual(result["columns"], ["type", "c"])
        self.assertLessEqual(result["row_count"], 5)
        for row in result["rows"]:
            self.assertEqual(len(row), 2)
            self.assertIsInstance(row[1], int)

    def test_sql_enforces_outer_limit(self) -> None:
        result = kg_core.sql(sql="SELECT id FROM nodes", limit=3)
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(result["limit"], 3)
        self.assertTrue(result["truncated"], "外层强制 LIMIT 必须截断超量结果")

    def test_sql_accepts_select_as_first_positional(self) -> None:
        # 兼容省略 dataset 的写法：sql("SELECT ...")
        result = kg_core.sql("SELECT COUNT(*) AS c FROM nodes")
        self.assertEqual(result["dataset"], "compulsory")
        self.assertGreater(result["rows"][0][0], 0)

    def test_sql_rejects_writes(self) -> None:
        for statement in (
            "DELETE FROM nodes",
            "INSERT INTO nodes(id) VALUES('x')",
            "UPDATE nodes SET label = 'x'",
            "DROP TABLE nodes",
            "PRAGMA table_info(nodes)",
            "SELECT name FROM sqlite_master",
            "SELECT 1; DROP TABLE nodes",
            "",
        ):
            with self.subTest(statement=statement):
                with self.assertRaises(kg_core.QueryError):
                    kg_core.sql(sql=statement)

    def test_sql_reports_sqlite_errors(self) -> None:
        with self.assertRaises(kg_core.QueryError):
            kg_core.sql(sql="SELECT nope FROM nodes")


class TestReadOnlyConnection(unittest.TestCase):
    def test_connection_is_readonly(self) -> None:
        with kg_core.db() as conn:
            with self.assertRaises(sqlite3.OperationalError) as ctx:
                conn.execute("DELETE FROM nodes")
            self.assertIn("readonly", str(ctx.exception))
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("CREATE TABLE should_not_exist(x)")

    def test_write_attempt_did_not_mutate_db(self) -> None:
        before = kg_core.stats()["node_counts"]["standard"]
        with kg_core.db() as conn:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM nodes WHERE type = 'standard'")
        self.assertEqual(kg_core.stats()["node_counts"]["standard"], before)


class TestUnknownDataset(unittest.TestCase):
    def test_unknown_dataset_raises_on_every_entry(self) -> None:
        calls = {
            "search": lambda: kg_core.search(dataset="bogus", q="GB"),
            "node": lambda: kg_core.node(dataset="bogus", id=ANCHOR),
            "expand": lambda: kg_core.expand(dataset="bogus", id=ANCHOR),
            "neighbors": lambda: kg_core.neighbors(dataset="bogus", id=ANCHOR),
            "path": lambda: kg_core.path(dataset="bogus", src=ANCHOR, dst=ANCHOR),
            "stats": lambda: kg_core.stats(dataset="bogus"),
            "overview": lambda: kg_core.overview(dataset="bogus"),
            "sql": lambda: kg_core.sql(dataset="bogus", sql="SELECT 1"),
        }
        for name, call in calls.items():
            with self.subTest(entry=name):
                with self.assertRaises(kg_core.DatasetError):
                    call()
        self.assertIsInstance(kg_core.DatasetError("x"), LookupError)

    def test_missing_db_path_raises_dataset_error(self) -> None:
        missing = ROOT / "data" / "__no_such_graph__.sqlite"
        with self.assertRaises(kg_core.DatasetError):
            kg_core.search(q="GB", db_path=missing)


class TestRecommendedSmallLimit(unittest.TestCase):
    """大库（37 万节点）只做小 limit 查询，保证整套测试 < 60 秒。"""

    def test_recommended_small_queries(self) -> None:
        if not kg_core.dataset_available("recommended"):
            self.skipTest("recommended 数据集未构建")
        searched = kg_core.search(dataset="recommended", q="GB", limit=2)
        self.assertEqual(searched["dataset"], "recommended")
        self.assertTrue(searched["items"])
        statistics = kg_core.stats(dataset="recommended")
        self.assertEqual(statistics["dataset"], "recommended")
        self.assertGreater(statistics["node_counts"]["standard"], 1000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
