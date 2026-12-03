"""基于关键词匹配的方法，讲页面分为设备页面和非设备页面，留下设备页面。
关键词： product 或 products """
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote



HERE = Path(__file__).resolve().parent
import sys
REPOSITORY_ROOT = next(parent for parent in HERE.parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
from backend.app.crawler.site_capture.result_processing.site_links.capture_paths import default_capture_input
DEFAULT_INPUT = default_capture_input()
DEFAULT_OUTPUT = HERE / 'results' / 'selected_product_url_pages.json'
PRODUCT_WORD_PATTERN = re.compile(r'(?<![a-z0-9])products?(?![a-z0-9])', re.IGNORECASE)


def is_product_url(url):
    """ URL 中匹配 product 或 products关键词"""
    return isinstance(url, str) and bool(PRODUCT_WORD_PATTERN.search(unquote(url)))


def filter_product_edges(crawl_result):
    """遍历所有网站，保留目标 URL 匹配 product 或 products 的超链接。"""
    sites = crawl_result.get('sites')
    if not isinstance(sites, list):
        raise ValueError('输入 JSON 缺少 sites 列表')

    filtered_sites = []
    entry_sites = 0
    input_edges = 0
    product_pages = 0
    for index, site in enumerate(sites):
        if not isinstance(site, dict) or not isinstance(site.get('edges'), list):
            raise ValueError(f'第 {index + 1} 个网站缺少有效的 edges 列表')
        if site.get('accessible') is True:
            entry_sites += 1
        edges = site['edges']
        for edge in edges:
            if not isinstance(edge, dict) or not isinstance(edge.get('target'), str):
                raise ValueError(f'第 {index + 1} 个网站包含无效的链接关系')
        selected = [edge['target'] for edge in edges if is_product_url(edge['target'])]
        input_edges += len(edges)
        product_pages += len(selected)
        if selected:
            filtered_site = {key: value for key, value in site.items() if key not in ('final_url', 'edges')}
            filtered_site['edges'] = selected
            filtered_sites.append(filtered_site)

    return {
        'summary': {
            'entry_sites': entry_sites,
            'entry_sites_edges': input_edges,
            'product_site_pages_num': product_pages,
            'no_product_site_pages_num': input_edges - product_pages,
            'matching_rule': '基于product、products关键词匹配URL地址',
        },
        'sites': filtered_sites,
    }


def save_json(result, output_path):
    """保存结果"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n',
                                         dir=output_path.parent, prefix='.product_edges_',
                                         suffix='.tmp', delete=False) as output_file:
            temporary_path = output_file.name
            json.dump(result, output_file, ensure_ascii=False, indent=2)
            output_file.write('\n')
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def main():
    """读取网站链接 JSON，筛选 product 网址并保存结果。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT, help='网站一层链接 JSON')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='筛选结果 JSON')
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('输出文件不能与输入文件相同')
    crawl_result = json.loads(args.input.read_text(encoding='utf-8-sig'))
    result = filter_product_edges(crawl_result)
    save_json(result, args.output)
    print('筛选完成:', result['summary'])
    print('输出文件:', args.output)


if __name__ == '__main__':
    main()
