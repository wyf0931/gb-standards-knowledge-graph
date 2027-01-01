#!/usr/bin/env python3
"""国家标准知识图谱 MCP server（stdio，纯标准库，JSON-RPC 2.0）。

把 `kg_core.py` 的只读图查询能力暴露给任意 MCP 客户端（Claude Desktop / Cursor /
自研 agent），全部工具都只读，绝不写库、不联网。

用法:
    .venv/bin/python mcp_server.py                     # 默认 compulsory 数据集
    .venv/bin/python mcp_server.py --dataset recommended
    .venv/bin/python mcp_server.py --db /abs/graph.sqlite
    .venv/bin/python mcp_server.py --list-tools         # 打印工具 schema（调试用）
    .venv/bin/python mcp_server.py --help

协议: 每行一条 JSON-RPC 2.0 消息（LSP 风格 framing），stdout 只输出协议消息，
所有日志走 stderr。支持 initialize / notifications/initialized / tools/list /
tools/call / ping。若同目录存在 `mining/` 包（数据挖掘扩展），会自动以
`kg_mine_*` 前缀懒加载其工具；不存在时优雅降级、不列出相关工具。
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

import kg_core

SERVER_NAME = "gb-standards-kg"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL = SUPPORTED_PROTOCOLS[0]

INSTRUCTIONS = (
    "国家标准知识图谱（SQLite 属性图，只读）。三套独立数据集：compulsory（强制性 1,971 条标准）、"
    "recommended（推荐性 46,036 条）、guidance（指导性技术文件 943 条）。"
    "节点类型 standard/organization/draft_unit/person/ics；节点 ID 形如 std:GB1002-2024、"
    "org:工业和信息化部、ics:29、unit:<单位名称>、person:<哈希ID>。"
    "边类型 ADMINISTERED_BY(标准→主管部门) / OVERSEEN_BY(标准→归口单位) / DRAFTED_BY_UNIT / "
    "DRAFTED_BY_PERSON / CLASSIFIED_AS(标准→ICS) / ICS_CHILD_OF(ICS 子→父)。"
    "推荐调用顺序：kg_search 找 ID → kg_node 看属性与分组关联 → kg_expand 取子图 → "
    "kg_neighbors / kg_path 做关系推理 → kg_stats / kg_overview 做全局分析 → kg_sql 做自定义分析。"
)


# --------------------------------------------------------------------------- #
# 工具定义
# --------------------------------------------------------------------------- #
def _schema(properties: dict[str, dict], required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


DATA_SET_PROP = {
    "type": "string",
    "enum": list(kg_core.DATASETS),
    "description": "数据集：compulsory(强制性) / recommended(推荐性) / guidance(指导性技术文件)，缺省为服务端 --dataset",
}
LIMIT_PROP = {
    "type": "integer",
    "description": "返回条数上限",
    "minimum": 1,
    "maximum": kg_core.SQL_MAX_ROWS,
}


class Server:
    """MCP stdio server：持有默认数据集与工具表。"""

    def __init__(self, dataset: str = kg_core.DEFAULT_DATASET, db_path: str | None = None):
        self.dataset = dataset
        self.db_path = db_path
        self.mining_error: str | None = None
        self.tools: list[dict] = self._build_tools()

    # -- 参数处理 -------------------------------------------------------- #
    def _dataset(self, args: dict[str, Any]) -> str:
        name = str(args.get("dataset") or self.dataset)
        if name not in kg_core.DATASETS:
            raise kg_core.DatasetError(
                f"未知数据集: {name}（可选：{' / '.join(kg_core.DATASETS)}）"
            )
        return name

    def _db(self, args: dict[str, Any]) -> str | None:
        # 只有请求的就是服务端 --db 绑定的数据集时才覆盖库路径
        override = args.get("dataset")
        if self.db_path and (not override or override == self.dataset):
            return self.db_path
        return None

    # -- 内置工具 -------------------------------------------------------- #
    def _build_tools(self) -> list[dict]:
        tools: list[dict] = [
            {
                "name": "kg_search",
                "title": "搜索节点",
                "description": (
                    "按标准号 / 标准名 / 机构名 / 起草单位 / 起草人 / ICS 名称做子串搜索，返回节点 ID、"
                    "类型、摘要与度数。空 query 表示按类型列出热门节点。"
                ),
                "inputSchema": _schema(
                    {
                        "q": {"type": "string", "description": "关键词；可为空", "default": ""},
                        "type": {
                            "type": "string",
                            "enum": list(kg_core.NODE_TYPE_LABELS),
                            "description": "限定节点类型（可选）",
                        },
                        "limit": {**LIMIT_PROP, "default": 30, "maximum": 100},
                        "dataset": DATA_SET_PROP,
                    }
                ),
                "handler": self.tool_search,
            },
            {
                "name": "kg_node",
                "title": "节点详情",
                "description": (
                    "按 ID 取节点全量属性（JSON）+ 按边类型分组的下游/上游关联（每组最多 24 个邻居）。"
                    "用于查看某标准的发布/实施日期、主管与归口单位、起草单位与起草人、ICS 分类。"
                ),
                "inputSchema": _schema(
                    {"id": {"type": "string", "description": "节点 ID，如 std:GB1002-2024"},
                     "dataset": DATA_SET_PROP},
                    ["id"],
                ),
                "handler": self.tool_node,
            },
            {
                "name": "kg_expand",
                "title": "展开子图",
                "description": (
                    "取以某节点为中心的一跳子图（nodes + edges），按重要度排序并自动补全 ICS 祖先链，"
                    "可直接喂给图可视化或继续做多跳推理。"
                ),
                "inputSchema": _schema(
                    {
                        "id": {"type": "string", "description": "中心节点 ID"},
                        "limit": {**LIMIT_PROP, "default": 160, "maximum": 600},
                        "dataset": DATA_SET_PROP,
                    },
                    ["id"],
                ),
                "handler": self.tool_expand,
            },
            {
                "name": "kg_neighbors",
                "title": "邻居列表",
                "description": "扁平邻居列表，可按边类型与方向（in/out/both）过滤，适合做关系计数与遍历。",
                "inputSchema": _schema(
                    {
                        "id": {"type": "string", "description": "节点 ID"},
                        "edge_type": {
                            "type": "string",
                            "enum": list(kg_core.EDGE_TYPE_LABELS),
                            "description": "限定边类型（可选）",
                        },
                        "direction": {
                            "type": "string",
                            "enum": ["both", "in", "out"],
                            "default": "both",
                            "description": "边方向过滤：both / in / out",
                        },
                        "limit": {**LIMIT_PROP, "default": 80, "maximum": 600},
                        "dataset": DATA_SET_PROP,
                    },
                    ["id"],
                ),
                "handler": self.tool_neighbors,
            },
            {
                "name": "kg_path",
                "title": "最短关联路径",
                "description": (
                    "求两节点间最短路径（无向，按边数，最多 6 跳），返回节点链与边链。"
                    "用于回答「这家机构和这个领域如何关联」「两位起草人通过哪些标准有交集」。"
                ),
                "inputSchema": _schema(
                    {
                        "src": {"type": "string", "description": "起点节点 ID"},
                        "dst": {"type": "string", "description": "终点节点 ID"},
                        "max_hops": {"type": "integer", "default": 4, "minimum": 1, "maximum": 6},
                        "dataset": DATA_SET_PROP,
                    },
                    ["src", "dst"],
                ),
                "handler": self.tool_path,
            },
            {
                "name": "kg_stats",
                "title": "数据集统计",
                "description": (
                    "全局统计：节点/边类型计数、数据质量指标、构建信息，以及热门机构、起草单位、"
                    "起草人、ICS 一级领域 Top8。做任何分析前先用它建立整体画像。"
                ),
                "inputSchema": _schema({"dataset": DATA_SET_PROP}),
                "handler": self.tool_stats,
            },
            {
                "name": "kg_overview",
                "title": "聚合全景图",
                "description": (
                    "聚合网络：mode=org-ics 给出「机构 × ICS 一级领域」权重网络；mode=org 给出"
                    "「机构协作网络」（两机构共同主管/归口同一批标准的数量）。适合做生态格局与协作分析。"
                ),
                "inputSchema": _schema(
                    {
                        "mode": {
                            "type": "string",
                            "enum": ["org-ics", "org"],
                            "default": "org-ics",
                            "description": "聚合模式",
                        },
                        "min_weight": {
                            "type": "integer",
                            "default": 2,
                            "minimum": 1,
                            "maximum": 100,
                            "description": "边权重下限",
                        },
                        "limit": {**LIMIT_PROP, "default": 240, "maximum": 600},
                        "dataset": DATA_SET_PROP,
                    }
                ),
                "handler": self.tool_overview,
            },
            {
                "name": "kg_sql",
                "title": "只读 SQL",
                "description": (
                    "对图库执行只读 SQL（仅 SELECT/WITH，单语句），自动强制外层 LIMIT。"
                    "表结构：nodes(id,type,label,props JSON)、edges(src,dst,type,props JSON)、"
                    "meta(key,value JSON)。props 可用 json_extract 访问。写操作与 PRAGMA 一律拒绝。"
                ),
                "inputSchema": _schema(
                    {
                        "sql": {"type": "string", "description": "单条 SELECT/WITH 语句"},
                        "limit": {**LIMIT_PROP, "default": 100, "maximum": kg_core.SQL_MAX_ROWS},
                        "dataset": DATA_SET_PROP,
                    },
                    ["sql"],
                ),
                "handler": self.tool_sql,
            },
        ]
        tools.extend(self._mining_tools())
        return tools

    # -- 各工具实现 ------------------------------------------------------ #
    def tool_search(self, args: dict[str, Any]) -> dict:
        return kg_core.search(
            dataset=self._dataset(args),
            q=str(args.get("q", "")),
            type=str(args.get("type", "") or ""),
            limit=kg_core.clamp_int(args.get("limit", 30), 1, 100, 30),
            db_path=self._db(args),
        )

    def tool_node(self, args: dict[str, Any]) -> dict:
        result = kg_core.node(
            dataset=self._dataset(args),
            id=str(args.get("id", "")),
            db_path=self._db(args),
        )
        if result is None:
            raise LookupError(f"节点不存在: {args.get('id')}")
        return result

    def tool_expand(self, args: dict[str, Any]) -> dict:
        result = kg_core.expand(
            dataset=self._dataset(args),
            id=str(args.get("id", "")),
            limit=kg_core.clamp_int(args.get("limit", 160), 1, 600, 160),
            db_path=self._db(args),
        )
        if result is None:
            raise LookupError(f"节点不存在: {args.get('id')}")
        return result

    def tool_neighbors(self, args: dict[str, Any]) -> dict:
        result = kg_core.neighbors(
            dataset=self._dataset(args),
            id=str(args.get("id", "")),
            edge_type=str(args.get("edge_type", "") or "") or None,
            direction=str(args.get("direction", "both")),
            limit=kg_core.clamp_int(args.get("limit", 80), 1, 600, 80),
            db_path=self._db(args),
        )
        if result is None:
            raise LookupError(f"节点不存在: {args.get('id')}")
        return result

    def tool_path(self, args: dict[str, Any]) -> dict:
        return kg_core.path(
            dataset=self._dataset(args),
            src=str(args.get("src", "")),
            dst=str(args.get("dst", "")),
            max_hops=kg_core.clamp_int(args.get("max_hops", 4), 1, 6, 4),
            db_path=self._db(args),
        )

    def tool_stats(self, args: dict[str, Any]) -> dict:
        return kg_core.stats(dataset=self._dataset(args), db_path=self._db(args))

    def tool_overview(self, args: dict[str, Any]) -> dict:
        return kg_core.overview(
            dataset=self._dataset(args),
            mode=str(args.get("mode", "org-ics")),
            min_weight=kg_core.clamp_int(args.get("min_weight", 2), 1, 100, 2),
            limit=kg_core.clamp_int(args.get("limit", 240), 10, 600, 240),
            db_path=self._db(args),
        )

    def tool_sql(self, args: dict[str, Any]) -> dict:
        statement = args.get("sql")
        if not isinstance(statement, str) or not statement.strip():
            raise kg_core.QueryError("参数 sql 必须是非空字符串")
        return kg_core.sql(
            dataset=self._dataset(args),
            sql=statement,
            limit=kg_core.clamp_int(args.get("limit", 100), 1, kg_core.SQL_MAX_ROWS, 100),
            db_path=self._db(args),
        )

    # -- mining 可选集成（懒加载，缺失即降级） --------------------------- #
    def _mining_tools(self) -> list[dict]:
        module = load_mining()
        if module is None:
            self._log("mining 包不可用：仅提供 8 个内置只读工具")
            return []
        specs: list[dict] = []
        for spec in discover_mining_specs(module):
            handler = spec["handler"]

            def make_wrapper(fn: Callable[..., Any], name: str) -> Callable[[dict], Any]:
                def wrapper(args: dict[str, Any]) -> Any:
                    return call_mining(fn, name, args, self._dataset(args), self._db(args))

                return wrapper

            specs.append(
                {
                    "name": spec["name"],
                    "title": spec.get("title") or spec["name"],
                    "description": spec.get("description") or f"数据挖掘工具 {spec['name']}（来自 mining 包）",
                    "inputSchema": spec.get("inputSchema")
                    or schema_from_callable(handler, dataset_enum=list(kg_core.DATASETS)),
                    "handler": make_wrapper(handler, spec["name"]),
                    "_mining": True,
                }
            )
        self._log(f"mining 包已加载，暴露 {len(specs)} 个 kg_mine_* 工具")
        return specs

    def _log(self, message: str) -> None:
        sys.stderr.write(f"[{SERVER_NAME}] {message}\n")
        sys.stderr.flush()

    # -- tools/list & tools/call ----------------------------------------- #
    def list_tools(self) -> list[dict]:
        return [
            {key: tool[key] for key in ("name", "title", "description", "inputSchema")}
            for tool in self.tools
        ]

    def call_tool(self, name: str, arguments: dict[str, Any] | None) -> dict:
        tool = next((item for item in self.tools if item["name"] == name), None)
        if tool is None:
            raise KeyError(name)
        args = arguments or {}
        if not isinstance(args, dict):
            raise kg_core.QueryError("arguments 必须是对象")
        return tool["handler"](args)


# --------------------------------------------------------------------------- #
# mining 包发现（签名未定，因此用防御式探测）
# --------------------------------------------------------------------------- #
def load_mining() -> Any | None:
    """若存在 mining/ 包则导入；任何异常都视为「不可用」并记录到 stderr。"""
    try:
        import mining  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        return None
    except Exception:  # noqa: BLE001 - 第三方包导入失败不应拖垮 MCP server
        sys.stderr.write("[gb-standards-kg] mining 包导入失败:\n" + traceback.format_exc())
        return None
    return mining


def _to_tool_name(raw: str) -> str:
    base = raw[5:] if raw.startswith("mine_") else raw
    base = base.strip("_") or "tool"
    return f"kg_mine_{base}"


def discover_mining_specs(module: Any) -> list[dict]:
    """从 mining 包中提取工具：优先 mcp_tools()/MCP_TOOLS/TOOLS，其次 mine_* 函数。"""
    specs: list[dict] = []
    seen: set[str] = set()

    def add(name: str, handler: Callable[..., Any], description: str | None = None) -> None:
        tool_name = _to_tool_name(name)
        if tool_name in seen or not callable(handler):
            return
        seen.add(tool_name)
        specs.append(
            {
                "name": tool_name,
                "handler": handler,
                "description": description,
                "title": name.replace("_", " ").strip().title() or tool_name,
            }
        )

    candidates: Any = None
    factory = getattr(module, "mcp_tools", None)
    if callable(factory):
        try:
            candidates = factory()
        except Exception:  # noqa: BLE001
            sys.stderr.write("[gb-standards-kg] mining.mcp_tools() 调用失败:\n" + traceback.format_exc())
            candidates = None
    if candidates is None:
        for attr in ("MCP_TOOLS", "TOOLS", "MINING_TOOLS"):
            if hasattr(module, attr):
                candidates = getattr(module, attr)
                break

    if isinstance(candidates, dict):
        for name, item in candidates.items():
            if isinstance(item, dict) and "handler" in item:
                add(str(item.get("name", name)), item["handler"], item.get("description"))
            elif callable(item):
                add(str(name), item)
    elif isinstance(candidates, (list, tuple)):
        for item in candidates:
            if isinstance(item, dict) and "handler" in item:
                add(str(item.get("name") or item.get("handler")), item["handler"], item.get("description"))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                add(str(item[0]), item[1], item[2] if len(item) > 2 else None)
            elif callable(item):
                add(getattr(item, "__name__", str(item)), item)

    if not specs:
        for attr in dir(module):
            if not attr.startswith("mine_"):
                continue
            handler = getattr(module, attr)
            if callable(handler):
                add(attr, handler, inspect.getdoc(handler))
    return specs


_PY_TYPE_MAP = {
    "int": "integer",
    "float": "number",
    "bool": "boolean",
    "str": "string",
    "list": "array",
    "tuple": "array",
    "dict": "object",
}


def schema_from_callable(
    fn: Callable[..., Any], dataset_enum: list[str] | None = None
) -> dict:
    """依据函数签名生成宽松的 JSON Schema；签名不确定时也保证可用。"""
    properties: dict[str, dict] = {}
    required: list[str] = []
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return {"type": "object", "properties": {}, "required": [], "additionalProperties": True}

    for name, param in sig.parameters.items():
        if name in ("self", "cls") or param.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            continue
        annotation = getattr(param.annotation, "__name__", None)
        prop: dict[str, Any] = {"description": f"参数 {name}"}
        if name == "dataset" and dataset_enum:
            prop["type"] = "string"
            prop["enum"] = dataset_enum
            prop["description"] = "数据集（可选，缺省用服务端默认）"
        else:
            prop["type"] = _PY_TYPE_MAP.get(str(annotation), "string")
        if param.default is inspect.Parameter.empty:
            if name != "dataset":
                required.append(name)
        elif isinstance(param.default, (int, float, str, bool)) or param.default is None:
            prop["default"] = param.default
        properties[name] = prop
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": True,
    }


def call_mining(
    fn: Callable[..., Any],
    tool_name: str,
    args: dict[str, Any],
    dataset: str,
    db_path: str | None,
) -> Any:
    """按签名过滤参数后调用 mining 工具，兼容 dataset/db_path 可选注入。"""
    try:
        sig = inspect.signature(fn)
        params = sig.parameters
        accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        params, accepts_kwargs = {}, True

    kwargs = {k: v for k, v in args.items() if k not in ("dataset", "db_path")}
    if accepts_kwargs:
        if "dataset" in params or accepts_kwargs:
            kwargs.setdefault("dataset", dataset)
        if db_path:
            kwargs.setdefault("db_path", db_path)
    else:
        if "dataset" in params:
            kwargs["dataset"] = dataset
        if "db_path" in params and db_path:
            kwargs["db_path"] = db_path
        unexpected = set(kwargs) - set(params)
        if unexpected:
            raise kg_core.QueryError(
                f"{tool_name} 不接受参数: {', '.join(sorted(unexpected))}"
            )
    return fn(**kwargs)


# --------------------------------------------------------------------------- #
# JSON-RPC 2.0 / MCP 协议实现
# --------------------------------------------------------------------------- #
class InvalidParams(Exception):
    """请求参数非法（映射为 JSON-RPC -32602）。"""


def rpc_error(msg_id: Any, code: int, message: str, data: Any = None) -> dict:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": error}


def rpc_result(msg_id: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def text_content(payload: Any) -> dict:
    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    return {"type": "text", "text": text}


def handle_message(server: Server, message: Any) -> dict | list[dict] | None:
    """处理一条 JSON-RPC 消息；通知（无 id）返回 None。"""
    if isinstance(message, list):
        # MCP stdio 是「一行一条消息」，batch 不支持：明确报错而不是静默丢弃
        return rpc_error(None, -32600, "不支持批量请求（每行必须是单条 JSON-RPC 消息）")
    if not isinstance(message, dict):
        return rpc_error(None, -32600, "Invalid Request: 消息必须是 JSON 对象")

    method = message.get("method")
    msg_id = message.get("id")
    is_notification = "id" not in message
    if not isinstance(method, str):
        return None if is_notification else rpc_error(msg_id, -32600, "Invalid Request: 缺少 method")

    if method == "notifications/initialized" or (is_notification and method.startswith("notifications/")):
        return None

    try:
        if method == "initialize":
            return rpc_result(msg_id, server_initialize(server, message.get("params") or {}))
        if method == "ping":
            return rpc_result(msg_id, {})
        if method == "tools/list":
            return rpc_result(msg_id, {"tools": server.list_tools()})
        if method == "tools/call":
            return rpc_result(msg_id, server_tools_call(server, message.get("params") or {}))
        if method == "shutdown":
            return rpc_result(msg_id, {})
        return rpc_error(msg_id, -32601, f"Method not found: {method}")
    except InvalidParams as exc:
        return rpc_error(msg_id, -32602, str(exc))
    except Exception as exc:  # noqa: BLE001 - 任何异常都必须转成 JSON-RPC 错误
        sys.stderr.write(f"[{SERVER_NAME}] {method} 异常:\n" + traceback.format_exc())
        return rpc_error(msg_id, -32603, f"Internal error: {exc}")


def server_initialize(server: Server, params: dict[str, Any]) -> dict:
    requested = str(params.get("protocolVersion") or "")
    protocol = requested if requested in SUPPORTED_PROTOCOLS else LATEST_PROTOCOL
    return {
        "protocolVersion": protocol,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {
            "name": SERVER_NAME,
            "version": SERVER_VERSION,
            "title": "国家标准知识图谱（只读）",
        },
        "instructions": INSTRUCTIONS,
    }


def server_tools_call(server: Server, params: dict[str, Any]) -> dict:
    name = params.get("name")
    if not isinstance(name, str) or not name:
        raise InvalidParams("tools/call 缺少 name")
    arguments = params.get("arguments") or {}
    try:
        result = server.call_tool(name, arguments)
    except KeyError:
        known = ", ".join(tool["name"] for tool in server.tools)
        raise InvalidParams(f"Unknown tool: {name}（可用：{known}）") from None
    except (kg_core.DatasetError, kg_core.QueryError, LookupError) as exc:
        return {
            "content": [text_content({"error": str(exc), "tool": name})],
            "isError": True,
        }
    except Exception as exc:  # noqa: BLE001 - 工具内部异常同样以 isError 返回
        sys.stderr.write(f"[{SERVER_NAME}] 工具 {name} 异常:\n" + traceback.format_exc())
        return {
            "content": [text_content({"error": f"{type(exc).__name__}: {exc}", "tool": name})],
            "isError": True,
        }
    payload: dict[str, Any] = {
        "content": [text_content(result)],
        "isError": False,
    }
    if isinstance(result, (dict, list)):
        payload["structuredContent"] = result
    return payload


def serve(server: Server, stdin: Any = None, stdout: Any = None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            write_message(stdout, rpc_error(None, -32700, f"Parse error: {exc}"))
            continue
        reply = handle_message(server, message)
        if reply is None:
            continue
        write_message(stdout, reply)
    return 0


def write_message(stdout: Any, payload: Any) -> None:
    stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    stdout.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mcp_server.py",
        description=(
            "国家标准知识图谱 MCP server（stdio / JSON-RPC 2.0，纯标准库）。"
            "每个客户端请求一行 JSON；stdout 只输出协议消息，日志走 stderr。"
        ),
        epilog=(
            "示例：\n"
            "  .venv/bin/python mcp_server.py --dataset recommended\n"
            "  .venv/bin/python mcp_server.py --list-tools\n"
            "MCP 客户端配置（Claude Desktop / Cursor）：\n"
            '  {"mcpServers": {"gb-standards-kg": {"command": "/abs/.venv/bin/python",'
            ' "args": ["/abs/mcp_server.py", "--dataset", "compulsory"]}}}'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--dataset",
        choices=sorted(kg_core.DATASETS),
        default=kg_core.DEFAULT_DATASET,
        help="默认数据集：compulsory / recommended / guidance（默认 compulsory，工具入参可覆盖）",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="覆盖默认数据集的 SQLite 路径（只读打开），用于指向自建/导出的图库",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="打印全部工具 schema（JSON）后退出，便于调试与客户端自检",
    )
    parser.add_argument("--version", action="version", version=f"{SERVER_NAME} {SERVER_VERSION}")
    args = parser.parse_args(argv)

    if args.db and not Path(args.db).expanduser().exists():
        print(f"错误：--db 指向的数据库不存在: {args.db}", file=sys.stderr)
        return 3
    if not args.db:
        available = kg_core.available_datasets()
        if not available:
            print(
                "错误：找不到任何图数据库，请先运行 .venv/bin/python build_graph.py --dataset all",
                file=sys.stderr,
            )
            return 3
        if args.dataset not in available:
            print(
                f"警告：数据集 {args.dataset} 未构建，回退到 {available[0]}",
                file=sys.stderr,
            )
            args.dataset = available[0]

    server = Server(dataset=args.dataset, db_path=args.db)
    if args.list_tools:
        json.dump(
            {"server": SERVER_NAME, "version": SERVER_VERSION, "dataset": args.dataset,
             "tools": server.list_tools()},
            sys.stdout,
            ensure_ascii=False,
            indent=2,
        )
        sys.stdout.write("\n")
        return 0

    sys.stderr.write(
        f"[{SERVER_NAME}] MCP stdio server 就绪：dataset={args.dataset} "
        f"db={args.db or kg_core.DATASETS[args.dataset]['db']} tools={len(server.tools)}\n"
    )
    sys.stderr.flush()
    try:
        return serve(server)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
