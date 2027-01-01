# 国家标准计划（plan）采集核验

- 采集时间（UTC）：2027-01-01T09:35:43+00:00
- 来源：`https://std.samr.gov.cn/gb/search/gbAdvancedSearchPage?tid=1&sortOrder=asc&pageSize=100&pageNumber=1`（tid=1，无类型/状态过滤，sortOrder=asc）
- 接口 total：77,814 ｜ 落盘行数：77,814 ｜ 唯一 `id`：77,814 ｜ 唯一 `C_PLAN_CODE`：77,247（另有 567 条历史修改单无计划编号）
- 分页：779 页（pageSize=100），失败页 0
- 产物：`data/plan/gb_plan_all.json`（235.6 MB）、`data/plan/gb_plan_all.csv`（84.8 MB，UTF-8 BOM）

## 关键分布

| 维度 | 取值 |
|---|---|
| STATE | 正在审批 70,920, 已终止 6,894 |
| CURRENT_LINK | 已发布 60,432, 已终止 6,894, 正在起草 3,739, 正在批准 3,462, 正在征求意见 2,125, 正在审查 1,162 |
| STD_NATURE | 推荐性 70,763, 强制性 6,082, 指导性技术文件 969 |
| STD_TYPE | 方法 26,865, 产品 23,471, 基础 14,417, 安全 4,819, 管理 4,503, 环保 1,229, (空) 926, 其他 848 |
| STD_FORM | Z 47,564, X 30,250 |
| 计划年份 | 2017 2,035, 2018 2,169, 2019 2,231, 2020 2,625, 2021 2,809, 2022 1,940, 2023 3,951, 2024 3,400, 2025 6,473, 2026 5,703 |

## 字段覆盖率（前 25）

| 字段 | 填充率 |
|---|---:|
| `CURRENT_LINK` | 100.0% |
| `C_C_NAME` | 100.0% |
| `C_NAME` | 100.0% |
| `DATA_ALL` | 100.0% |
| `G_STATE` | 100.0% |
| `G_STD_DOMAIN` | 100.0% |
| `G_STD_NATURE` | 100.0% |
| `HAS_GBF` | 100.0% |
| `IS_JM_PLAN` | 100.0% |
| `PLAN_C_NAME` | 100.0% |
| `PROJECT_ID` | 100.0% |
| `SORT_WEIGHT` | 100.0% |
| `STATE` | 100.0% |
| `STD_DOMAIN` | 100.0% |
| `STD_FORM` | 100.0% |
| `STD_NATURE` | 100.0% |
| `SYS_INPUTIME` | 100.0% |
| `TABLE_NAME` | 100.0% |
| `TA_CODE` | 100.0% |
| `TA_NAME` | 100.0% |
| `TM_CODE` | 100.0% |
| `TM_NAME` | 100.0% |
| `_version_` | 100.0% |
| `id` | 100.0% |
| `CD_CODE` | 100.0% |

## 已知缺口

- `C_PLAN_CODE` 有 567 条为空（多为早期修改单 AMD，源数据即无编号，`PLAN_CODE` 同为空）；`id` 唯一可作主键。
- `TERM_DATE` / `TERM_REASON` 仅部分 `已终止` 计划有值：3,801 条有终止日期 / 3,798 条有终止原因，已终止计划共 6,894 条。
- 采标字段 `ADOPT_*` 仅采用国际/国外标准的计划有值。
- 平台排序按 `SORT_WEIGHT`，非稳定主键排序；本次抓取无失败页且唯一 id 数 = 接口 total，未发现漏采。
