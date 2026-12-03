"""Search official CVE records and verify CNA product names."""
import hashlib
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
import requests

RULE_VERSION = 'cna_product_phrase_v2'

def normalize_product_name(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())

def verify_product(record, product_name):
    if record.get('cveMetadata', {}).get('state') != 'PUBLISHED':
        return None, 'not_published'
    needle = normalize_product_name(product_name)
    matches = []
    for index, item in enumerate(record.get('containers', {}).get('cna', {}).get('affected', [])):
        product = normalize_product_name(item.get('product', ''))
        if needle and re.search(r'(?<!\w)' + re.escape(needle) + r'(?!\w)', product):
            matches.append({'path': f'containers.cna.affected[{index}]', 'product': item['product'], 'affected': item})
    if not matches:
        return None, 'no_product_match'
    from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.format_cve_record import format_cve
    return format_cve(record, matches), None

class CveSearcher:
    def __init__(self, cache_dir, session=None, delay=1, endpoint=None, refresh=False):
        self.endpoint = endpoint or os.environ.get('CVE_SEARCH_ENDPOINT', 'https://search.cve.org/search')
        self.cache_dir = cache_dir / RULE_VERSION
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = session or requests.Session()
        self.delay = delay
        self.refresh = refresh
        self.last_result = {}

    @staticmethod
    def validate_response(payload):
        if not isinstance(payload, dict) or not isinstance(payload.get('records'), list):
            raise ValueError('Invalid CVE API response')
        pagination = payload.get('pagination')
        if not isinstance(pagination, dict) or type(pagination.get('totalPages')) is not int or pagination['totalPages'] < 0:
            raise ValueError('Invalid pagination')
        if not isinstance(payload.get('warnings', []), list) or payload.get('status', 'ok') != 'ok':
            raise ValueError('Invalid CVE response status')

    def search(self, device):
        query = device['name']
        responses, found = [], {}
        timestamp = datetime.now(timezone.utc).isoformat()
        self.last_result = {'query':query,'source':self.endpoint,'retrieved_at':timestamp,'attempted':True,'completed':False}
        bypass_cache = self.refresh or device.get('_retry_incomplete',False) or device.get('cve_search', {}).get('status') == 'incomplete'
        try:
            page = 1
            incomplete = False
            while True:
                body = {'keywordSearch': query, 'noRejected': True, 'scope': 'CNA_ONLY', 'resultsPerPage': 100, 'pageNumber': page}
                key = hashlib.sha256(json.dumps([self.endpoint, body], sort_keys=True).encode()).hexdigest()
                path = self.cache_dir / (key + '.json')
                payload = None
                if path.exists() and not bypass_cache:
                    try:
                        candidate = json.loads(path.read_text(encoding='utf-8'))
                        self.validate_response(candidate)
                        if not candidate.get('warnings') and candidate['pagination'].get('totalIsExact') is not False:
                            payload = candidate
                    except (ValueError, KeyError, TypeError):
                        pass
                if payload is None:
                    time.sleep(self.delay)
                    response = self.session.post(self.endpoint, json=body, timeout=60)
                    response.raise_for_status()
                    payload = response.json()
                    self.validate_response(payload)
                    temporary = path.with_suffix('.tmp')
                    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
                    temporary.replace(path)
                responses.append(payload)
                for record in payload['records']:
                    item, reason = verify_product(record, query)
                    if item:
                        found[item['cve_id']] = item
                pagination = payload['pagination']
                incomplete = incomplete or bool(payload.get('warnings')) or pagination.get('totalIsExact') is False
                if page >= pagination['totalPages']:
                    break
                if not payload['records'] or page * 100 >= 10000:
                    incomplete = True
                    break
                page += 1
            device['vulnerabilities'] = list(found.values())
            device['cve_search'] = {'status':'matched' if found else 'not_matched'}
            self.last_result.update(completed=not incomplete,warnings=[w for p in responses for w in p.get('warnings',[])])
        except (requests.RequestException, OSError, ValueError, KeyError, TypeError) as exc:
            previous={item['cve_id']:item for item in device.get('vulnerabilities',[])}
            device['vulnerabilities']=list((previous|found).values())
            device['cve_search'] = {'status':'matched' if device.get('vulnerabilities') else 'not_matched'}
            self.last_result['error_type'] = type(exc).__name__
        return device
