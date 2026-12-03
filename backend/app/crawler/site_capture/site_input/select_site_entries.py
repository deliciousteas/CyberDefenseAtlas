import yaml
from urllib.parse import urlsplit
from backend.app.crawler.shared.web_access.normalize_urls import normalize_url

def select_entries(path, limit):
    config = yaml.safe_load(path.read_text(encoding='utf-8'))
    entries = {}
    for site in config['sites']:
        url = normalize_url(site['url'])
        if not url:
            continue
        host = urlsplit(url).hostname
        if host not in entries or len(site['url']) < len(entries[host]['url']):
            entries[host] = site
    return list(entries.values())[:limit]
