"""项目路径解析（包内唯一事实源）。

约定：仓库采用 `src/` 布局，代码在 `src/gbkg/`，产物在仓库根下
（`data/`、`logs/`、`analysis/`、`docs/`、`web/`）。

根目录解析顺序：
1. 环境变量 ``GBKG_ROOT``（显式覆盖，适用于已安装到别处或数据在外部磁盘）；
2. 源码树（可编辑安装）：``src/gbkg/paths.py`` 的上两级；
3. 兜底：当前工作目录（若其中存在 ``data/`` 或 ``pyproject.toml``）。

所有路径只读使用，本模块不创建目录。
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = [
    "PROJECT_ROOT",
    "DATA_DIR",
    "LOGS_DIR",
    "DOCS_DIR",
    "ANALYSIS_DIR",
    "WEB_DIR",
]


def _resolve_project_root() -> Path:
    env = os.environ.get("GBKG_ROOT", "").strip()
    if env:
        return Path(env).expanduser().resolve()

    # 源码树：<root>/src/gbkg/paths.py
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "pyproject.toml").is_file() or (candidate / "data").is_dir():
        return candidate

    cwd = Path.cwd()
    if (cwd / "data").is_dir() or (cwd / "pyproject.toml").is_file():
        return cwd

    return candidate


PROJECT_ROOT = _resolve_project_root()
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
DOCS_DIR = PROJECT_ROOT / "docs"
ANALYSIS_DIR = PROJECT_ROOT / "analysis"
WEB_DIR = PROJECT_ROOT / "web"
