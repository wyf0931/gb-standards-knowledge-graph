# data/plan — 国家标准计划（全量，独立数据集）

> 本项目第 **4** 套数据集，与 `compulsory`（强制性/现行）、`recommended`（推荐性/现行）、`guidance`（指导性技术文件/现行）
> **完全独立存放，不与任何既有数据集合并**。目录、日志、全量 JSON / CSV 各自一套，互不覆盖。
>
> 本文与 `plan-qa.md` 是**文档**（入库），落在 `docs/datasets/`；
> 对应产物在 `data/plan/`，抓取日志在 `logs/plan/`（均不入库）。

## 1. 这份数据是什么

全国标准信息公共服务平台「国家标准计划」页签（`tid=1`，服务端表格列配置 `columnsGBPLAN`）的**全量计划条目**，
不带标准性质过滤、不带状态过滤，即平台的默认全量视图。

来源接口（GET，`sortOrder=asc`，服务端分页）：

```
https://std.samr.gov.cn/gb/search/gbAdvancedSearchPage?tid=1&sortOrder=asc&pageSize=100&pageNumber=N
```

平台页签与 `tid` 的对应关系（取自 `gbAdvancedSearch` 页面内联 JS）：

| 页签 | `tid` | 本次是否采集 |
|---|---|---|
| 国家标准计划 `plan-param` | 1 | ✅ 本数据集 |
| 国家标准 `std-param` | 2 | 已采 3 套（仅「现行」子集） |
| 行业标准 `hb-param` | 3 | ❌ |
| 地方标准 `db-param` | 4 | ❌ |
| 国家标准指导性计划 `zplan-param` | 5 | ❌ |

## 2. 采集结果（2027-01-01）

| 指标 | 值 |
|---|---|
| 接口报告 total | **77,814** |
| 落盘行数（JSONL 累计） | **77,814** |
| 唯一主键 `id` | **77,814**（重复 0） |
| 分页 | 779 页 × `pageSize=100`（末页 14 条） |
| 失败页 / 重试 / 403 | **0 / 0 / 0** |
| 采集窗口 | 2027-01-01 17:16 → 17:32（CST，约 16 分钟） |
| 抽样复核 | 10 页（含第 1/2/389/700/779 页 + 随机 5 页）与线上逐条同序一致 |

## 3. 产物

| 文件 | 说明 |
|---|---|
| `data/plan/pages/page_0001..0779.jsonl` | 原始分页，每行一条计划记录（54 字段原样保留，未裁剪） |
| `data/plan/pages/meta.json` | 抓取参数、total、页数、失败页清单、开始/结束时间 |
| `data/plan/gb_plan_all.json` | 全量去重（按 `id`）JSON 数组，235.6 MB |
| `data/plan/gb_plan_all.csv` | 精选 41 列，**UTF-8 BOM**，Excel / LibreOffice 直接打开，85.8 MB |
| `data/plan/manifest.json` | 溯源 + 行数/去重/字段覆盖率/分布统计（机器可读） |
| `docs/datasets/plan-qa.md` | 人读核验报告（分布 + 覆盖率 + 已知缺口） |
| `scripts/verify_plan.py` | 独立复核脚本（线上抽样比对 + CSV 完整性） |
| `scripts/probe_caps.py` | 接口能力探测（pageSize / 深翻页上限） |

CSV 列（中文表头，按顺序）：计划编号、计划编号(备)、对应标准号、计划名称(中文)、计划名称(英文)、标准性质、标准类型、标准形式、
计划类别、计划状态、当前环节、阶段代码、发布日期、实施日期、建议实施日期、下达日期、终止日期、终止原因、主管部门、归口单位、
牵头/技术委员会、联合归口单位、领域范围、ICS 分类、ICS 分类(第二)、CCS 分类、制定周期(月)、起草单位、起草人、采标类型、
采标水平、采用国际标准号、采用国际标准名称、代替标准、备注、项目ID、入库时间、有附件、记录ID、来源URL、采集时间(UTC)。

## 4. 关键分布（便于判断可用性）

| 维度 | 分布 |
|---|---|
| `STATE`（计划状态） | 正在审批 70,920 ｜ 已终止 6,894 |
| `CURRENT_LINK`（当前环节） | 已发布 60,432 ｜ 已终止 6,894 ｜ 正在起草 3,739 ｜ 正在批准 3,462 ｜ 正在征求意见 2,125 ｜ 正在审查 1,162 |
| `STD_NATURE`（标准性质） | 推荐性 70,763 ｜ 强制性 6,082 ｜ 指导性技术文件 969 |
| `STD_TYPE`（标准类型） | 方法 26,865 ｜ 产品 23,471 ｜ 基础 14,417 ｜ 安全 4,819 ｜ 管理 4,503 ｜ 环保 1,229 ｜ 其他 848 ｜ 空 926 |
| 计划年份（`C_PLAN_CODE` 前 4 位） | 2017 2,035 ｜ 2018 2,169 ｜ 2019 2,231 ｜ 2020 2,625 ｜ 2021 2,809 ｜ 2022 1,940 ｜ 2023 3,951 ｜ 2024 3,400 ｜ 2025 6,473 ｜ 2026 5,703 |

> 注意：`STATE` 只有「正在审批 / 已终止」两值（源平台口径），**判断计划的真实进度请看 `CURRENT_LINK`**
> —— 其中「已发布」60,432 条表示该计划已完成并发布了正式标准。

## 5. 已知缺口（源数据侧，非采集缺失）

- `C_PLAN_CODE` 有 **567** 条为空（多为早期修改单 `PLAN_C_NAME=AMD`，平台本身无编号，`PLAN_CODE` 同为空）；`id` 唯一，可作主键。
- `TERM_DATE` 3,801 条 / `TERM_REASON` 3,798 条有值，而已终止计划 6,894 条 → 部分终止记录平台未填原因/日期。
- `C_STD_CODE` 78.7%（61,263 条）：未推进到正式标准编号阶段的计划无对应标准号。
- `ISSUE_DATE` 76.1% / `ACT_DATE` 75.2%：仅已发布计划有值。
- `ADOPT_NO` 等采标字段 30.6%：仅采用 ISO/IEC/ITU 等国际标准的计划有值。
- `DRAFT_STAFF_INFO`（起草人哈希 ID）50.6%（39,365 条），其余仅姓名字符串——与既有数据集的同名合并风险口径一致，未做推测合并。
- `ICS_NAME1_FULL` 91.7%、`CCS` 84.7%、`SUGGEST_ACT_DATE` 53.8%：平台未填即缺。
- **字段结构异构（源接口特性）**：同一接口不同记录返回的字段数在 30–63 之间波动（早期计划缺 `TERM_*`/`PART_REPE`/`ICS_NAME2_FULL` 等键，较新计划多 `SUGGEST_ACT_DATE`/`UTA_*` 等）。JSON 保留每条记录的原始键集合（稀疏），CSV 固定 41 列、缺失记为空白。做字段级分析前请先按 `manifest.json.field_coverage` 确认填充率。

## 6. 复现

```bash
# 1. 抓取（需直连，代理会打断 TLS；平台限频，实测 2 并发 + 1.2s 间隔全程 0 次 403）
env -u http_proxy -u https_proxy -u all_proxy \
  .venv/bin/python fetch_gb.py --dataset plan --page-size 100 --workers 2 --min-interval 1.2 --jitter 0.3

# 2. 合并去重 -> data/plan/gb_plan_all.json
./bin/build_json.sh --dataset plan

# 3. 导出 CSV + manifest + 核验报告
.venv/bin/python export_plan.py

# 4. 独立复核（线上抽样 10 页逐条比对 + CSV 行数/BOM）
env -u http_proxy -u https_proxy -u all_proxy .venv/bin/python scripts/verify_plan.py
```

断点续跑：重跑第 1 步会自动跳过已完整的页；`--only-failed` 只重试失败页；`--refresh` 全量重抓。

## 7. 与其他数据集的关系

- 与既有三套数据集**无合并、无覆盖**：`compulsory`/`recommended`/`guidance` 是 `tid=2` 的「现行正式标准」子集，
  本数据集是 `tid=1` 的「计划（立项→发布）」视图；两者可通过 `C_STD_CODE` ↔ 正式标准号关联（60.5% 有计划对应标准号），
  但**不强求 join，也不写入彼此的 JSON / CSV / 图谱**。
- 本数据集暂未构建 `graph.sqlite`（既有图构建按 `STD_CODE4` 为键，计划表用 `C_PLAN_CODE` / `id`，需另立节点模型）。
