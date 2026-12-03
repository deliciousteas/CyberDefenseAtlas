"""约束重定向和 robots 异常，避免意外请求站外地址。"""
from urllib.parse import urljoin, urlsplit
from scrapy.downloadermiddlewares.robotstxt import RobotsTxtMiddleware
from scrapy.exceptions import IgnoreRequest


class ConservativeRobotsMiddleware(RobotsTxtMiddleware):
    """robots 无法获取时暂停采集，不把未知状态视为允许。"""
    def process_request_2(self, parser, request):
        if parser is None:
            raise IgnoreRequest('robots.txt unavailable')
        return super().process_request_2(parser, request)

    async def _parse_robots(self, response, netloc, request):
        if response.status >= 500 or response.status in (401, 403, 429):
            class DenyAll:
                def allowed(self, url, user_agent):
                    return False
            waiting = self._parsers[netloc]
            self._parsers[netloc] = DenyAll()
            waiting.callback(self._parsers[netloc])
            self.crawler.stats.inc_value('robotstxt/unavailable_status')
            return
        await super()._parse_robots(response, netloc, request)


class RedirectBoundaryMiddleware:
    """站外跳转只记录为未访问，不向站外发送请求。"""
    @classmethod
    def from_crawler(cls, crawler):
        instance = cls()
        instance.crawler = crawler
        return instance

    def process_request(self, request):
        if request.meta.get('site_host') in self.crawler.spider.blocked_hosts:
            raise IgnoreRequest('host stopped after HTTP 403 or 429')

    def process_response(self, request, response):
        if response.status in (301, 302, 303, 307, 308) and response.headers.get('Location'):
            target = urljoin(response.url, response.headers['Location'].decode('latin-1'))
            if urlsplit(target).hostname != request.meta.get('site_host', urlsplit(request.url).hostname):
                request.meta['dont_redirect'] = True
        return response
