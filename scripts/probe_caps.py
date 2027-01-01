#!/usr/bin/env python3
"""接口能力探测：分页 `pageSize` 上限与深翻页可达性（国家标准计划，tid=1）。

用于确定抓取参数（pageSize / pageNumber 上限），是一次性探测工具，不参与
常规流水线。结果只打印到 stdout。

用法::

    uv run python scripts/probe_caps.py
"""

from __future__ import annotations

import json
import time

from curl_cffi import requests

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

PROBES = [(100, 1), (100, 2), (100, 779), (100, 800), (200, 1), (200, 390), (500, 1), (50, 1)]


def query(session: requests.Session, page_size: int, page_number: int) -> dict:
    """探测单组 (pageSize, pageNumber)，返回条数 / 首尾主键等摘要。"""
    params = dict(BASE)
    params.update(
        {
            "pageSize": str(page_size),
            "pageNumber": str(page_number),
            "_": str(int(time.time() * 1000)),
        }
    )
    resp = session.get(API, params=params, headers=HEADERS, timeout=40)
    if resp.status_code != 200:
        return {"err": resp.status_code, "txt": resp.text[:120]}
    payload = resp.json()
    rows = payload.get("rows") or []
    return {
        "total": payload.get("total"),
        "n": len(rows),
        "keys": sorted(rows[0].keys()) if rows else [],
        "first": rows[0].get("C_PLAN_CODE") if rows else None,
        "last": rows[-1].get("C_PLAN_CODE") if rows else None,
    }


def main() -> int:
    session = requests.Session(impersonate="chrome")
    for page_size, page_number in PROBES:
        print(page_size, page_number, json.dumps(query(session, page_size, page_number), ensure_ascii=False)[:300])
        time.sleep(2.5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
