"""读取有效入口的 HTTP 状态，为链接采集筛选可访问网站。"""
from urllib.parse import urlsplit

import scrapy


def is_site_accessible(response):
    """最终响应为 2xx 时可访问；网络失败由 errorback 单独记录。"""
    return 200 <= response.status < 300


class SiteAccessibilitySpider(scrapy.Spider):
    """仅检查网站可访问性，不提取页面链接。"""

    name = 'check_site_accessibility'

    def __init__(self, entries, results, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.entries = entries
        self.results = results
        self.accessible_sites = []
        self.blocked_hosts = set()
        self.checked_count = 0
        for entry in entries:
            results[entry['url']] = {
                'name': entry['name'], 'entry': entry['url'], 'accessible': False,
                'accessibility_status': None, 'final_url': None, 'edges': [], 'error': None,
            }

    async def start(self):
        for site in self.entries:
            yield self.make_request(site['url'])

    def make_request(self, url):
        return scrapy.Request(
            url, callback=self.parse_response, errback=self.request_failed,
            meta={'entry_url': url, 'site_host': urlsplit(url).hostname},
            dont_filter=True,
        )

    def parse_response(self, response):
        result = self.results[response.meta['entry_url']]
        if response.status in (403, 429):
            self.blocked_hosts.add(response.meta['site_host'])
        result['accessibility_status'] = response.status
        result['final_url'] = response.url
        result['accessible'] = is_site_accessible(response)
        if result['accessible']:
            result['error'] = None
            self.accessible_sites.append({'name': result['name'], 'url': result['entry']})
        else:
            result['error'] = f'可访问性检查 HTTP {response.status}'
        self.checked_count += 1
        self.print_check_progress()

    def request_failed(self, failure):
        entry = failure.request.meta['entry_url']
        self.results[entry]['error'] = f'accessibility: {failure.getErrorMessage()[:250]}'
        self.checked_count += 1
        self.print_check_progress()
        self.logger.warning('入口请求失败: %s: %s', entry, self.results[entry]['error'])

    def print_check_progress(self):
        if self.checked_count % 50 == 0 or self.checked_count == len(self.entries):
            print(f'可访问性检查: {self.checked_count}/{len(self.entries)}；可访问: {len(self.accessible_sites)}', flush=True)
