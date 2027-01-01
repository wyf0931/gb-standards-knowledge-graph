"""国家标准知识图谱 · 数据挖掘与商业价值分析包。

本包只做**只读分析**：不修改 `data/*/graph.sqlite`，不联网，不依赖第三方库。

导入即安全：``import gbkg.mining`` 不打开数据库、不执行查询、无副作用。
真正连库发生在调用具体函数时（每个函数内部自行建立 ``mode=ro`` 连接）。

公开入口
--------
分析查询（均返回 JSON 可序列化的 dict，带 ``dataset`` 字段与 ``query_timings``）::

    from gbkg.mining import queries
    queries.ics_coverage("compulsory")        # ICS 领域强制性/推荐性覆盖错配
    queries.org_collaboration("compulsory")   # 机构共同主管/归口网络
    queries.draft_unit_hotspots("compulsory") # 起草单位集中度（HHI/CR-n）
    queries.person_network("compulsory")      # 高产/跨机构/跨领域起草人
    queries.orphans_and_quality("compulsory") # 孤儿标准与字段缺失
    queries.revision_watch("compulsory")      # 超龄标准修订预警
    queries.value_opportunities("compulsory") # 商业价值机会打分表
    queries.dataset_inventory("compulsory")   # 数据资产盘点
    queries.cross_dataset_overview()          # 三库横向盘点与口径校验
    queries.analyse_dataset("compulsory")     # 一次跑完全部（带缓存）

报告 CLI::

    python -m gbkg.mining.report --dataset all --out docs/BUSINESS_INSIGHTS.md --json

其他协作者（``gbkg.core`` / ``gbkg.mcp`` / ``gbkg.cli``）请通过本模块的
公开函数懒加载调用，不要依赖内部以下划线开头的实现。
"""

from __future__ import annotations

from . import queries
from .queries import (
    ANALYSES,
    DATASETS,
    DATASET_ORDER,
    analyse_dataset,
    clear_cache,
    cross_dataset_overview,
    dataset_inventory,
    dataset_label,
    dataset_path,
    draft_unit_hotspots,
    ics_coverage,
    org_collaboration,
    orphans_and_quality,
    person_network,
    revision_watch,
    value_opportunities,
)

__version__ = "1.0.0"

__all__ = [
    "queries",
    "ANALYSES",
    "DATASETS",
    "DATASET_ORDER",
    "analyse_dataset",
    "clear_cache",
    "cross_dataset_overview",
    "dataset_inventory",
    "dataset_label",
    "dataset_path",
    "draft_unit_hotspots",
    "ics_coverage",
    "org_collaboration",
    "orphans_and_quality",
    "person_network",
    "revision_watch",
    "value_opportunities",
    "__version__",
]
