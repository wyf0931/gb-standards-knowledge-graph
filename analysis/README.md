# analysis/ — 数据挖掘原始结果（可由 `mining.report` 重跑重建）

`mining/report.py` 的机器可读产物，供下游 BI / 告警做 diff；人读报告在 `docs/BUSINESS_INSIGHTS.md`。

| 文件 | 说明 |
|---|---|
| `all.json` | 三库汇总 + 横向对比 |
| `compulsory.json` / `recommended.json` / `guidance.json` | 单库全部分析函数的结构化结果 + 每条 SQL 耗时 |

## 重跑

```bash
uv run python -m mining.report --dataset all --out docs/BUSINESS_INSIGHTS.md --json
# 只要 JSON：
uv run python -m mining.report --dataset all --json-only --out-dir analysis
```

`*.json` 不入库（`.gitignore`），本 README 入库。
