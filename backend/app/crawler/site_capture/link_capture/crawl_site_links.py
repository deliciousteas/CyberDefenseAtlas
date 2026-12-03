"""采集已通过可访问性检查的网站入口页面中的站内一层链接。"""
from urllib.parse import urlsplit

import scrapy
from scrapy.http import HtmlResponse

from backend.app.crawler.shared.web_access.normalize_urls import normalize_url
from backend.app.crawler.site_capture.site_input.check_site_accessibility import is_site_accessible


class SiteLinkSpider(scrapy.Spider):
    """只发现一层链接，不再次筛选网站清单或跟随子页面。"""

    name = 'crawl_site_links'

    def __init__(self, entries, results, blocked_hosts=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.entries = entries
        self.results = results
        self.blocked_hosts = blocked_hosts if blocked_hosts is not None else set()

    async def start(self):
        for site in self.entries:
            yield self.make_request(site['url'])

    def make_request(self, url):
        return scrapy.Request(
            url, callback=self.parse_response, errback=self.request_failed,
            meta={'entry_url': url, 'site_host': urlsplit(url).hostname},
            dont_filter=True,
        )

    def request_failed(self, failure):
        entry = failure.request.meta['entry_url']
        self.results[entry]['error'] = f'discovery: {failure.getErrorMessage()[:250]}'
        self.logger.warning('链接采集失败: %s: %s', entry, self.results[entry]['error'])

    def parse_response(self, response):
        result = self.results[response.meta['entry_url']]
        if response.status in (403, 429):
            self.blocked_hosts.add(response.meta['site_host'])
        if not is_site_accessible(response):
            result['error'] = f'链接发现 HTTP {response.status}'
            return
        if not isinstance(response, HtmlResponse):
            result['error'] = '入口可访问，但响应不是 HTML 页面'
            return
        source = normalize_url(response.url)
        host = urlsplit(response.url).hostname
        targets = set()
        for href in response.css('a::attr(href)').getall():
            if not href.strip() or href.strip().startswith('#'):
                continue
            target = normalize_url(href, response.url)
            if target and urlsplit(target).hostname == host and target != source:
                targets.add(target)
        result['edges'] = [{'source': source, 'target': target} for target in sorted(targets)]
