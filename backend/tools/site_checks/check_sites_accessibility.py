"""校验 config/sites.yaml 里的信源是否可用，并检测其主体语言。

用法:
    python check_sites_accessibility.py                 # 打印报告
    python check_sites_accessibility.py --json report.json

每个站点只发一次首页 GET，不递归抓取，用于人工过滤"随便生成"的信源清单。
"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

REPOSITORY_ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
from backend.app.crawler.shared.site_metadata.load_site_cards import load_site_cards
from backend.app.crawler.shared.site_metadata.detect_declared_language import detect_language
SITES_FILE = REPOSITORY_ROOT/'backend/app/config/sites_reference_config/sites.yaml'
REPORT_DIRECTORY = REPOSITORY_ROOT/'backend/app/crawler/site_capture/results/site_checks'


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
}

TIMEOUT = 25
MAX_BYTES = 300_000

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
WS_RE = re.compile(r"\s+")
CHARSET_HEADER_RE = re.compile(r"charset=[\"']?([\w-]+)", re.I)
CHARSET_META_RE = re.compile(rb"charset=[\"']?([\w-]+)", re.I)


def pick_encoding(raw, content_type):
    """判定响应编码。

    requests 对未声明 charset 的 text/html 会默认 ISO-8859-1，会把中文解成乱码，
    因此这里自行判定：Content-Type -> HTML meta -> 试 UTF-8 -> 退回 GB18030。
    另外 stream=True 消费完内容后不能再用 apparent_encoding，会报 content already consumed。
    """
    match = CHARSET_HEADER_RE.search(content_type or "")
    if not match:
        match = CHARSET_META_RE.search(raw[:4096])
    if match:
        name = match.group(1)
        if isinstance(name, bytes):
            name = name.decode("latin-1")
        if name.lower() not in ("iso-8859-1", "us-ascii"):
            return name
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "gb18030"


def fetch(url, timeout=None):
    """取首页前 MAX_BYTES 字节，返回 (response, html, 错误信息)。"""
    try:
        resp = requests.get(
            url, headers=HEADERS, timeout=timeout or TIMEOUT, stream=True,
            allow_redirects=True,
        )
    except requests.RequestException as exc:
        return None, "", f"{type(exc).__name__}: {exc}"

    try:
        chunks, size = [], 0
        for chunk in resp.iter_content(16384):
            chunks.append(chunk)
            size += len(chunk)
            if size >= MAX_BYTES:
                break
        raw = b"".join(chunks)
    finally:
        resp.close()

    encoding = pick_encoding(raw, resp.headers.get("Content-Type"))
    return resp, raw.decode(encoding, errors="replace"), None


def extract_title(html):
    match = TITLE_RE.search(html)
    return WS_RE.sub(" ", match.group(1)).strip() if match else None


def check_site(site, timeout=None):
    """Probe one card's URL and return HTTP, redirect, title, and language results."""
    url = site["url"].strip()
    resp, html, error = fetch(url, timeout)

    record = {
        "site_type": site.get("site_type"),
        "region": site.get("region"),
        "name": site.get("name"),
        "url": url,
        "ok": False,
        "status": None,
        "final_url": None,
        "redirected": False,
        "title": None,
        "lang": "unknown",
        "lang_evidence": error or "",
    }

    if resp is None:
        return record

    record["status"] = resp.status_code
    record["final_url"] = resp.url
    record["redirected"] = resp.url.rstrip("/") != url.rstrip("/")
    record["title"] = extract_title(html)
    record["lang"], record["lang_evidence"] = detect_language(
        html, resp.headers.get("Content-Language")
    )
    record["ok"] = resp.status_code == 200 and bool(html.strip())
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", help="要校验的信源清单，默认项目 sites_reference_config/sites.yaml")
    parser.add_argument("--json", default=str(REPORT_DIRECTORY / "sites_accessibility.json"), help="完整结果 JSON，默认写入 results/site_checks")
    parser.add_argument("--workers", type=int, default=8, help="并发数")
    parser.add_argument("--timeout", type=float, default=None,
                        help="单站超时秒数，默认 25；快速探测可设 8")
    args = parser.parse_args()

    source = (REPOSITORY_ROOT / args.file) if args.file else SITES_FILE
    jobs = load_site_cards(source)
    print(f"读取 {source}，共 {len(jobs)} 个信源，并发 {args.workers}\n")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda job: check_site(job, timeout=args.timeout), jobs))

    current = object()
    for record in results:
        if record["site_type"] != current:
            current = record["site_type"]
            print(f"---------- {current} ----------")
        mark = "OK " if record["ok"] else "FAIL"
        print(
            f"[{mark}] {record['status'] or '---':>3}  {record['lang']:<7} "
            f"{record['name']}  ->  {record['final_url'] or record['url']}"
        )
        if record["title"] and not record["ok"]:
            print(f"         title: {record['title'][:100]}")
        if record["lang_evidence"] and not record["ok"]:
            print(f"         note : {record['lang_evidence'][:160]}")
        if record["redirected"]:
            print(f"         重定向: {record['url']} -> {record['final_url']}")

    ok = sum(1 for r in results if r["ok"])
    print(f"\n合计 {len(results)} 个信源，可用 {ok}，异常 {len(results) - ok}")
    for lang in ("zh", "en", "unknown"):
        names = [r["name"] for r in results if r["lang"] == lang]
        if names:
            print(f"  {lang}: {len(names)} 个")

    if args.json:
        (REPOSITORY_ROOT / args.json).parent.mkdir(parents=True,exist_ok=True)
        (REPOSITORY_ROOT / args.json).write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n结果已写入 {args.json}")

    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
