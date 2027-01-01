# data/ — 数据集产物（不入库，可由脚本重建）

四套数据集**互不混合**，各自一个子目录，目录内文件名保持稳定；`pages/` 是可断点续跑的抓取中间产物。

| 子目录 | 数据集 | 内容 | 生成方式 |
|---|---|---|---|
| `compulsory/` | 强制性 / 现行（默认） | `pages/`、`gb_compulsory_current_all.{json,csv}`、`graph.sqlite` | `src/gbkg/pipeline/fetch.py` → `bin/build_json.sh` → `src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py` |
| `recommended/` | 推荐性 / 现行 | `pages/`、`gb_recommended_current_all.{json,csv}`、`graph.sqlite` | 同上（`--dataset recommended`） |
| `guidance/` | 指导性技术文件 / 现行 | `pages/`、`gb_guidance_current_all.{json,csv}`、`graph.sqlite` | 同上（`--dataset guidance`） |
| `plan/` | 国家标准计划 / 全部状态 | `pages/`、`gb_plan_all.{json,csv}`、`manifest.json` | `src/gbkg/pipeline/fetch.py --dataset plan` → `bin/build_json.sh --dataset plan` → `src/gbkg/pipeline/src/gbkg/pipeline/export_plan.py` |
| `raw/iso/` | 外部参照原始数据 | `iso_deliverables_metadata.{csv,jsonl}` | 一次性外部导出，非本仓库流水线产物 |

## 约定

1. **单一事实源在代码里**：各数据集的路径定义分别位于 `src/gbkg/pipeline/fetch.py` / `src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py` / `src/gbkg/core.py` / `src/gbkg/src/gbkg/mining/queries.py` 的 `DATASETS` 表；新增数据集时四处同步改。
2. **`graph.sqlite` 只读消费**：任何查询（`src/gbkg/serve.py` / `gbkg`（CLI） / `src/gbkg/mcp.py` / `src/gbkg/mining/`）一律 `mode=ro` 打开；重建只经 `src/gbkg/pipeline/src/gbkg/pipeline/build_graph.py`（临时文件 + 原子替换）。
3. **本目录不进 git**（`.gitignore` 仅放行本 README）。文档见 `docs/datasets/`，数据集清单与统计见 `HANDBOOK.md`。

## 重建速查

```bash
uv run gbkg-fetch --dataset compulsory     # 抓取（断点续跑）
./bin/build_json.sh --dataset compulsory           # 分页 JSONL → 全量 JSON
uv run gbkg-graph --dataset compulsory  # 全量 JSON → graph.sqlite
```
