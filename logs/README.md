# logs/ — 运行日志（不入库，可由脚本重跑重建）

按**产生者**分目录，一个数据集一套抓取日志，互不覆盖：

| 子目录 | 产生者 | 内容 |
|---|---|---|
| `compulsory/` | `src/gbkg/pipeline/fetch.py --dataset compulsory` | `fetch.log`、`failed_pages.json` |
| `recommended/` | `src/gbkg/pipeline/fetch.py --dataset recommended` | `fetch.log`、`failed_pages.json`、`fetch_errors.jsonl` |
| `guidance/` | `src/gbkg/pipeline/fetch.py --dataset guidance` | `fetch.log`、`failed_pages.json` |
| `plan/` | `src/gbkg/pipeline/fetch.py --dataset plan` | `fetch.log`、`failed_pages.json`、`run_stdout.log` |
| `qa/` | QA 核验脚本（对比度审计、运行时探针、单测日志） | `contrast*.json`、`runtime*.log`、`unittest*.log`、`qa-v2*/` |
| `src/gbkg/mining/` | `mining.report` 定时复跑（示例路径） | `report.log`（按需创建） |

根目录另有 `serve.log`：`bin/ops.sh start` 启动的 `src/gbkg/serve.py` 输出（追加写入）。

## 约定

1. **可丢弃**：日志只用于排障与审计留痕，不作为任何结论的唯一证据；`logs/qa/` 的关键证据另存于 `docs/audit/`。
2. **重试失败页**：`src/gbkg/pipeline/fetch.py --only-failed` 只读 `logs/<dataset>/failed_pages.json`。
3. **本目录不进 git**（`.gitignore` 仅放行本 README）。
