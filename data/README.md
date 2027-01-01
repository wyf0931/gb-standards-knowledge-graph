# data/ — 数据集产物（不入库，可由脚本重建）

四套数据集**互不混合**，各自一个子目录，目录内文件名保持稳定；`pages/` 是可断点续跑的抓取中间产物。

| 子目录 | 数据集 | 内容 | 生成方式 |
|---|---|---|---|
| `compulsory/` | 强制性 / 现行（默认） | `pages/`、`gb_compulsory_current_all.{json,csv}`、`graph.sqlite` | `fetch_gb.py` → `bin/build_json.sh` → `build_graph.py` |
| `recommended/` | 推荐性 / 现行 | `pages/`、`gb_recommended_current_all.{json,csv}`、`graph.sqlite` | 同上（`--dataset recommended`） |
| `guidance/` | 指导性技术文件 / 现行 | `pages/`、`gb_guidance_current_all.{json,csv}`、`graph.sqlite` | 同上（`--dataset guidance`） |
| `plan/` | 国家标准计划 / 全部状态 | `pages/`、`gb_plan_all.{json,csv}`、`manifest.json` | `fetch_gb.py --dataset plan` → `bin/build_json.sh --dataset plan` → `export_plan.py` |
| `raw/iso/` | 外部参照原始数据 | `iso_deliverables_metadata.{csv,jsonl}` | 一次性外部导出，非本仓库流水线产物 |

## 约定

1. **单一事实源在代码里**：各数据集的路径定义分别位于 `fetch_gb.py` / `build_graph.py` / `kg_core.py` / `mining/queries.py` 的 `DATASETS` 表；新增数据集时四处同步改。
2. **`graph.sqlite` 只读消费**：任何查询（`serve.py` / `kg_cli.py` / `mcp_server.py` / `mining/`）一律 `mode=ro` 打开；重建只经 `build_graph.py`（临时文件 + 原子替换）。
3. **本目录不进 git**（`.gitignore` 仅放行本 README）。文档见 `docs/datasets/`，数据集清单与统计见 `HANDBOOK.md`。

## 重建速查

```bash
uv run python fetch_gb.py --dataset compulsory     # 抓取（断点续跑）
./bin/build_json.sh --dataset compulsory           # 分页 JSONL → 全量 JSON
uv run python build_graph.py --dataset compulsory  # 全量 JSON → graph.sqlite
```
