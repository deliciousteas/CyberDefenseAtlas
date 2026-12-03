from importlib import import_module
"""运行：.venv/Scripts/python.exe -m unittest discover -s tests -v。"""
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
from unittest.mock import patch

import requests

from rdflib import RDF
classify_device = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence").classify_device
ClassificationSuggestion = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence").ClassificationSuggestion
migrate_directory = import_module("backend.app.knowledge_base.maintenance.migrate_device_forms").migrate_directory
parse_nvd_candidates = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.device_records.historical.read_nvd_records").parse_nvd_candidates
attach_cve_records = import_module("backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.attach_official_cve_records").attach_cve_records
normalize_devices = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.device_records.import_extracted_products").normalize_devices
read_device_evidence = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.device_records.import_extracted_products").read_device_evidence
KB = import_module("backend.app.knowledge_base.ontology.build_ontology_graph").KB
KnowledgeStore = import_module("backend.app.knowledge_base.query_service.query_knowledge_graph").KnowledgeStore
build_graph = import_module("backend.app.knowledge_base.ontology.build_ontology_graph").build_graph
from backend.app.shared.project_rules import load_project_rules
apply_reviews = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.review.apply_device_reviews").apply_reviews
KnowledgeHandler = import_module("backend.app.knowledge_base.serve_knowledge_base").KnowledgeHandler
load_taxonomy = import_module("backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.load_taxonomy_catalog").load_taxonomy


class KnowledgePipelineTest(unittest.TestCase):
    def test_only_software_and_hardware_forms_are_accepted(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            ClassificationSuggestion(category_id=None,category_evidence=None,reason='',capabilities=[],device_form='platform')

    def test_device_form_migration_preserves_audit_and_is_idempotent(self):
        self.device['device_form'] = 'platform'
        (self.root / 'devices.json').write_text(json.dumps(self.devices),encoding='utf-8')
        (self.root / 'taxonomy.json').write_text(json.dumps(self.taxonomy),encoding='utf-8')
        self.assertEqual(migrate_directory(self.root),1)
        self.assertEqual(migrate_directory(self.root),0)
        records=json.loads((self.root/'devices.json').read_text(encoding='utf-8'))
        self.assertIsNone(records[0]['device_form'])
        audit=json.loads((self.root/'device_form_migration.json').read_text(encoding='utf-8'))
        self.assertEqual(audit[0]['changes'][0]['previous_value'],'platform')

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.input_path = self.root / 'extraction.json'
        product = {'product_name': 'Guard', 'product_description': 'Filters malicious network traffic.'}
        self.input_path.write_text(json.dumps({'sites': [
            {'name': 'Vendor A', 'entry': 'https://a.example', 'pages': [
                {'url': 'https://a.example/product', 'processing_status': 'success', 'products': [product, product]},
                {'url': 'https://a.example/fail', 'processing_status': 'fetch_failed', 'products': []}]},
            {'name': 'Vendor B', 'entry': 'https://b.example', 'pages': [
                {'url': 'https://b.example/product', 'processing_status': 'success', 'products': [product]}]}]}), encoding='utf-8')
        self.devices, self.report = normalize_devices(self.input_path)
        self.taxonomy = load_taxonomy()
        self.device = self.devices[0]
        self.category = next(item for item in self.taxonomy['classes'] if item['level'] == 2)
        self.evidence = {'record_id': '0/0/0', 'quote': 'Filters malicious network traffic.'}

    def tearDown(self):
        self.temporary.cleanup()

    def test_accounting_stable_ids_and_vendor_boundaries(self):
        self.assertEqual(len(self.devices), 2)
        self.assertEqual(len(self.device['sources']), 2)
        self.assertEqual(self.report['product_mentions'], self.report['device_groups'] + self.report['merged_mentions'] + self.report['excluded_mentions'])
        again, _ = normalize_devices(self.input_path)
        self.assertEqual([d['device_id'] for d in self.devices], [d['device_id'] for d in again])
        self.assertEqual(self.report['page_statuses']['fetch_failed'], 1)

    def test_taxonomy_and_missing_rule_fail_closed(self):
        self.assertEqual(len(self.taxonomy['classes']), 32)
        self.assertEqual(sum(item['level'] == 1 for item in self.taxonomy['classes']), 6)
        self.assertEqual(len({item['id'] for item in self.taxonomy['capabilities']}), len(self.taxonomy['capabilities']))
        self.assertEqual(load_project_rules(self.root), load_project_rules())

    def test_evidence_path_boundary(self):
        self.device['sources'][0]['markdown_file'] = '../secret.txt'
        with self.assertRaises(ValueError):
            read_device_evidence(self.device, self.input_path)

    def test_model_schema_rules_and_exact_quote_validation(self):
        parent=next(c for c in self.taxonomy['classes'] if c['id']==self.category['parent_id'])
        evidence={'source_url':'https://a.example/product','quote':self.evidence['quote']}
        result = {'category':{'first_devices_class':parent['name'],'second_devices_class':self.category['name'],
                  'confidence':'高','classification_reason':'Primary purpose','evidence':evidence},
                  'capability':[{'capability_name':self.taxonomy['capabilities'][0]['name'],
                  'confidence':'高','classification_reason':'Source supports test capability.','evidence':copy.deepcopy(evidence)}]}

        class FakeClient:
            def chat(client, messages, **kwargs):
                self.assertIn('Public distribution rules', messages[0]['content'])
                self.assertIn('supplied source evidence', messages[0]['content'])
                return json.dumps(result)

        classify_device(self.device, read_device_evidence(self.device, self.input_path), self.taxonomy, FakeClient())
        self.assertEqual(self.device['review_status'], 'pending')
        self.assertEqual(len(self.device['rules_sha256']), 1)
        result['category']['evidence']['quote']='invented evidence'
        with self.assertRaises(ValueError):
            classify_device(self.device, read_device_evidence(self.device, self.input_path), self.taxonomy, FakeClient())

    def test_suggestions_are_not_class_facts_and_sparql_filters(self):
        self.device['category_id'] = self.category['id']
        graph = build_graph(self.taxonomy, self.devices)
        subject = KB[self.device['device_id']]
        self.assertNotIn((subject, RDF.type, KB[self.category['id']]), graph)
        path = self.root / 'knowledge.ttl'
        graph.serialize(path, format='turtle')
        store = KnowledgeStore(path, self.taxonomy)
        self.assertEqual(len(store.records(category_id=self.category['parent_id'])), 1)
        self.assertEqual(len(store.records(query='GUARD')), 2)
        self.assertEqual(len(store.records(category_id='" } UNION { ?s ?p ?o } #')), 0)
        self.assertIsNone(store.detail(self.device['device_id'])['version'])

    def test_review_requires_valid_source_evidence(self):
        review = {'device_id': self.device['device_id'], 'reviewer': 'test_reviewer',
                  'reviewed_at': '2026-11-25', 'category_id': self.category['id'],
                  'category_evidence': self.evidence, 'capabilities': []}
        evidence = {self.device['device_id']: read_device_evidence(self.device, self.input_path)}
        apply_reviews(self.devices, [review], self.taxonomy, evidence)
        graph = build_graph(self.taxonomy, self.devices)
        self.assertIn((KB[self.device['device_id']], RDF.type, KB[self.category['id']]), graph)
        review['category_evidence'] = {'record_id': 'no_such_record', 'quote': 'fake evidence'}
        with self.assertRaises(ValueError):
            apply_reviews(self.devices, [review], self.taxonomy, evidence)

    def test_nvd_candidates_unknown_version_and_rejected_records(self):
        payload = {'vulnerabilities': [{'cve': {'id': 'CVE-2026-1', 'metrics': {'cvssMetricV31': [{'source': 'A'}, {'source': 'B'}]}}},
                                       {'cve': {'id': 'CVE-2026-2', 'vulnStatus': 'Rejected'}}]}
        candidates = parse_nvd_candidates(payload)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]['association_status'], 'candidate')
        self.assertEqual(candidates[0]['version_assessment'], 'not_assessed')
        self.assertEqual(len(candidates[0]['metrics']['cvssMetricV31']), 2)

    def test_cve_official_snapshot_and_rejected_status(self):
        self.device['vulnerabilities'] = parse_nvd_candidates({'vulnerabilities': [{'cve': {'id': 'CVE-2026-1234'}}]})
        path = self.root / 'cves/2026/1xxx/CVE-2026-1234.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'cveMetadata': {'cveId': 'CVE-2026-1234', 'state': 'REJECTED'}}), encoding='utf-8')
        attach_cve_records(self.devices, self.root)
        self.assertEqual(self.device['vulnerabilities'][0]['association_status'], 'rejected')
        self.assertIn('cve_record', self.device['vulnerabilities'][0])

    def test_shared_client_injects_rules_without_duplicate(self):
        from backend.app.integrations.llm.deepseek_client import DeepSeekClient
        client = DeepSeekClient.__new__(DeepSeekClient)
        client.config = {'model': 'test', 'temperature': 0, 'max_tokens': 10, 'timeout': 1,
                         'base_url': 'https://example.invalid'}
        client.api_key = 'test-only-placeholder'
        class Response:
            status_code = 200
            def json(self):
                return {'choices': [{'message': {'content': 'ok'}}]}
        with patch('backend.app.integrations.llm.deepseek_client.requests.post', return_value=Response()) as request:
            client.chat([{'role': 'user', 'content': 'classify'}])
            messages = request.call_args.kwargs['json']['messages']
            self.assertEqual(messages[0]['role'], 'system')
            self.assertIn('Public distribution rules', messages[0]['content'])
            self.assertIn('supplied source evidence', messages[0]['content'])
            client.chat(messages)
            self.assertEqual(len(request.call_args.kwargs['json']['messages']), 2)

    def test_api_pagination_detail_relations_and_bad_inputs(self):
        path = self.root / 'knowledge.ttl'
        build_graph(self.taxonomy, self.devices).serialize(path, format='turtle')
        class Handler(KnowledgeHandler):
            store = KnowledgeStore(path, self.taxonomy)
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(self.root)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(base + '/api/devices?page_size=1') as response:
                result = json.load(response)
                self.assertEqual(result['total'], 2)
                self.assertEqual(len(result['items']), 1)
            with urlopen(base + '/api/devices/' + self.device['device_id'] + '/relations') as response:
                self.assertEqual(len(json.load(response)['nodes']), 2)
            for suffix in ('/api/devices?page_size=101', '/api/devices?arbitrary=1', '/api/devices/missing'):
                with self.assertRaises(HTTPError):
                    urlopen(base + suffix)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
