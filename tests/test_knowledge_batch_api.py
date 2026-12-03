import json
import copy
import tempfile
import threading
import unittest
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from backend.app.knowledge_base.ontology.build_ontology_graph import build_graph
from backend.app.knowledge_base.query_service.handle_knowledge_requests import KnowledgeHandler
from backend.app.knowledge_base.query_service.query_knowledge_graph import KnowledgeStore


class KnowledgeBatchApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.identifier = '0008d3db-817b-4670-bafe-f9ffceb7295d'
        self.taxonomy = {'classes': [
            {'id': 'first', 'name': '示例一级1设备', 'level': 1, 'parent_id': None, 'definition': '一级'},
            {'id': 'second', 'name': '示例二级1设备', 'level': 2, 'parent_id': 'first', 'definition': '二级'},
        ], 'capabilities': []}
        self.evidence = self.root / 'evidence' / 'source.md'
        self.evidence.parent.mkdir()
        self.evidence.write_text('# 本地正文\n网络流量防护。', encoding='utf-8')
        self.device = {
            'name': '测试设备', 'device_form': '软件', 'region': '美国', 'vendor': '甲公司',
            'device_specs': '网络防御软件。',
            'metadata': {'device_id': self.identifier, 'confidence': '高',
                         'sources': [{'record_id': '0', 'url': 'https://example.com/device',
                                      'markdown_file': 'evidence/source.md', 'description': '测试来源', 'confidence': '高'}],
                         'cve_search': {'status': 'not_matched'}},
            'classification': {'category': None, 'capability': []}, 'cve': [],
        }
        self.batch = self.root / 'batch'
        self.batch.mkdir()
        graph_path = self.batch / 'knowledge.ttl'
        graph_path.write_text(build_graph(self.taxonomy, [self.device]).serialize(format='turtle'), encoding='utf-8')
        (self.batch / 'evidence').mkdir()
        (self.batch / 'evidence' / 'source.md').write_text('# 本地正文\n网络流量防护。', encoding='utf-8')
        self.store = KnowledgeStore(graph_path, self.taxonomy)
        handler = type('TestKnowledgeHandler', (KnowledgeHandler,), {'store': self.store})
        handler.log_message = lambda *args: None
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(self.root)))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temporary.cleanup()

    def test_filters_new_device_fields(self):
        self.assertEqual(len(self.store.records(region='美国')), 1)
        self.assertEqual(len(self.store.records(device_form='软件')), 1)
        self.assertEqual(len(self.store.records(cve_status='not_matched')), 1)
        self.assertEqual(len(self.store.records(region='台湾')), 0)

    def test_source_text_endpoint_and_missing_source(self):
        with urlopen(self.base + f'/api/devices/{self.identifier}/sources/0/content') as response:
            result = json.load(response)
        self.assertIn('网络流量防护', result['content'])
        with self.assertRaises(HTTPError):
            urlopen(self.base + f'/api/devices/{self.identifier}/sources/missing/content')

    def test_source_path_cannot_escape_batch(self):
        unsafe = copy.deepcopy(self.device)
        unsafe['metadata']['sources'][0]['markdown_file'] = '../outside.md'
        graph_path = self.root / 'unsafe.ttl'
        graph_path.write_text(build_graph(self.taxonomy, [unsafe]).serialize(format='turtle'), encoding='utf-8')
        store = KnowledgeStore(graph_path, self.taxonomy)
        with self.assertRaises(ValueError):
            store.source_content(self.identifier, '0')


if __name__ == '__main__':
    unittest.main()
