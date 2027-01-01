#!/usr/bin/env python3
"""`mcp_server.py` 的真实协议往返测试（纯标准库 unittest）。

用 `subprocess.Popen` 起真实 stdio server，按 LSP 风格逐行收发 JSON-RPC 2.0：
``initialize`` → ``notifications/initialized`` → ``tools/list`` → ``tools/call`` 成功/失败。
**不是**函数直调：断言的是客户端视角可见的线上契约。

    uv run python -m unittest tests.test_mcp_server -v
"""

from __future__ import annotations

import json
import os
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "mcp_server.py"

SERVER_NAME = "gb-standards-kg"
BUILTIN_TOOLS = {
    "kg_search",
    "kg_node",
    "kg_expand",
    "kg_neighbors",
    "kg_path",
    "kg_stats",
    "kg_overview",
    "kg_sql",
}
ANCHOR = "std:GB1002-2024"
READ_TIMEOUT = 20.0


def _open_stderr_log():
    """server 的 stderr 落临时文件：断言失败时可回读诊断，且不会阻塞管道。"""
    return tempfile.TemporaryFile()


class StdioMCPClient:
    """极简 MCP stdio 客户端：一行一条 JSON-RPC 消息，自管读缓冲 + 超时。"""

    def __init__(self, *server_args: str) -> None:
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        self._stderr = _open_stderr_log()
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER), *server_args],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr,
            env=env,
        )
        self._buf = b""
        self._next_id = 0
        stdout = self.proc.stdout
        assert stdout is not None, "stdout 管道创建失败"
        self._fd = stdout.fileno()

    # -- 底层收发 -------------------------------------------------------- #
    def _readline(self, timeout: float = READ_TIMEOUT) -> bytes:
        while b"\n" not in self._buf:
            ready, _, _ = select.select([self._fd], [], [], timeout)
            if not ready:
                raise AssertionError(
                    "等待 MCP 响应超时（server 可能已崩溃）：" + self.stderr_text()
                )
            chunk = os.read(self._fd, 65536)
            if not chunk:
                raise AssertionError(
                    "MCP server 关闭了 stdout（提前退出）：" + self.stderr_text()
                )
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        return line

    def send_raw(self, text: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(text.encode("utf-8") + b"\n")
        self.proc.stdin.flush()

    def send(self, payload: Any) -> None:
        self.send_raw(json.dumps(payload, ensure_ascii=False))

    def read_message(self, timeout: float = READ_TIMEOUT) -> dict[str, Any]:
        line = self._readline(timeout)
        try:
            return json.loads(line.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise AssertionError(f"stdout 出现非协议行: {line!r}") from exc

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        msg_id = self._next_id
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        reply = self.read_message()
        assert reply.get("jsonrpc") == "2.0"
        assert reply.get("id") == msg_id, f"响应 id 不匹配: {reply}"
        return reply

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments})

    # -- 诊断 / 清理 ----------------------------------------------------- #
    def stderr_text(self) -> str:
        try:
            self._stderr.seek(0)
            return self._stderr.read().decode("utf-8", "replace")[-2000:]
        except (OSError, ValueError):
            return "<stderr 不可读>"

    def close(self) -> None:
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except (subprocess.TimeoutExpired, OSError):
            self.proc.kill()
        finally:
            for stream in (self.proc.stdout, self.proc.stderr):
                if stream and not stream.closed:
                    stream.close()
            self._stderr.close()


class MCPServerTestCase(unittest.TestCase):
    """共享一个已完成握手的 server 进程（启动成本 ~0.2s）。"""

    client: StdioMCPClient

    @classmethod
    def setUpClass(cls) -> None:
        cls.client = StdioMCPClient("--dataset", "compulsory")
        reply = cls.client.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "unittest", "version": "0"},
            },
        )
        if "result" not in reply:  # 握手失败时尽早给出可读信息
            raise AssertionError(f"initialize 失败: {reply} / {cls.client.stderr_text()}")
        cls.init_result = reply["result"]
        # 通知无 id、无响应；随后用 ping 作为栅栏确认握手消息已消费完
        cls.client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        cls.ping = cls.client.request("ping")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.close()


class TestHandshake(MCPServerTestCase):
    def test_initialize_result_contract(self) -> None:
        result = self.init_result
        self.assertEqual(result["protocolVersion"], "2024-11-05")
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["serverInfo"]["name"], SERVER_NAME)
        self.assertTrue(result["serverInfo"]["version"])
        self.assertTrue(result["instructions"].strip())

    def test_ping_returns_empty_result(self) -> None:
        self.assertEqual(self.ping, {"jsonrpc": "2.0", "id": 2, "result": {}})


class TestToolsList(MCPServerTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.tools = cls.client.request("tools/list")["result"]["tools"]

    def test_tool_count_and_names(self) -> None:
        names = [tool["name"] for tool in self.tools]
        self.assertGreaterEqual(len(names), len(BUILTIN_TOOLS))
        self.assertEqual(len(names), len(set(names)), f"工具名重复: {names}")
        self.assertTrue(
            BUILTIN_TOOLS.issubset(set(names)), f"缺少内置工具: {BUILTIN_TOOLS - set(names)}"
        )
        for name in names:
            self.assertTrue(
                name.startswith("kg_"), f"工具名应以 kg_ 开头（含挖掘扩展）: {name}"
            )

    def test_every_tool_has_valid_input_schema(self) -> None:
        for tool in self.tools:
            with self.subTest(tool=tool["name"]):
                self.assertTrue(tool["name"])
                self.assertTrue(tool["title"])
                self.assertTrue(tool["description"].strip())
                schema = tool["inputSchema"]
                self.assertEqual(schema["type"], "object")
                self.assertIsInstance(schema["properties"], dict)
                self.assertIsInstance(schema["required"], list)
                self.assertFalse(schema["additionalProperties"])
                for prop in schema["properties"].values():
                    self.assertIn("type", prop)
                    self.assertIn(prop["type"], ("string", "integer", "number", "boolean", "array", "object"))
                for required in schema["required"]:
                    self.assertIn(required, schema["properties"])

    def test_kg_search_schema(self) -> None:
        schema = next(tool for tool in self.tools if tool["name"] == "kg_search")["inputSchema"]
        self.assertEqual(set(schema["properties"]) , {"q", "type", "limit", "dataset"})
        self.assertEqual(schema["required"], [])
        self.assertEqual(schema["properties"]["type"]["enum"], [
            "standard", "organization", "draft_unit", "person", "ics",
        ])
        limit = schema["properties"]["limit"]
        self.assertEqual(limit["type"], "integer")
        self.assertLessEqual(limit["maximum"], 100)
        self.assertEqual(schema["properties"]["dataset"]["enum"], [
            "compulsory", "recommended", "guidance",
        ])

    def test_kg_node_requires_id(self) -> None:
        schema = next(tool for tool in self.tools if tool["name"] == "kg_node")["inputSchema"]
        self.assertEqual(schema["required"], ["id"])
        self.assertEqual(schema["properties"]["id"]["type"], "string")


class TestToolsCall(MCPServerTestCase):
    def test_call_search_success(self) -> None:
        reply = self.client.call_tool("kg_search", {"q": "GB1002", "limit": 3})
        result = reply["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(result["content"][0]["type"], "text")
        structured = result["structuredContent"]
        self.assertEqual(structured["dataset"], "compulsory")
        self.assertEqual(structured["query"], "GB1002")
        self.assertTrue(structured["items"])
        self.assertLessEqual(len(structured["items"]), 3)
        self.assertIn(ANCHOR, [item["id"] for item in structured["items"]])
        # 文本块是该结构体的 JSON 序列化（客户端可直接 parse）
        self.assertEqual(json.loads(result["content"][0]["text"]), structured)

    def test_call_stats_success(self) -> None:
        result = self.client.call_tool("kg_stats", {})["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(result["structuredContent"]["dataset"], "compulsory")
        self.assertGreater(result["structuredContent"]["node_counts"]["standard"], 0)

    def test_call_sql_small_limit(self) -> None:
        result = self.client.call_tool(
            "kg_sql", {"sql": "SELECT COUNT(*) AS c FROM nodes", "limit": 1}
        )["result"]
        self.assertFalse(result["isError"])
        structured = result["structuredContent"]
        self.assertEqual(structured["columns"], ["c"])
        self.assertGreater(structured["rows"][0][0], 0)

    def test_call_with_invalid_arguments_returns_iserror(self) -> None:
        cases = {
            "sql 写操作": ("kg_sql", {"sql": "DELETE FROM nodes"}),
            "sql 多语句": ("kg_sql", {"sql": "SELECT 1; DROP TABLE nodes"}),
            "sql 空语句": ("kg_sql", {"sql": "   "}),
            "未知数据集": ("kg_stats", {"dataset": "bogus"}),
            "未知节点类型": ("kg_search", {"q": "GB", "type": "spaceship"}),
            "未知方向": ("kg_neighbors", {"id": ANCHOR, "direction": "up"}),
        }
        for label, (tool, args) in cases.items():
            with self.subTest(case=label):
                result = self.client.call_tool(tool, args)["result"]
                self.assertTrue(result["isError"], f"{label} 应返回 isError=True")
                payload = json.loads(result["content"][0]["text"])
                self.assertIn("error", payload)
                self.assertEqual(payload["tool"], tool)
                self.assertNotIn("structuredContent", result)

    def test_call_unknown_tool_is_rpc_error(self) -> None:
        reply = self.client.call_tool("kg_nope", {})
        self.assertNotIn("result", reply)
        self.assertEqual(reply["error"]["code"], -32602)
        self.assertIn("Unknown tool", reply["error"]["message"])

    def test_call_missing_name_is_rpc_error(self) -> None:
        reply = self.client.request("tools/call", {"arguments": {}})
        self.assertEqual(reply["error"]["code"], -32602)

    def test_session_survives_errors(self) -> None:
        # 错误不应污染连接：连续 3 次调用后仍能正常应答
        for _ in range(3):
            self.assertTrue(self.client.call_tool("kg_sql", {"sql": "DROP TABLE nodes"})["result"]["isError"])
        ok = self.client.call_tool("kg_search", {"q": "GB", "limit": 1})["result"]
        self.assertFalse(ok["isError"])
        self.assertEqual(len(ok["structuredContent"]["items"]), 1)

    def test_readonly_db_not_mutated(self) -> None:
        before = self.client.call_tool(
            "kg_sql", {"sql": "SELECT COUNT(*) AS c FROM nodes", "limit": 1}
        )["result"]["structuredContent"]["rows"][0][0]
        self.client.call_tool("kg_sql", {"sql": "DELETE FROM nodes"})
        after = self.client.call_tool(
            "kg_sql", {"sql": "SELECT COUNT(*) AS c FROM nodes", "limit": 1}
        )["result"]["structuredContent"]["rows"][0][0]
        self.assertEqual(before, after)


class TestProtocolErrors(MCPServerTestCase):
    def test_unknown_method(self) -> None:
        reply = self.client.request("resources/list", {})
        self.assertEqual(reply["error"]["code"], -32601)

    def test_parse_error_line(self) -> None:
        self.client.send_raw("{not json")
        reply = self.client.read_message()
        self.assertEqual(reply["error"]["code"], -32700)
        self.assertIsNone(reply["id"])
        # 连接仍可用
        self.assertIn("result", self.client.request("ping"))

    def test_batch_request_rejected(self) -> None:
        self.client.send([{"jsonrpc": "2.0", "id": 99, "method": "ping"}])
        reply = self.client.read_message()
        self.assertEqual(reply["error"]["code"], -32600)


class TestListToolsFlag(unittest.TestCase):
    """`--list-tools` 调试入口：JSON 可解析且与协议侧一致。"""

    def test_list_tools_cli(self) -> None:
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        proc = subprocess.run(
            [sys.executable, str(SERVER), "--list-tools"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["server"], SERVER_NAME)
        names = [tool["name"] for tool in payload["tools"]]
        self.assertGreaterEqual(len(names), len(BUILTIN_TOOLS))
        self.assertTrue(BUILTIN_TOOLS.issubset(set(names)))
        for tool in payload["tools"]:
            self.assertEqual(tool["inputSchema"]["type"], "object")


if __name__ == "__main__":
    unittest.main(verbosity=2)
