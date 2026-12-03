"""官网地址优先；使用 Scrapy 下载辅助页面，IP 服务在线程内查询。"""
import asyncio
import ipaddress
import json
import socket
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin
import requests
from scrapy import Request
from scrapy.http import HtmlResponse

from backend.app.crawler.site_information_extraction.device_acquisition.content_extraction.extract_webpage_markdown import extract_webpage_markdown as extract_text

class WebsiteRegionResolver:
    def __init__(self, crawler, extractor, cache_dir, session=None):
        self.crawler, self.extractor = crawler, extractor
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = session or requests.Session()
        self.locks, self.cache = {}, {}
        self.ip_lock = asyncio.Lock()

    async def resolve(self, entry, page_url, text):
        host = urlsplit(entry).hostname
        async with self.locks.setdefault(host, asyncio.Lock()):
            cached = self.cache.get(host)
            if cached and cached['method'] == 'vendor_page':
                return cached
            evidence = await self.extractor.inspect_location(page_url, text)
            if not evidence and cached:
                return cached
            homepage = None
            if not evidence:
                candidates = [entry]
                visited = set()
                while candidates and len(visited) < 4:
                    url = candidates.pop(0)
                    if url in visited or urlsplit(url).hostname != host:
                        continue
                    visited.add(url)
                    try:
                        response = await self.crawler.engine.download_async(Request(url, meta={'site_host': host}, dont_filter=True))
                        if not isinstance(response, HtmlResponse) or not 200 <= response.status < 300:
                            continue
                        body = extract_text(response.text, response.url)
                        evidence = await self.extractor.inspect_location(response.url, body)
                        if evidence:
                            break
                        if homepage is None:
                            homepage = response
                            links = response.css('a')
                            for link in links:
                                href = link.attrib.get('href', '')
                                label = (''.join(link.css('::text').getall()) + ' ' + href).casefold()
                                target = urljoin(response.url, href)
                                if any(word in label for word in ('about','contact','location','关于','關於','联系','聯絡')) and urlsplit(target).scheme in ('http','https') and urlsplit(target).hostname == host and target not in candidates and target not in visited:
                                    candidates.append(target)
                            candidates = candidates[:3]
                    except Exception:
                        continue
            if not evidence:
                async with self.ip_lock:
                    evidence = await asyncio.to_thread(self.lookup_ip, host)
                    await asyncio.sleep(1)
            if not evidence:
                evidence = {'region':'美国', 'method':'assumed_us', 'source':None, 'quote':None,
                            'ip':None, 'queried_at':datetime.now(timezone.utc).isoformat(),
                            'reason':'未获得实体地址或 IP 地区证据，按项目约定默认美国'}
            if evidence:
                self.cache[host] = evidence
            return evidence

    def lookup_ip(self, host):
        import hashlib
        try:
            addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, None) if ipaddress.ip_address(item[4][0]).is_global})
            if not addresses:
                return None
            results = []
            for ip in addresses:
                path = self.cache_dir / (hashlib.sha256(ip.encode()).hexdigest() + '.json')
                endpoint = 'https://ipwho.is/' + ip
                if path.exists():
                    payload = json.loads(path.read_text(encoding='utf-8'))
                else:
                    response = self.session.get(endpoint, timeout=15)
                    response.raise_for_status()
                    payload = response.json()
                    if payload.get('success') is not True:
                        return None
                    path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
                region = {'US':'美国','TW':'台湾'}.get(payload.get('country_code'))
                if not region:
                    if not payload.get('country_code'):
                        return None
                    return {'region':None,'method':'website_ip','source':endpoint,'ip':ip,
                            'quote':None,'reason':'out_of_scope','country_code':payload.get('country_code')}
                results.append({'region': region, 'method':'website_ip', 'source':endpoint, 'quote':None, 'ip':ip, 'queried_at':datetime.now(timezone.utc).isoformat()})
            if len({item['region'] for item in results}) != 1:
                return {'region':None,'method':'website_ip','reason':'conflicting_evidence','addresses':addresses}
            evidence = results[0]
            evidence['addresses'] = addresses
            return evidence
        except (OSError, ValueError, requests.RequestException):
            return None
