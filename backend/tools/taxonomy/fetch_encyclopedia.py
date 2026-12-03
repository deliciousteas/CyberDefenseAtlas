"""为术语词条抓取百科释义，作为「定义」的原文依据。

顺序：百度百科 → 中文维基百科 → 英文维基百科。
取到就记录来源与链接；取不到就留空，由模型写的定义兜底。

用法:
    python fetch_encyclopedia.py --limit 10     # 试跑
    python fetch_encyclopedia.py                # 全量（带缓存，可续跑）

输出:
    data/state/encyclopedia.json   缓存
    并回写 data/term_entries.json 的 definition_source / definition_url
"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import argparse
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import quote

import requests

from backend.app.shared.project_paths import CONFIG_DIRECTORY
ROOT = CONFIG_DIRECTORY/"network_devices_taxonomy"
ENTRIES = ROOT / "data" / "term_entries.json"
CACHE = ROOT / "data" / "state" / "encyclopedia.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
TIMEOUT = 15
PAUSE = 0.6


def baidu(term):
    url = "https://baike.baidu.com/item/" + quote(term)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    match = re.search(
        r'<meta[^>]+name="description"[^>]+content="([^"]{20,})"', resp.text)
    if not match:
        return None
    text = html.unescape(match.group(1)).strip()
    text = re.sub(r"^(百度百科|搜狗百科)[·\s]*", "", text)
    if len(text) < 20 or "百度百科" in text[:6]:
        return None
    return {"source": "百度百科", "url": url, "extract": text}


def wikipedia(term, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    params = {
        "action": "query", "prop": "extracts", "exintro": 1,
        "explaintext": 1, "redirects": 1, "format": "json",
        "titles": term,
    }
    try:
        resp = requests.get(api, params=params, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    try:
        pages = resp.json()["query"]["pages"]
    except (ValueError, KeyError):
        return None
    for page in pages.values():
        extract = (page.get("extract") or "").strip()
        if len(extract) < 30 or page.get("missing") is not None:
            continue
        extract = re.sub(r"\s+", " ", extract)
        title = page.get("title") or term
        return {
            "source": "中文维基百科" if lang == "zh" else "英文维基百科",
            "url": f"https://{lang}.wikipedia.org/wiki/{quote(title)}",
            "extract": extract[:800],
        }
    return None


def lookup(term, en):
    for candidate in (term, en):
        if not candidate:
            continue
        got = baidu(candidate)
        if got:
            return got
    for candidate in (term, en):
        if not candidate:
            continue
        got = wikipedia(candidate, "zh")
        if got:
            return got
    if en:
        got = wikipedia(en, "en")
        if got:
            return got
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--only", help="只处理包含该关键词的术语")
    args = parser.parse_args()

    entries = json.loads(ENTRIES.read_text(encoding="utf-8"))
    cache = {}
    if CACHE.exists():
        try:
            cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except ValueError:
            cache = {}

    targets = [e for e in entries if e.get("definition")]
    if args.only:
        targets = [e for e in targets if args.only in (e.get("zh") or "")]
    todo = [e for e in targets if e["key"] not in cache]
    if args.limit:
        todo = todo[:args.limit]
    print(f"待取百科释义 {len(todo)} 条（已有缓存 {len(cache)}）")

    for i, entry in enumerate(todo, start=1):
        got = lookup(entry.get("zh") or "", entry.get("en") or "")
        cache[entry["key"]] = got or {}
        if i % 10 == 0 or i == len(todo):
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2),
                             encoding="utf-8")
            hit = sum(1 for v in cache.values() if v)
            print(f"  进度 {i}/{len(todo)}｜命中 {hit}")
        time.sleep(PAUSE)

    hit = 0
    for entry in entries:
        got = cache.get(entry["key"]) or {}
        if got:
            hit += 1
            entry["definition_source"] = got.get("source") or ""
            entry["definition_url"] = got.get("url") or ""
            entry["definition_extract"] = got.get("extract") or ""
        else:
            entry.setdefault("definition_source", "")
            entry.setdefault("definition_url", "")
            entry.setdefault("definition_extract", "")
    ENTRIES.write_text(json.dumps(entries, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    print(f"已回写 {ENTRIES}")
    print(f"  百科释义命中 {hit} / {len(entries)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
