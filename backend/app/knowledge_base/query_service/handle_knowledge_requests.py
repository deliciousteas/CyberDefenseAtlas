
"""只读本地 API 与 Vue3 静态资源服务，不接受任意 SPARQL 或模型指令。"""
import argparse
import json
from functools import partial
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from backend.app.knowledge_base.query_service.query_knowledge_graph import KnowledgeStore
from backend.app.knowledge_base.query_service.exploration import aggregate
from backend.app.shared.project_rules import REPOSITORY_ROOT


class KnowledgeHandler(SimpleHTTPRequestHandler):
    store = None

    def send_json(self, payload, status=200):
        encoded = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(encoded)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed = urlsplit(self.path)
        if not parsed.path.startswith('/api/'):
            return super().do_GET()
        params = {key: values[0] for key, values in parse_qs(parsed.query).items()}
        try:
            if parsed.path == '/api/exploration':
                if set(params) - {'category_id', 'region', 'device_form', 'manufacturer'}:
                    raise ValueError('未知筛选字段')
                return self.send_json(aggregate(self.store.records(**params)))
            if parsed.path == '/api/taxonomy':
                records = self.store.records()
                catalog = json.loads(json.dumps(self.store.taxonomy))
                for item in catalog['classes']:
                    children = {entry['id'] for entry in catalog['classes'] if entry['parent_id'] == item['id']}
                    accepted = children | {item['id']}
                    item['count'] = sum(device['category_id'] in accepted for device in records)
                    item['approved_count'] = sum(device['category_id'] in accepted and device['review_status'] == 'approved' for device in records)
                catalog['total_devices'] = len(records)
                catalog['unclassified_count'] = sum(not item['category_id'] for item in records)
                catalog['manufacturers'] = sorted({item['manufacturer'] for item in records})
                catalog['regions'] = sorted({item['region'] for item in records if item.get('region')})
                catalog['device_forms'] = sorted({item['device_form'] for item in records if item.get('device_form')})
                return self.send_json(catalog)
            if parsed.path == '/api/devices':
                page = int(params.pop('page', '1'))
                page_size = int(params.pop('page_size', '20'))
                if page < 1 or not 1 <= page_size <= 100:
                    raise ValueError('分页范围错误')
                if set(params) - {'category_id', 'manufacturer', 'capability_id', 'cve_id', 'query', 'review_status', 'region', 'device_form', 'cve_status'}:
                    raise ValueError('未知筛选字段')
                records = self.store.records(**params)
                start = (page - 1) * page_size
                items = []
                for record in records[start:start + page_size]:
                    summary = {key: record[key] for key in ('device_id', 'name', 'manufacturer',
                               'category_id', 'review_status', 'classification_status')}
                    summary['vendor'] = record.get('vendor') or record.get('manufacturer')
                    summary['device_form'] = record.get('device_form')
                    summary['region'] = record.get('region')
                    summary['cve_search'] = record.get('cve_search', {'status': 'not_matched'})
                    summary['device_specs'] = record.get('device_specs')
                    summary['metadata'] = {'device_id':record['device_id'], 'confidence':record.get('metadata',{}).get('confidence')}
                    summary['sources'] = [{'record_id': item['record_id']} for item in record['sources']]
                    summary['capabilities'] = [{'capability_id': item['capability_id']} for item in record['capabilities']]
                    summary['vulnerability_count'] = len(record['vulnerabilities'])
                    items.append(summary)
                return self.send_json({'total': len(records), 'page': page, 'page_size': page_size,
                                       'items': items})
            segments = parsed.path.strip('/').split('/')
            if len(segments) == 6 and segments[:2] == ['api', 'devices'] and segments[3] == 'sources' and segments[5] == 'content':
                result = self.store.source_content(segments[2], segments[4])
                return self.send_json(result if result else {'error': '来源正文不存在'}, 200 if result else 404)
            if len(segments) in (3, 4) and segments[:2] == ['api', 'devices']:
                if len(segments) == 4 and segments[3] != 'relations':
                    return self.send_json({'error': '接口不存在'}, 404)
                result = self.store.relations(segments[2]) if len(segments) == 4 else self.store.detail(segments[2])
                return self.send_json(result if result else {'error': '设备不存在'}, 200 if result else 404)
            return self.send_json({'error': '接口不存在'}, 404)
        except (ValueError, TypeError):
            self.send_json({'error': '请求参数不正确'}, 400)
