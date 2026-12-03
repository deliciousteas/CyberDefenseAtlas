from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from backend.app.shared.project_paths import REPOSITORY_ROOT, CONFIG_DIRECTORY, SITE_REFERENCE_DIRECTORY
"""汇总政府、相关资料中的厂商，并并发核验其官方网站。"""

import csv
import os
import re
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path


BASE_DIR = SITE_REFERENCE_DIRECTORY/"data/government and military"
OUTPUT_MD = BASE_DIR / "all_gov_mil_company_websites.md"
MAX_WORKERS = 500
MAX_COMPANIES = None  # 调试时可改为正整数；None 表示全部处理。


SOURCE_FILES = [
    ("USA/Vertical media/USA - defense companies magnate.md", "Company Name"),
    ("USA/Purchase marketplace/CSFC -product-2026-11-18.md", "Vendor Name"),
    ("USA/Purchase marketplace/FIPS140-3 cryptographic module -2026-11-18.md", "Vendor Name 供应商名称"),
    ("USA/Purchase marketplace/FedRAMP - products+2026-11-18.csv", "Csp"),
    ("USA/Purchase marketplace/NIAP - PCL_Export_Certified_November_18_2026.csv", "Vendor"),
    ("TW/Vertical media/TW_gonermment_ithome.md", "公司名称"),
    ("TW/Purchase marketplace/TW_goverment_purchase_from_tissa.md", "公司名称"),
    ("TW/Purchase marketplace/TW_goverment_purchase_from_gsmarket.md", "公司名称"),
]


def split_markdown_row(line):
    """按未转义的竖线拆分 Markdown 表格，保留单元格内的竖线。"""
    line = line.strip()
    if not line.startswith("|"):
        raise ValueError("Markdown 表格行必须以竖线开头")
    cells, current, index = [], [], 1
    while index < len(line):
        char = line[index]
        if char == "\\" and index + 1 < len(line) and line[index + 1] == "|":
            current.append("|")
            index += 2
            continue
        if char == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        index += 1
    if current:
        cells.append("".join(current).strip())
    return cells


def read_markdown_names(path, column):
    """查找指定表头，逐行提取 Markdown 表格中的厂商名称。"""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    header_index = None
    for index, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        header = split_markdown_row(line)
        if column in header:
            header_index = index
            column_index = header.index(column)
            break
    if header_index is None:
        raise ValueError(f"{path} 缺少指定列：{column}")
    for line in lines[header_index + 1:]:
        if not line.strip().startswith("|"):
            continue
        cells = split_markdown_row(line)
        if all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell) for cell in cells):
            continue
        if column_index >= len(cells):
            raise ValueError(f"{path} 的表格行缺少 {column} 列：{line[:120]}")
        yield cells[column_index]


def read_csv_names(path, column):
    """根据 CSV 表头读取厂商名称，支持带引号和逗号的字段。"""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or column not in reader.fieldnames:
            raise ValueError(f"{path} 缺少指定列：{column}")
        for row in reader:
            yield row.get(column) or ""


def collect_companies():
    """合并八份资料中的厂商；忽略空值，并保留每家厂商的所有来源。"""
    companies = {}
    source_counts = []
    for relative_name, column in SOURCE_FILES:
        path = BASE_DIR / relative_name
        if not path.is_file():
            raise FileNotFoundError(f"输入文件不存在：{path}")
        names = read_csv_names(path, column) if path.suffix.lower() == ".csv" else read_markdown_names(path, column)
        count = 0
        for raw_name in names:
            name = re.sub(r"\s+", " ", raw_name).strip()
            if not name:
                continue
            count += 1
            key = name.casefold()
            if key not in companies:
                companies[key] = {"name": name, "sources": []}
            if relative_name not in companies[key]["sources"]:
                companies[key]["sources"].append(relative_name)
        source_counts.append((relative_name, count))
    return list(companies.values()), source_counts


def load_company_verifier():
    """加载现有公司核验模块，复用其模型配置、提示词、联网搜索和重试逻辑。"""
    from backend.tools.site_discovery import verify_company_websites
    return verify_company_websites


class HTMLTextExtractor(HTMLParser):
    """保留 HTML 中的文字，在表格单元格及块元素之间插入空格。"""

    BLOCK_TAGS = {"table", "thead", "tbody", "tfoot", "tr", "td", "th", "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href.startswith(("http://", "https://")):
                self.links.append(href)
        if tag in self.BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        self.parts.append(data)


def clean_html(value):
    """递归清除模型输出的 HTML 标签，保留文字及原有字段结构。"""
    if isinstance(value, dict):
        result = {key: clean_html(item) for key, item in value.items()}
        website = value.get("official_website")
        if isinstance(website, str) and re.search(r"<\s*a(?:\s|>)", website, re.I):
            parser = HTMLTextExtractor()
            parser.feed(website)
            parser.close()
            if parser.links:
                result["official_website"] = parser.links[0]
        return result
    if isinstance(value, list):
        return [clean_html(item) for item in value]
    if not isinstance(value, str) or not re.search(r"<\s*/?\s*[A-Za-z][\w:-]*(?:\s[^<>]*?)?\s*/?>", value):
        return value
    parser = HTMLTextExtractor()
    parser.feed(value)
    parser.close()
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def verify_company(company_name, module):
    """调用现有模型和解析逻辑；在字段归一化之前清除模型返回的 HTML。"""
    print(f"\n开始核验: {company_name}", flush=True)
    for attempt in range(1, module.MAX_RETRIES + 1):
        message = module.call_deepseek(company_name)
        sources = clean_html(module.collect_search_sources(message))
        try:
            raw_result = clean_html(module.parse_model_json(message.get("content", "")))
            break
        except ValueError as exc:
            print(f"[{company_name}] 模型 JSON 解析失败 ({attempt}/{module.MAX_RETRIES}): {exc}", flush=True)
            print(f"模型结束原因: {message.get('_finish_reason')}", flush=True)
            print(f"模型原始文本: {message.get('content')!r}", flush=True)
            if attempt < module.MAX_RETRIES:
                time.sleep(module.REQUEST_DELAY_SECONDS)
                continue
            raw_result = {
                "matched_entity": "无法确认", "official_website": "Not Found",
                "evidence_summary": "模型多次未返回有效 JSON。", "status": "低置信度",
                "reason": "需要人工检查模型原始回答。",
            }
    return module.normalize_result(company_name, raw_result, sources)


def save_results(results, module, total):
    """主线程按输入顺序原子保存结果，避免并发写入或部分文件。"""
    lines = [
        "# Government and Military Supplier Website Verification", "",
        f"Processed Companies: {len(results)} / {total}", "",
        "| Company Name | Source Files | Matched Entity | Official Website | Verification Evidence | Status (Score) | Need Manual Review |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in results:
        result = item["result"]
        name = module.escape_markdown(result["company_name"])
        sources = "；".join(module.escape_markdown(source) for source in item["sources"])
        entity = module.escape_markdown(result["matched_entity"])
        website = module.escape_markdown(result["official_website"])
        evidence = module.format_evidence(result).replace("<br>", "；")
        status = f"{result['status']}({result['score']})"
        review = "Yes" if result["manual_review"] else "No"
        lines.append(f"| {name} | {sources} | {entity} | {website} | {evidence} | {status} | {review} |")
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=OUTPUT_MD.parent, delete=False, prefix=".gov_mil_", suffix=".tmp") as file:
            temp_path = Path(file.name)
            file.write("\n".join(lines) + "\n")
        os.replace(temp_path, OUTPUT_MD)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def main():
    """读取和合并名称，使用线程池核验，并逐条保存结果及错误。"""
    companies, counts = collect_companies()
    for source, count in counts:
        print(f"来源 {source}: {count} 条非空名称", flush=True)
    if MAX_COMPANIES is not None:
        companies = companies[:MAX_COMPANIES]
    if not companies:
        raise ValueError("没有读取到厂商名称")
    module = load_company_verifier()
    total = len(companies)
    print(f"去重后待核验: {total}；最大并发: {MAX_WORKERS}", flush=True)
    results = {}
    errors = Counter()
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(verify_company, item["name"], module): (i, item) for i, item in enumerate(companies)}
        for future in as_completed(futures):
            index, company = futures[future]
            try:
                result = future.result()
                if result.get("evidence_summary") == "模型多次未返回有效 JSON。":
                    errors["JSON 解析失败"] += 1
            except Exception as exc:
                if isinstance(exc, module.requests.Timeout):
                    category = "请求超时"
                elif isinstance(exc, module.requests.ConnectionError):
                    category = "连接错误"
                elif isinstance(exc, module.requests.HTTPError):
                    code = exc.response.status_code if exc.response is not None else "未知"
                    category = f"HTTP {code}"
                else:
                    category = type(exc).__name__
                errors[category] += 1
                print(f"[失败] {company['name']}: {category}", flush=True)
                result = module.normalize_result(company["name"], {
                    "matched_entity": "无法确认", "official_website": "Not Found",
                    "evidence_summary": f"请求失败：{category}。", "status": "低置信度",
                    "reason": "请求失败，需要重新核验。",
                }, [])
            results[index] = {"result": result, "sources": company["sources"]}
            save_results([results[i] for i in sorted(results)], module, total)
            print(f"[进度 {len(results)}/{total}] {company['name']} | {result['status']} | {result['official_website']} | {time.monotonic() - start:.1f} 秒", flush=True)
    print(f"核验结束；最终失败统计: {dict(errors) if errors else '无'}", flush=True)
    print(f"输出文件: {OUTPUT_MD}", flush=True)


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
