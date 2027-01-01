#!/usr/bin/env python3
"""国家标准知识图谱本地服务：SQLite 图查询 API + 静态网页。

支持三个相互独立的数据集（各自一个 SQLite，不合并）：
  compulsory  : 强制性 / 现行          -> data/compulsory/graph.sqlite
  recommended : 推荐性 / 现行          -> data/recommended/graph.sqlite
  guidance    : 指导性技术文件 / 现行  -> data/guidance/graph.sqlite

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
import sys
import traceback
import urllib.parse
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# 查询实现统一收敛到 kg_core.py（HTTP / CLI / MCP 三套入口共用同一套口径）；
# 本文件只保留 HTTP 层，并重新导出原有的模块级名字以保持对外兼容。
import kg_core
from kg_core import (
    BRIEF_PROP_KEYS,
    DATASETS,
    EDGE_TYPE_LABELS,
    NODE_TYPE_LABELS,
    TYPE_CODES,
    brief_node,
    brief_props,
    node_subtitle,
    parse_json,
    public_node,
    search_items,
    sort_incident_entries,
)

__all__ = [
    "BRIEF_PROP_KEYS",
    "DATASETS",
    "DEFAULT_DATASET",
    "EDGE_TYPE_LABELS",
    "GraphHandler",
    "NODE_TYPE_LABELS",
    "TYPE_CODES",
    "api_datasets",
    "api_expand",
    "api_node",
    "api_overview",
    "api_stats",
    "brief_node",
    "brief_props",
    "db",
    "dataset_available",
    "main",
    "node_subtitle",
    "parse_int",
    "parse_json",
    "public_node",
    "search_items",
    "sort_incident_entries",
]

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
DEFAULT_DATASET = kg_core.DEFAULT_DATASET


def db(dataset: str | None = None):
    """只读连接（转发 kg_core.db）。"""
    return kg_core.db(dataset or DEFAULT_DATASET)


def dataset_available(name: str) -> bool:
    return kg_core.dataset_available(name)


def api_datasets() -> dict:
    """列出所有数据集及其构建情况，供网页顶部切换器使用。"""
    return kg_core.api_datasets(DEFAULT_DATASET)


def api_stats(dataset: str = DEFAULT_DATASET) -> dict:
    return kg_core.api_stats(dataset)


def api_node(node_id: str, dataset: str = DEFAULT_DATASET) -> dict | None:
    return kg_core.api_node(node_id, dataset)


def api_expand(node_id: str, limit: int, dataset: str = DEFAULT_DATASET) -> dict | None:
    return kg_core.api_expand(node_id, limit, dataset)


def api_overview(
    mode: str, min_weight: int, limit: int, dataset: str = DEFAULT_DATASET
) -> dict:
    return kg_core.api_overview(mode, min_weight, limit, dataset)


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
