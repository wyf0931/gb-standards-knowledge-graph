"""国家标准知识图谱（GB Standards Knowledge Graph）。

包结构
------
``gbkg.paths``           项目根与产物目录解析
``gbkg.core``            只读 SQLite 图查询核心（HTTP / CLI / MCP 共用 SSOT）
``gbkg.serve``           本地 HTTP 服务 + 静态网页
``gbkg.cli``             查询命令行（9 子命令）
``gbkg.mcp``             MCP stdio server（8 工具）
``gbkg.pipeline``        数据侧：抓取 / 合并 / 建图 / 计划数据集后处理
``gbkg.mining``          只读数据挖掘与商业价值报告

入口（安装后）::

    gbkg stats --dataset compulsory      # 查询 CLI
    gbkg-serve --dataset compulsory      # 网页 + API
    gbkg-mcp                             # MCP server
    gbkg-fetch --dataset guidance        # 抓取
    gbkg-graph --dataset all             # 建图
    gbkg-export-plan                     # plan 数据集导出
    gbkg-report --dataset all --json     # 挖掘报告
"""

from __future__ import annotations

__version__ = "0.2.0"

__all__ = ["__version__"]
