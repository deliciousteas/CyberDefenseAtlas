import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4


def device(url, confidence='高', specs='Filters malicious traffic.'):
    return {'name':'Guard', 'vendor':'Vendor', 'device_form':'软件', 'region':'美国', 'device_specs':specs,
            'metadata':{'device_id':str(uuid4()), 'confidence':confidence,
                        'sources':[{'url':url,'markdown_file':'pages/product.md'}],
                        'region_evidence':{'region':'美国','method':'vendor_page'}, 'cve_search':{'status':'not_matched'}}}


class DeviceAcquisitionV3Tests(unittest.TestCase):
    def test_primary_description_is_independent_of_completion_order(self):
        from itertools import permutations
        from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.device_batch_store import DeviceBatchStore
        identifier=str(uuid4())
        candidates=[device('https://vendor.example/z','高','Z description.'),device('https://vendor.example/a','低','A description.'),device('https://vendor.example/m','高','M description.')]
        for candidate in candidates:
            candidate['metadata']['device_id']=identifier
        for order in permutations(candidates):
            with tempfile.TemporaryDirectory() as directory:
                store=DeviceBatchStore(Path(directory))
                for candidate in order:
                    store.upsert_device(candidate)
                self.assertEqual(store.devices[identifier]['device_specs'],'M description.')

    def test_prompt_and_rejected_schema(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema import ProductExtraction
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_extraction_prompt import build_product_extractor_prompt
        output=ProductExtraction(products=[],rejected_products=[{'name':'Guard','missing_fields':['vendor'],'reason':'No manufacturer evidence'}])
        self.assertEqual(output.rejected_products[0].missing_fields,['vendor'])
        prompt=build_product_extractor_prompt()
        self.assertIn('<workflow>',prompt)
        self.assertIn('rejected_products',prompt)
        self.assertIn('1～2',prompt)

    def test_sampler_is_exact_repeatable_and_cross_site(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.candidate_input.sample_candidate_urls import sample_candidate_urls
        sites=[{'name':str(i),'entry':f'https://s{i}.example/','edges':[{'target':f'https://s{i}.example/products/{j}','source':f'https://s{i}.example/'} for j in range(8)]} for i in range(15)]
        sample=sample_candidate_urls(sites,10,5,42)
        self.assertEqual(sample,sample_candidate_urls(sites,10,5,42))
        self.assertEqual(len(sample),10)
        self.assertEqual(len({edge['target'] for site in sample for edge in site['edges']}),50)
        self.assertNotEqual(sample,sample_candidate_urls(sites,10,5,41))

    def test_device_store_merges_sources_without_losing_cves(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.device_batch_store import DeviceBatchStore
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'pages').mkdir();(root/'pages/product.md').write_text('Evidence',encoding='utf-8')
            store=DeviceBatchStore(root)
            first=device('https://vendor.example/b','中','First description.')
            store.upsert_device(first)
            store.apply_cve(first['metadata']['device_id'],{'metadata':{'cve_search':{'status':'products_matched'}},'cve':[{'cve_id':'CVE-2025-71178'}]})
            second=device('https://vendor.example/a','高','Better description.')
            second['metadata']['device_id']=first['metadata']['device_id']
            store.upsert_device(second)
            saved=json.loads((root/'devices.json').read_text(encoding='utf-8'))
            self.assertIsInstance(saved,list)
            self.assertEqual(len(saved),1)
            self.assertEqual(len(saved[0]['metadata']['sources']),2)
            self.assertEqual(saved[0]['device_specs'],'Better description.')
            self.assertEqual(saved[0]['cve'][0]['cve_id'],'CVE-2025-71178')
            self.assertNotIn('classification',saved[0])
            self.assertFalse((root/'device_page_results.json').exists())

    def test_flat_device_cve_retry(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher,enrich_saved_batch
        class Searcher:
            def search(self,record):
                record['vulnerabilities']=[];record['cve_search']={'status':'no_results'}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'devices.json';record=device('https://vendor.example/')
            path.write_text(json.dumps([record]),encoding='utf-8')
            enrich_saved_batch(path,AcquisitionCveEnricher(Searcher()))
            saved=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(saved[0]['metadata']['device_id'],record['metadata']['device_id'])
            self.assertEqual(saved[0]['cve'],[])

    def test_archive_preserves_whole_batches_and_existing_archive(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.maintenance.archive_acquisition_results import archive_acquisition_results
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'old/pages').mkdir(parents=True);(root/'old/pages/a.md').write_text('正文',encoding='utf-8')
            (root/'old/results.json').write_text('[]',encoding='utf-8')
            archive=archive_acquisition_results(root,'test_archive')
            self.assertEqual((archive/'old/pages/a.md').read_text(encoding='utf-8'),'正文')
            self.assertFalse((root/'old').exists())
            report=json.loads((archive/'archive_manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(report['verified_files'],2)
            self.assertIsNone(archive_acquisition_results(root,'second'))
