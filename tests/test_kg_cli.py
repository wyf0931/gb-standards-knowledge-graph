#!/usr/bin/env python3
"""`kg_cli.py` 命令行的端到端测试（纯标准库 unittest）。

通过真实子进程调用 CLI，验证「退出码契约 + stdout 为可解析 JSON」，
不直调函数。

    uv run python -m unittest tests.test_kg_cli -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "kg_cli.py"

# 退出码契约（见 kg_cli.py docstring）
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_DATA = 3

ANCHOR = "std:GB1002-2024"


def run_cli(*args: str, timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        env=env,
    )


def run_json(*args: str) -> tuple[int, dict]:
    """执行 CLI 并解析 stdout 为 JSON，返回 (退出码, 解析结果)。"""
    proc = run_cli(*args, "--json")
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:  # 交给断言给出可读失败信息
        raise AssertionError(
            f"stdout 不是合法 JSON（exit={proc.returncode}）: {exc}\n"
            f"stdout={proc.stdout[:400]!r}\nstderr={proc.stderr[:400]!r}"
        ) from exc
    return proc.returncode, payload


class TestCliJsonOutputs(unittest.TestCase):
    """至少 3 个子命令：退出码 0 + stdout 可解析。"""

    def test_search(self) -> None:
        code, payload = run_json("search", "GB1002", "--limit", "5")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["dataset"], "compulsory")
        self.assertEqual(payload["query"], "GB1002")
        self.assertGreaterEqual(payload["count"], 1)
        ids = [item["id"] for item in payload["items"]]
        self.assertIn(ANCHOR, ids)
        self.assertLessEqual(len(payload["items"]), 5)

    def test_node(self) -> None:
        code, payload = run_json("node", ANCHOR)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["id"], ANCHOR)
        self.assertEqual(payload["type"], "standard")
        self.assertIsInstance(payload["props"], dict)
        self.assertTrue(payload["props"].get("name"))
        self.assertIsInstance(payload["relations"], list)

    def test_stats(self) -> None:
        code, payload = run_json("stats")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["dataset"], "compulsory")
        self.assertGreater(payload["node_counts"]["standard"], 0)
        self.assertGreater(payload["edge_counts"]["CLASSIFIED_AS"], 0)

    def test_sql(self) -> None:
        code, payload = run_json(
            "sql", "SELECT type, COUNT(*) AS c FROM nodes GROUP BY type", "--limit", "3"
        )
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["columns"], ["type", "c"])
        self.assertEqual(len(payload["rows"]), 3)
        self.assertTrue(payload["truncated"])
        for row in payload["rows"]:
            self.assertIsInstance(row[1], int)

    def test_overview_small_limit(self) -> None:
        code, payload = run_json("overview", "--limit", "10")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["mode"], "org-ics")
        self.assertLessEqual(len(payload["edges"]), 10)
        self.assertLessEqual(len(payload["nodes"]), 20)

    def test_neighbors_with_filter(self) -> None:
        code, payload = run_json(
            "neighbors", ANCHOR, "--edge-type", "DRAFTED_BY_PERSON", "--direction", "out",
            "--limit", "3",
        )
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["edge_type"], "DRAFTED_BY_PERSON")
        self.assertEqual(payload["direction"], "out")
        for item in payload["neighbors"]:
            self.assertEqual(item["edge_type"], "DRAFTED_BY_PERSON")


class TestCliExitCodes(unittest.TestCase):
    def test_exit_ok_for_human_output(self) -> None:
        proc = run_cli("stats")
        self.assertEqual(proc.returncode, EXIT_OK)
        self.assertIn("compulsory", proc.stdout)
        self.assertEqual(proc.stderr.strip(), "")

    def test_missing_node_is_data_missing(self) -> None:
        proc = run_cli("node", "std:不存在的标准-9999")
        self.assertEqual(proc.returncode, EXIT_DATA, proc.stderr)
        self.assertIn("std:不存在的标准-9999", proc.stdout + proc.stderr)

    def test_missing_db_is_data_missing(self) -> None:
        proc = run_cli(
            "stats", "--db", str(ROOT / "data" / "__no_such_graph__.sqlite")
        )
        self.assertEqual(proc.returncode, EXIT_DATA, proc.stderr)

    def test_non_select_sql_is_usage_error(self) -> None:
        proc = run_cli("sql", "DELETE FROM nodes")
        self.assertEqual(proc.returncode, EXIT_USAGE, proc.stderr)
        self.assertIn("只允许只读查询", proc.stderr)

    def test_unknown_dataset_or_arg_is_usage_error(self) -> None:
        self.assertEqual(run_cli("stats", "--dataset", "bogus").returncode, EXIT_USAGE)
        self.assertEqual(run_cli("search", "GB", "--type", "spaceship").returncode, EXIT_USAGE)
        self.assertEqual(run_cli().returncode, EXIT_USAGE)

    def test_json_error_payload_on_usage_error(self) -> None:
        code, payload = run_json("sql", "DROP TABLE nodes")
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("error", payload)
        self.assertEqual(payload["dataset"], "compulsory")


if __name__ == "__main__":
    unittest.main(verbosity=2)
