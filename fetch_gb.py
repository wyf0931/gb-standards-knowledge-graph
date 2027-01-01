#!/usr/bin/env python3
"""抓取全国标准信息公共服务平台「现行」国家标准列表（按类型分数据集）。

支持四套互不混合的数据集，统一在 `data/` 与 `logs/` 下按数据集分子目录：
- compulsory  : 强制性 / 现行        -> data/compulsory/pages/  + logs/compulsory/
- recommended : 推荐性 / 现行        -> data/recommended/pages/ + logs/recommended/
- guidance    : 指导性技术文件/现行  -> data/guidance/pages/    + logs/guidance/
- plan        : 国家标准计划/全部状态 -> data/plan/pages/       + logs/plan/

分页请求 API，每页保存为 JSONL（<data_dir>/pages/page_XXXX.jsonl），支持：
- 断点续跑：已存在且行数正确的页自动跳过
- 并发限速：默认 3 并发 + 全局最小请求间隔
- 失败重试：指数退避，最终失败的页记录到 <logs_dir>/failed_pages.json
- 重试失败页：--only-failed

用法：
    .venv/bin/python fetch_gb.py                          # 默认强制性
    .venv/bin/python fetch_gb.py --dataset recommended     # 推荐性
    .venv/bin/python fetch_gb.py --dataset guidance        # 指导性技术文件
    .venv/bin/python fetch_gb.py --dataset plan            # 国家标准计划（全部状态）
    .venv/bin/python fetch_gb.py --refresh
    .venv/bin/python fetch_gb.py --only-failed
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from curl_cffi import requests

BASE_DIR = Path(__file__).resolve().parent

# 数据集配置：类型不同 -> 输出目录/日志目录完全不同，绝不混在一起
DATASETS: dict[str, dict[str, str]] = {
    "compulsory": {
        "label": "强制性",
        "tid": "2",
        "std_p1": "强制性",
        "std_p6_1": "现行",
        "data_dir": "data/compulsory",
        "logs_dir": "logs/compulsory",
    },
    "recommended": {
        "label": "推荐性",
        "tid": "2",
        "std_p1": "推荐性",
        "std_p6_1": "现行",
        "data_dir": "data/recommended",
        "logs_dir": "logs/recommended",
    },
    "guidance": {
        "label": "指导性技术文件",
        "tid": "2",
        "std_p1": "指导性技术文件",
        "std_p6_1": "现行",
        "data_dir": "data/guidance",
        "logs_dir": "logs/guidance",
    },
    # tid=1 对应平台「国家标准计划」页签（columnsGBPLAN），无类型/状态过滤 -> 全量计划
    "plan": {
        "label": "国家标准计划",
        "tid": "1",
        "std_p1": "",
        "std_p6_1": "",
        "data_dir": "data/plan",
        "logs_dir": "logs/plan",
    },
}

# 以下路径在 configure_dataset() 中按 --dataset 重写（默认 compulsory）
PAGES_DIR = BASE_DIR / "data" / "compulsory" / "pages"
LOGS_DIR = BASE_DIR / "logs" / "compulsory"
META_FILE = PAGES_DIR / "meta.json"
FAILED_FILE = LOGS_DIR / "failed_pages.json"
ERROR_LOG = LOGS_DIR / "fetch_errors.jsonl"
LOG_FILE = LOGS_DIR / "fetch.log"

API_URL = "https://std.samr.gov.cn/gb/search/gbAdvancedSearchPage"

# 与浏览器中「<类型> + 现行 + 升序」高级检索一致的查询参数
# std_p1 会按 --dataset 覆盖为 强制性 / 推荐性
BASE_PARAMS = {
    "tid": "2",
    "std_p1": "强制性",
    "std_p2": "",
    "std_p3": "",
    "std_p4": "",
    "std_p5": "",
    "std_p22": "",
    "std_p23": "",
    "std_p6_1": "现行",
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
    "Accept-Language": "zh,en;q=0.9,zh-CN;q=0.8",
    "Content-Type": "application/x-www-form-urlencoded",
    "Referer": "https://std.samr.gov.cn/gb/search/gbAdvancedSearch",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "X-Requested-With": "XMLHttpRequest",
    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
}

log = logging.getLogger("fetch_gb")
_thread_local = threading.local()


def configure_dataset(name: str) -> dict[str, str]:
    """按数据集切换全局输出/日志路径与查询类型（std_p1）。"""
    global PAGES_DIR, LOGS_DIR, META_FILE, FAILED_FILE, ERROR_LOG, LOG_FILE
    ds = DATASETS[name]
    PAGES_DIR = BASE_DIR / ds["data_dir"] / "pages"
    LOGS_DIR = BASE_DIR / ds["logs_dir"]
    META_FILE = PAGES_DIR / "meta.json"
    FAILED_FILE = LOGS_DIR / "failed_pages.json"
    ERROR_LOG = LOGS_DIR / "fetch_errors.jsonl"
    LOG_FILE = LOGS_DIR / "fetch.log"
    BASE_PARAMS["tid"] = ds.get("tid", "2")
    BASE_PARAMS["std_p1"] = ds["std_p1"]
    BASE_PARAMS["std_p6_1"] = ds.get("std_p6_1", "现行")
    return ds


class RateLimiter:
    """全局请求节流：两次请求开始时间至少间隔 min_interval 秒。"""

    def __init__(self, min_interval: float, jitter: float = 0.0):
        self.min_interval = max(0.0, min_interval)
        self.jitter = max(0.0, jitter)
        self._lock = threading.Lock()
        self._next_time = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next_time)
            self._next_time = slot + self.min_interval
        sleep_for = slot - time.monotonic()
        if sleep_for > 0 or self.jitter > 0:
            time.sleep(max(0.0, sleep_for) + random.uniform(0, self.jitter))


def setup_logging(verbose: bool = False) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)s [%(threadName)s] %(message)s", "%Y-%m-%d %H:%M:%S"
    )
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)

    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.DEBUG if verbose else logging.INFO)
    sh.setFormatter(fmt)
    root.addHandler(sh)

    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    root.addHandler(fh)


def get_session(args: argparse.Namespace) -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session(impersonate=args.impersonate)
        _thread_local.session = session
    return session


def page_path(page: int) -> Path:
    return PAGES_DIR / f"page_{page:04d}.jsonl"


def request_page(
    page: int,
    expected_rows: int | None,
    args: argparse.Namespace,
    limiter: RateLimiter,
) -> tuple[dict, int]:
    """请求单页并校验，失败时按指数退避重试。返回 (payload, attempts)。"""
    last_err: Exception | None = None

    for attempt in range(1, args.retries + 1):
        limiter.wait()
        try:
            params = dict(BASE_PARAMS)
            params.update(
                {
                    "pageSize": str(args.page_size),
                    "pageNumber": str(page),
                    "_": str(int(time.time() * 1000)),
                }
            )
            headers = dict(HEADERS)
            if args.cookie:
                headers["Cookie"] = args.cookie

            resp = get_session(args).get(
                API_URL,
                params=params,
                headers=headers,
                timeout=args.timeout,
            )

            if resp.status_code != 200:
                raise RuntimeError(
                    f"HTTP {resp.status_code}: {resp.text[:200].strip()!r}"
                )
            try:
                payload = resp.json()
            except Exception as exc:
                raise RuntimeError(
                    f"非 JSON 响应 (content-type={resp.headers.get('content-type')}): "
                    f"{resp.text[:200].strip()!r}"
                ) from exc

            rows = payload.get("rows")
            total = payload.get("total")
            if not isinstance(rows, list) or not isinstance(total, int):
                raise RuntimeError(f"响应结构异常: keys={list(payload)[:10]}")

            if expected_rows is not None and len(rows) != expected_rows:
                raise RuntimeError(
                    f"本页返回 {len(rows)} 条，预期 {expected_rows} 条 "
                    f"(total={total}, pageSize={args.page_size})"
                )

            return payload, attempt

        except Exception as exc:  # noqa: BLE001
            last_err = exc
            log.warning(
                "第 %d 页 第 %d/%d 次请求失败: %s", page, attempt, args.retries, exc
            )
            if attempt < args.retries:
                delay = min(
                    args.backoff_max, args.backoff_base * (2 ** (attempt - 1))
                ) + random.uniform(0, 1.0)
                # 403（访问过于频繁/IP 被封）时退避至少 60s，避免在封禁期内空转
                if "403" in str(exc):
                    delay = max(delay, 60.0)
                log.info("第 %d 页 %.1fs 后重试", page, delay)
                time.sleep(delay)

    raise RuntimeError(
        f"第 {page} 页在 {args.retries} 次尝试后仍失败: {last_err}"
    ) from last_err


def write_page(page: int, rows: list[dict]) -> None:
    path = page_path(page)
    tmp = path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def page_file_ok(page: int, expected_rows: int) -> bool:
    path = page_path(page)
    if not path.exists():
        return False
    try:
        with path.open(encoding="utf-8") as f:
            lines = [line for line in f if line.strip()]
        if len(lines) != expected_rows:
            return False
        # 抽查首尾行是否为合法 JSON
        json.loads(lines[0])
        json.loads(lines[-1])
        return True
    except Exception:  # noqa: BLE001
        return False


def count_saved() -> tuple[int, int, set[int]]:
    """扫描所有页文件，返回 (总行数, 唯一 id 数, 缺失/空页的页号集合暂不计算)。"""
    total_rows = 0
    ids: set[str] = set()
    for path in sorted(PAGES_DIR.glob("page_*.jsonl")):
        try:
            with path.open(encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    row = json.loads(line)
                    total_rows += 1
                    rid = row.get("id") or row.get("STD_CODE3")
                    if rid:
                        ids.add(str(rid))
        except Exception as exc:  # noqa: BLE001
            log.warning("读取 %s 失败: %s", path.name, exc)
    return total_rows, len(ids), set()


def write_json_atomic(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(path)


def append_error_log(record: dict) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with ERROR_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="抓取现行国家标准列表（按类型分数据集）")
    p.add_argument(
        "--dataset",
        choices=sorted(DATASETS),
        default="compulsory",
        help=(
            "数据集：compulsory=强制性/现行（默认），recommended=推荐性/现行，"
            "guidance=指导性技术文件/现行，plan=国家标准计划/全部状态"
        ),
    )
    p.add_argument(
        "--page-size",
        type=int,
        default=100,
        help="每页条数（接口实测支持 100，默认 100；设为 15 则约 132 页）",
    )
    p.add_argument(
        "--workers", type=int, default=3, help="并发线程数（默认 3，建议 1~4）"
    )
    p.add_argument(
        "--min-interval",
        type=float,
        default=0.5,
        help="全局最小请求间隔秒数（默认 0.5）",
    )
    p.add_argument(
        "--jitter", type=float, default=0.2, help="请求间隔随机抖动上限秒数（默认 0.2）"
    )
    p.add_argument("--retries", type=int, default=5, help="单页最大尝试次数（默认 5）")
    p.add_argument(
        "--backoff-base", type=float, default=1.5, help="首次退避基数秒（默认 1.5）"
    )
    p.add_argument(
        "--backoff-max", type=float, default=30.0, help="最大退避秒数（默认 30）"
    )
    p.add_argument("--timeout", type=float, default=30.0, help="单次请求超时秒数（默认 30）")
    p.add_argument(
        "--impersonate",
        default="chrome",
        help="curl_cffi 浏览器指纹（默认 chrome）",
    )
    p.add_argument("--cookie", default="", help="可选：手动指定 Cookie 字符串")
    p.add_argument(
        "--refresh",
        action="store_true",
        help="忽略已保存页，重新抓取全部页",
    )
    p.add_argument(
        "--only-failed",
        action="store_true",
        help="仅重试上次记录在 logs/<dataset>/failed_pages.json 中的失败页",
    )
    p.add_argument(
        "--max-pages",
        type=int,
        default=0,
        help="调试用：最多抓取多少页（0 表示全部）",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="输出调试日志")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    dataset = configure_dataset(args.dataset)
    setup_logging(args.verbose)
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    limiter = RateLimiter(args.min_interval, args.jitter)
    started_at = datetime.now().isoformat(timespec="seconds")
    log.info(
        "开始抓取数据集 %s（%s），输出目录 %s",
        args.dataset,
        dataset["label"],
        PAGES_DIR.parent,
    )
    log.info("参数: %s", vars(args))

    # 1) 先请求第 1 页，拿到总数并据此计算总页数
    try:
        first_payload, first_attempts = request_page(1, None, args, limiter)
    except Exception as exc:  # noqa: BLE001
        log.error("探测第 1 页失败，无法继续: %s", exc)
        append_error_log(
            {
                "time": datetime.now().isoformat(timespec="seconds"),
                "page": 1,
                "error": str(exc),
                "stage": "probe",
            }
        )
        return 2

    total = int(first_payload["total"])
    first_rows = first_payload["rows"]
    if len(first_rows) not in (args.page_size, total):
        # 第 1 页不是满页（例如 total 小于 page_size）时仍按实际数量校验
        log.info("第 1 页返回 %d 条 (total=%d)", len(first_rows), total)
    total_pages = (total + args.page_size - 1) // args.page_size if total else 0
    log.info(
        "接口 total=%d, pageSize=%d, 总页数=%d (第 1 页耗时尝试 %d 次)",
        total,
        args.page_size,
        total_pages,
        first_attempts,
    )

    if total_pages == 0:
        log.warning("接口返回 total=0，无数据可抓取")
        return 1

    if args.max_pages and args.max_pages > 0:
        total_pages = min(total_pages, args.max_pages)

    def expected_for(page: int) -> int:
        if page < total_pages or total % args.page_size == 0:
            return args.page_size
        return total - (total_pages - 1) * args.page_size

    # 2) 决定待抓页
    failed_from_prev: set[int] = set()
    if args.only_failed:
        if FAILED_FILE.exists():
            try:
                prev = json.loads(FAILED_FILE.read_text(encoding="utf-8"))
                failed_from_prev = {
                    page_no
                    for item in prev.get("failed", [])
                    if isinstance(item, dict)
                    and str(item.get("page", "")).isdigit()
                    and (page_no := int(item["page"])) > 0
                }
            except Exception as exc:  # noqa: BLE001
                log.warning("读取 %s 失败: %s", FAILED_FILE, exc)
        if not failed_from_prev:
            log.info("上次没有失败页需要重试")
            return 0
        log.info("仅重试上次失败页: %s", sorted(failed_from_prev))

    pages_to_fetch: list[int] = []
    skipped = 0
    # 第 1 页已在探测阶段拿到，若无需刷新/仅在失败页模式之外则直接写入
    if args.only_failed:
        for page in sorted(failed_from_prev):
            if 1 <= page <= total_pages:
                pages_to_fetch.append(page)
    else:
        for page in range(1, total_pages + 1):
            expected = expected_for(page)
            if not args.refresh and page != 1 and page_file_ok(page, expected):
                skipped += 1
                continue
            if not args.refresh and page == 1 and page_file_ok(1, len(first_rows)):
                # 探测请求已拿到最新第 1 页，若文件完整则复用，不再写
                skipped += 1
                continue
            pages_to_fetch.append(page)

    # 写入探测到的第 1 页（若需要）
    wrote_first = False
    if 1 in pages_to_fetch:
        write_page(1, first_rows)
        pages_to_fetch.remove(1)
        wrote_first = True
        log.info("第 1 页已保存 (%d 条)", len(first_rows))

    log.info(
        "待抓取 %d 页，跳过 %d 页%s",
        len(pages_to_fetch),
        skipped,
        "（含已保存的第 1 页）" if wrote_first else "",
    )

    failures: dict[int, str] = {}
    totals_seen: set[int] = {total}

    def task(page: int) -> tuple[int, dict, int]:
        expected = expected_for(page)
        payload, attempts = request_page(page, expected, args, limiter)
        write_page(page, payload["rows"])
        return page, payload, attempts

    finished = 0
    if pages_to_fetch:
        with ThreadPoolExecutor(
            max_workers=max(1, args.workers), thread_name_prefix="page"
        ) as pool:
            futures = {pool.submit(task, page): page for page in pages_to_fetch}
            for fut in as_completed(futures):
                page = futures[fut]
                try:
                    page_no, payload, attempts = fut.result()
                    finished += 1
                    totals_seen.add(int(payload.get("total", total)))
                    log.info(
                        "[%d/%d] 第 %d 页完成: %d 条 (尝试 %d 次)",
                        finished,
                        len(pages_to_fetch),
                        page_no,
                        len(payload["rows"]),
                        attempts,
                    )
                except Exception as exc:  # noqa: BLE001
                    finished += 1
                    failures[page] = str(exc)
                    log.error("[%d/%d] 第 %d 页最终失败: %s", finished, len(pages_to_fetch), page, exc)
                    append_error_log(
                        {
                            "time": datetime.now().isoformat(timespec="seconds"),
                            "page": page,
                            "error": str(exc),
                        }
                    )

    # 3) 写入失败页清单，方便 --only-failed
    failed_list = [
        {"page": p, "error": failures[p]} for p in sorted(failures)
    ]
    write_json_atomic(
        FAILED_FILE,
        {
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "total": total,
            "page_size": args.page_size,
            "total_pages": total_pages,
            "failed": failed_list,
        },
    )

    # 4) 元数据
    meta = {
        "source": API_URL,
        "dataset": args.dataset,
        "label": dataset["label"],
        "query": {**BASE_PARAMS, "pageSize": args.page_size},
        "total_reported": total,
        "page_size": args.page_size,
        "total_pages": total_pages,
        "started_at": started_at,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "refresh": args.refresh,
        "failed_pages": sorted(failures),
        "totals_seen": sorted(totals_seen),
    }
    write_json_atomic(META_FILE, meta)

    # 5) 汇总校验
    rows_count, unique_count, _ = count_saved()
    log.info("=" * 60)
    log.info("接口报告 total       : %d", total)
    log.info("计划页数             : %d (pageSize=%d)", total_pages, args.page_size)
    log.info("已保存 JSONL 总行数  : %d", rows_count)
    log.info("唯一 id 数量         : %d", unique_count)
    if failures:
        log.error("失败页 (%d): %s", len(failures), sorted(failures))
        log.error("可稍后运行: .venv/bin/python fetch_gb.py --only-failed")
    else:
        log.info("失败页               : 无")
    if len(totals_seen) > 1:
        log.warning(
            "抓取期间接口 total 发生变化 %s，排序可能漂移；建议用 --refresh 重新抓取",
            sorted(totals_seen),
        )
    if not failures and unique_count != total:
        log.warning(
            "唯一 id 数 (%d) 与接口 total (%d) 不一致，可能存在排序漂移/重复/缺失；"
            "建议用 --refresh 重新抓取并用 jq 去重后核对",
            unique_count,
            total,
        )
    if args.dataset == "compulsory":
        log.info("完成。接下来运行 ./build_json.sh 生成全量去重 JSON")
    else:
        log.info(
            "完成。接下来运行 ./build_json.sh --dataset %s 生成该数据集的全量去重 JSON",
            args.dataset,
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
