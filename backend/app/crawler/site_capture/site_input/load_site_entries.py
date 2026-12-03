"""读取并验证网站入口。"""
import re
from urllib.parse import urlsplit
import yaml
from backend.app.crawler.shared.web_access.normalize_urls import normalize_url


def load_sites(path, limit=None):
    """读取网站卡片，过滤格式无效的入口并按完整网址去重。"""
    config = yaml.safe_load(path.read_text(encoding='utf-8-sig'))
    if not isinstance(config, dict) or not isinstance(config.get('sites'), list):
        raise ValueError('sites.yaml 必须包含 sites 列表')
    entries, seen, invalid = [], set(), []
    for site in config['sites']:
        if not isinstance(site, dict):
            invalid.append({'name': '', 'url': '', 'reason': '网站卡片不是对象'})
            continue
        raw = site.get('url')
        if not isinstance(raw, str) or re.search(r'[\s；，<>]', raw) or re.search(r';\s*https?://', raw, re.I):
            invalid.append({'name': site.get('name', ''), 'url': str(raw), 'reason': '网址格式无效或包含多个网址'})
            continue
        url = normalize_url(raw)
        if not url or re.search(r'[;，；]', urlsplit(url).netloc):
            invalid.append({'name': site.get('name', ''), 'url': raw, 'reason': '网址格式无效'})
            continue
        if url in seen:
            continue
        seen.add(url)
        entries.append({'name': str(site.get('name') or ''), 'url': url})
        if limit is not None and len(entries) >= limit:
            break
    return entries, invalid
