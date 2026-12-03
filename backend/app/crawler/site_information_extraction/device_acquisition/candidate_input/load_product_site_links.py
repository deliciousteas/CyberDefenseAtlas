"""读取网站一跳超链接，构建以公司为单位的初始队列。"""
import json
from urllib.parse import urlsplit


def load_product_site_links(input_path, max_sites):
    """读取每个网站的target；不改变输入文件。"""
    input_content = json.loads(input_path.read_text(encoding='utf-8-sig'))
    sites = input_content.get('sites')
    if not isinstance(sites, list):
        raise ValueError('输入文件必须包含 sites 列表')
    selected = []
    for site in sites:
        if not isinstance(site, dict) or not isinstance(site.get('edges'), list):
            raise ValueError('网站记录缺少 edges 列表')
        if not site['edges']:
            continue
        entry = site.get('entry')
        if not isinstance(entry, str) or not urlsplit(entry).hostname:
            raise ValueError('含有链接的网站缺少有效 entry')
        links = []
        for edge in site['edges']:
            if isinstance(edge, str):
                links.append({'source': entry, 'target': edge})
            elif isinstance(edge, dict) and isinstance(edge.get('target'), str):
                links.append(edge)
            else:
                raise ValueError('edges 必须包含 URL 字符串或有效的链接记录')
        selected.append({**site, 'edges': links})
        if max_sites and len(selected) >= max_sites:
            break
    if not selected:
        raise ValueError('输入文件没有待处理的链接')
    return selected
