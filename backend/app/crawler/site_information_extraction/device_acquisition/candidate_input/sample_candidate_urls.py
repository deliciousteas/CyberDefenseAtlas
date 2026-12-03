"""可复现地跨网站抽取真实候选链接，不访问网站。"""
import random
from urllib.parse import urlsplit

from backend.app.crawler.shared.web_access.normalize_urls import normalize_url
from backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.filter_non_html_redirects import is_non_html_url


def sample_candidate_urls(sites, site_count=10, pages_per_site=5, seed=42):
    buckets = {}
    for site in sites:
        host = urlsplit(site['entry']).hostname
        bucket = buckets.setdefault(host, {'name':site.get('name',''), 'entry':site['entry'], 'links':{}})
        for edge in site['edges']:
            target = normalize_url(edge['target'])
            if target and urlsplit(target).hostname == host and not is_non_html_url(target):
                bucket['links'].setdefault(target, {'source':edge.get('source',site['entry']), 'target':target})
    eligible = [buckets[host] for host in sorted(buckets) if len(buckets[host]['links']) >= pages_per_site]
    if site_count < 1 or pages_per_site < 1 or len(eligible) < site_count:
        raise ValueError(f'Not enough eligible websites for {site_count} × {pages_per_site} URLs')
    rng = random.Random(seed)
    selected = []
    for site in sorted(rng.sample(eligible, site_count), key=lambda item:item['entry']):
        links = [site['links'][url] for url in sorted(site['links'])]
        selected.append({'name':site['name'], 'entry':site['entry'], 'edges':sorted(rng.sample(links,pages_per_site),key=lambda item:item['target'])})
    return selected
