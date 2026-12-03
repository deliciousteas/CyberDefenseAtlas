"""爬取前的 robots.txt 合规审计。

对每个信源取 robots.txt，用 protego（Scrapy 内部同款解析器）判断
「以浏览器身份访问该站首页是否被允许」，结论分四类：

    ALLOW   允许爬取
    DENY    全面禁止（User-agent: * Disallow: /）—— 需人工在浏览器打开并保存
    PARTIAL 部分禁止（禁了首页但放行其他路径，或反之）
    NONE    没有 robots.txt（视为允许，但需注意是否属于「公网不可访问」）

用法:
    python check_site_permission.py                     # 审计 sites.yaml 全部信源
"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import yaml
from protego import Protego

REPOSITORY_ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
from backend.app.crawler.shared.site_metadata.load_site_cards import load_site_cards
from backend.app.crawler.shared.site_metadata.detect_declared_language import detect_language
SITES_FILE = REPOSITORY_ROOT/'backend/app/config/sites_reference_config/sites.yaml'
REPORT_DIRECTORY = REPOSITORY_ROOT/'backend/app/crawler/site_capture/results/site_checks'


# 与爬虫实际使用的身份一致，否则审计结论和真实抓取行为对不上
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT = 20


def check(site):
    url = site["url"].strip()
    parsed = requests.utils.urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    record = {
        "name": site.get("name"),
        "site_type": site.get("site_type"),
        "region": site.get("region"),
        "url": url,
        "robots_status": None,
        "verdict": None,
        "detail": "",
    }

    try:
        response = requests.get(
            robots_url, timeout=TIMEOUT, headers={"User-Agent": UA}
        )
    except requests.RequestException as exc:
        record["verdict"] = "ERROR"
        record["detail"] = f"取 robots 失败：{type(exc).__name__}"
        return record

    record["robots_status"] = response.status_code

    if response.status_code == 404:
        record["verdict"] = "NONE"
        record["detail"] = "无 robots.txt，视为允许"
        return record
    if response.status_code >= 500:
        # 5xx 按通行做法视为暂时允许，但要点出来
        record["verdict"] = "NONE"
        record["detail"] = f"robots.txt 返回 {response.status_code}（服务器错误，视为允许）"
        return record
    if response.status_code != 200:
        record["verdict"] = "NONE"
        record["detail"] = f"robots.txt 返回 {response.status_code}"
        return record

    try:
        parser = Protego.parse(response.text)
    except Exception as exc:  # robots 语法异常时按不允许处理，稳妥起见
        record["verdict"] = "ERROR"
        record["detail"] = f"robots 解析失败：{type(exc).__name__}"
        return record

    root_allowed = parser.can_fetch(url, UA)
    probe_paths = ["/news", "/publications", "/about", "/projects"]
    allowed_paths = [
        p for p in probe_paths
        if parser.can_fetch(f"{parsed.scheme}://{parsed.netloc}{p}", UA)
    ]

    if not root_allowed and not allowed_paths:
        record["verdict"] = "DENY"
        record["detail"] = "全面禁止爬虫，需人工在浏览器打开并保存"
    elif not root_allowed:
        record["verdict"] = "PARTIAL"
        record["detail"] = f"首页被禁，但部分路径放行：{'、'.join(allowed_paths)}"
    elif len(allowed_paths) < len(probe_paths):
        blocked = [p for p in probe_paths if p not in allowed_paths]
        record["verdict"] = "PARTIAL"
        record["detail"] = f"首页可抓，部分路径被禁：{'、'.join(blocked)}"
    else:
        record["verdict"] = "ALLOW"
        record["detail"] = "允许爬取"
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site-type", choices=("Government", "Military", "Enterprise"))
    parser.add_argument("--region", choices=("USA", "TW"))
    parser.add_argument("--json", default=str(REPORT_DIRECTORY / "robots_audit.json"))
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()

    sites = [s for s in load_site_cards(SITES_FILE)
             if (not args.site_type or s["site_type"] == args.site_type)
             and (not args.region or s["region"] == args.region)]

    print(f"审计 {len(sites)} 个信源的 robots.txt，并发 {args.workers}\n")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(check, sites))

    order = {"DENY": 0, "PARTIAL": 1, "ERROR": 2, "NONE": 3, "ALLOW": 4}
    results.sort(key=lambda r: (order.get(r["verdict"], 9), r["name"] or ""))

    current = None
    for record in results:
        if record["verdict"] != current:
            current = record["verdict"]
            print(f"\n---------- {current} ----------")
        print(f"  {record['name'][:26]:<28}{record['url'][:52]}")
        if record["verdict"] in ("DENY", "PARTIAL", "ERROR", "NONE"):
            print(f"       {record['detail']}")

    counts = {}
    for record in results:
        counts[record["verdict"]] = counts.get(record["verdict"], 0) + 1
    print("\n" + "=" * 74)
    for key in ("ALLOW", "PARTIAL", "NONE", "DENY", "ERROR"):
        if counts.get(key):
            print(f"  {key:<8} {counts[key]:>3}")

    (REPOSITORY_ROOT / args.json).parent.mkdir(parents=True,exist_ok=True)
    (REPOSITORY_ROOT / args.json).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n明细已写入 {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
