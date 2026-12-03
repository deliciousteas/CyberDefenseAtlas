"""Backend layout and acquisition-owned CVE regression checks."""
import ast
import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4


class BackendStructureTests(unittest.TestCase):
    def test_incomplete_retry_fetches_new_pages_and_preserves_previous_matches(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher, enrich_saved_batch
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records import CveSearcher

        class Session:
            calls = 0
            def post(self, *_args, **_kwargs):
                self.calls += 1
                calls = self.calls
                class Response:
                    def raise_for_status(self):
                        pass
                    def json(self):
                        return {'records':[], 'warnings':['temporary'] if calls == 1 else [], 'pagination':{'totalPages':1, 'totalIsExact':calls > 1}}
                return Response()

        record = {'name':'Guard', 'cve':[{'cve_id':'CVE-2025-71178', 'product_matches':['Guard']}], 'metadata':{'device_id':str(uuid4()), 'cve_search':{'status':'products_matched'}}}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            path=root/'device_page_results.json'
            path.write_text(json.dumps({'schema_version':'device_acquisition_v2', 'sites':[{'pages':[{'products':[record]}]}]}),encoding='utf-8')
            session=Session()
            enricher=AcquisitionCveEnricher(CveSearcher(root/'cache',session,delay=0),refresh=True)
            enrich_saved_batch(path,enricher)
            incomplete=json.loads(path.read_text(encoding='utf-8'))['sites'][0]['pages'][0]['products'][0]
            self.assertEqual(incomplete['metadata']['cve_search'],{'status':'matched'})
            self.assertFalse(enricher.query_history[record['metadata']['device_id']]['completed'])
            with self.subTest('preserve previous evidence'):
                self.assertEqual(incomplete['cve'],record['cve'])
            enricher.refresh=False
            enrich_saved_batch(path,enricher)
            complete=json.loads(path.read_text(encoding='utf-8'))['sites'][0]['pages'][0]['products'][0]
            self.assertEqual(session.calls,2)
            self.assertEqual(complete['metadata']['cve_search'],{'status':'not_matched'})
            self.assertTrue(enricher.query_history[record['metadata']['device_id']]['completed'])
            self.assertEqual(complete['cve'],[])

    def test_backend_code_uses_responsibility_packages_and_static_imports(self):
        root = Path(__file__).resolve().parents[1]/'backend'
        self.assertTrue((root/'app/crawler/site_information_extraction/device_acquisition').is_dir())
        self.assertTrue((root/'app/crawler/site_information_extraction/device_taxonomy_construction').is_dir())
        for path in root.rglob('*.py'):
            self.assertNotIn('config', path.relative_to(root).parts[:-1], path)
            for part in path.relative_to(root).parts[:-1]:
                self.assertTrue(part.isidentifier() and part == part.lower(), path)
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
                if isinstance(node, ast.Import):
                    self.assertFalse(any(alias.name.startswith('importlib') for alias in node.names), path)
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse((node.module or '').startswith('importlib'), path)
                    self.assertEqual(node.level, 0, path)

    def test_cve_updates_only_cve_fields_and_keeps_device_identity(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher

        class Searcher:
            calls = 0
            def search(self, device):
                self.calls += 1
                device['vulnerabilities'] = [{'cve_id': 'CVE-2025-71178', 'product_matches': ['Guard']}]
                device['cve_search'] = {'status': 'products_matched'}
                return device

        searcher = Searcher()
        enricher = AcquisitionCveEnricher(searcher)
        record = {'name':'Guard', 'vendor':'Vendor', 'device_specs':'Firewall', 'device_form':'软件', 'region':'美国', 'metadata':{'device_id':str(uuid4()), 'sources':[{'url':'https://example.com'}], 'confidence':'高'}}
        before = json.loads(json.dumps(record))
        enricher.enrich(record)
        self.assertEqual(record['metadata']['device_id'], before['metadata']['device_id'])
        self.assertEqual(record['metadata']['sources'], before['metadata']['sources'])
        self.assertEqual(record['cve'][0]['cve_id'], 'CVE-2025-71178')
        self.assertNotIn('classification', record)
        enricher.enrich(record)
        self.assertEqual(searcher.calls, 1)

    def test_cve_retry_preserves_basic_record_and_reuses_saved_batch(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher, enrich_saved_batch

        class Searcher:
            calls = 0
            def search(self, device):
                self.calls += 1
                device['cve_search'] = {'status':'request_failed' if self.calls == 1 else 'no_results'}
                if self.calls > 1:
                    device['vulnerabilities'] = []
                return device

        record = {'name':'Guard', 'metadata':{'device_id':str(uuid4())}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'device_page_results.json'
            path.write_text(json.dumps({'schema_version':'device_acquisition_v2', 'sites':[{'pages':[{'products':[record]}]}]}), encoding='utf-8')
            enricher = AcquisitionCveEnricher(Searcher())
            enrich_saved_batch(path, enricher)
            failed = json.loads(path.read_text(encoding='utf-8'))['sites'][0]['pages'][0]['products'][0]
            self.assertEqual(failed['name'], 'Guard')
            self.assertEqual(failed['metadata']['cve_search'], {'status':'not_matched'})
            self.assertFalse(enricher.query_history[record['metadata']['device_id']]['completed'])
            enrich_saved_batch(path, enricher)
            recovered = json.loads(path.read_text(encoding='utf-8'))['sites'][0]['pages'][0]['products'][0]
            self.assertEqual(recovered['metadata']['device_id'], record['metadata']['device_id'])
            self.assertEqual(recovered['metadata']['cve_search'], {'status':'not_matched'})
            self.assertEqual(recovered['cve'], [])


if __name__ == '__main__':
    unittest.main()
