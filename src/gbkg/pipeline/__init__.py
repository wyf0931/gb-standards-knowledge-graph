"""数据侧管线：抓取（fetch）→ 合并去重（bin/build_json.sh）→ 建图 / 导出。

模块
----
``gbkg.pipeline.fetch``         分页抓取（curl_cffi，断点续跑）
``gbkg.pipeline.build_graph``   全量 JSON → SQLite 属性图
``gbkg.pipeline.export_plan``   plan 数据集：CSV + manifest + 核验报告
"""

from __future__ import annotations

__all__ = ["fetch", "build_graph", "export_plan"]
