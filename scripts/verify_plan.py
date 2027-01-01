#!/usr/bin/env python3
"""数据集 plan（国家标准计划）独立复核：线上抽样比对 + CSV 完整性。

做两件事：
1. 随机抽样 10 页（含首/末页），与平台线上结果逐条比对主键顺序；
2. 校验 `data/plan/gb_plan_all.csv` 行数、列数与 UTF-8 BOM。

用法::

    uv run python scripts/verify_plan.py

注：本脚本会直连平台，请用 `env -u http_proxy -u https_proxy -u all_proxy` 运行。
"""

from __future__ import annotations

import csv
import json
import random
import time
from pathlib import Path

from curl_cffi import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "plan"

API = "https://std.samr.gov.cn/gb/search/gbAdvancedSearchPage"
BASE = {
    "tid": "1",
    "std_p1": "",
    "std_p2": "",
    "std_p3": "",
    "std_p4": "",
    "std_p5": "",
    "std_p22": "",
    "std_p23": "",
    "std_p6_1": "",
    "std_p6_2": "",
    "std_p7": "",
    "std_p24": "",
    "std_p25": "",
    "std_p17": "",
    "std_p26": "",
    "std_p16": "",
    "std_p27": "",
    "std_p8": "",
    "std_p9": "",
    "std_p10": "",
    "std_p11": "",
    "std_p12": "",
    "std_p13": "",
    "std_p14": "",
    "std_p15": "",
    "std_p18": "",
    "std_p19": "",
    "std_p20": "",
    "std_p21": "",
    "sortOrder": "asc",
}
HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Content-Type": "application/x-www-form-urlencoded",
    "Referer": "https://std.samr.gov.cn/gb/search/gbAdvancedSearch",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "X-Requested-With": "XMLHttpRequest",
    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
}


def stored_page_ids(page_number: int) -> list[str]:
    """读取本地某一页 JSONL 的主键序列；文件缺失/格式损坏时返回空列表。"""
    path = DATA_DIR / "pages" / f"page_{page_number:04d}.jsonl"
    ids: list[str] = []
    try:
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    ids.append(str(json.loads(line)["id"]))
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
    except OSError as exc:
        print(f"  ! 读取本地页失败 {path}: {exc}")
    return ids


def main() -> int:
    random.seed(20270101)
    page_files = sorted(DATA_DIR.glob("pages/page_*.jsonl"))
    pages = sorted(int(p.name.split("_")[-1].split(".")[0]) for p in page_files)
    if not pages:
        print(f"错误：{DATA_DIR}/pages 下没有 page_*.jsonl")
        return 1

    sample = [1, 2, 389, 700, pages[-1]] + random.sample(pages, 5)
    print("spot-check pages:", sample)

    session = requests.Session(impersonate="chrome")
    total = None
    for page_number in sample:
        params = dict(BASE)
        params.update(
            {
                "pageSize": "100",
                "pageNumber": str(page_number),
                "_": str(int(time.time() * 1000)),
            }
        )
        resp = session.get(API, params=params, headers=HEADERS, timeout=40)
        payload = resp.json()
        total = payload.get("total")
        live_ids = [row["id"] for row in payload["rows"]]
        stored_ids = stored_page_ids(page_number)
        overlap = len(set(live_ids) & set(stored_ids))
        print(
            f"  page {page_number:4d} live={len(live_ids):3d} stored={len(stored_ids):3d} "
            f"overlap={overlap:3d} identical_order={live_ids == stored_ids} total={total}"
        )
        time.sleep(2.0)

    # CSV 完整性
    csv_path = DATA_DIR / "gb_plan_all.csv"
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        rows = sum(1 for _ in reader)
    print("CSV rows:", rows, "header cols:", len(header), "first cols:", header[:4])
    with csv_path.open("rb") as fh:
        bom = fh.read(3) == b"\xef\xbb\xbf"
    print("BOM:", bom)
    print("live total:", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
