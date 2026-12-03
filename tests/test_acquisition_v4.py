import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4


class AcquisitionV4Tests(unittest.TestCase):
    def test_unknown_region_defaults_to_us_with_explicit_assumption(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.resolve_website_region import WebsiteRegionResolver
        class Extractor:
            async def inspect_location(self,*_args):return None
        with tempfile.TemporaryDirectory() as directory:
            resolver=WebsiteRegionResolver(None,Extractor(),Path(directory))
            with patch.object(resolver,'lookup_ip',return_value=None):
                result=asyncio.run(resolver.resolve('https://vendor.example','https://vendor.example/product','Text'))
            self.assertEqual(result['region'],'美国')
            self.assertEqual(result['method'],'assumed_us')
            self.assertIsNone(result['quote'])

    def test_known_other_region_does_not_default(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.resolve_website_region import WebsiteRegionResolver
        class Extractor:
            async def inspect_location(self,*_args):return {'region':None,'method':'vendor_page','reason':'out_of_scope','quote':'Address in Germany'}
        with tempfile.TemporaryDirectory() as directory:
            resolver=WebsiteRegionResolver(None,Extractor(),Path(directory))
            result=asyncio.run(resolver.resolve('https://vendor.example','https://vendor.example/product','Text'))
            self.assertIsNone(result['region'])
            self.assertEqual(result['reason'],'out_of_scope')

    def test_cve_device_metadata_is_binary_and_query_errors_live_in_log(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher
        class Searcher:
            def search(self,_record):raise TimeoutError('offline')
        with tempfile.TemporaryDirectory() as directory:
            log=Path(directory)/'cve_search_log.jsonl'
            record={'name':'Guard','metadata':{'device_id':str(uuid4())}}
            AcquisitionCveEnricher(Searcher(),query_log=log).enrich(record)
            self.assertEqual(record['metadata']['cve_search'],{'status':'not_matched'})
            detail=json.loads(log.read_text(encoding='utf-8').splitlines()[0])
            self.assertFalse(detail['completed'])
            self.assertEqual(detail['error_type'],'TimeoutError')
            self.assertNotIn('filtered_records',detail)

    def test_polishing_guard_preserves_numbers_and_technical_terms(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.polish_device_specs import validate_polished_specs
        raw='支持 TLS 1.3 的 C 库，代码约 17 KB。'
        valid='Guard 提供 TLS 1.3 加密功能，C 库代码约 17 KB。'
        self.assertEqual(validate_polished_specs(raw,valid,'Guard'),valid)
        with self.assertRaises(ValueError):validate_polished_specs(raw,'Guard 提供 TLS 1.4 加密功能，代码约 17 KB。','Guard')

    def test_polishing_rejects_passive_sentences_but_keeps_passive_detection_term(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.polish_device_specs import validate_polished_specs
        with self.assertRaises(ValueError):
            validate_polished_specs('检测信息泄露。','Guard 检测信息被窃取的情况。','Guard')
        self.assertEqual(validate_polished_specs('提供被动检测。','Guard 提供被动检测。','Guard'),'Guard 提供被动检测。')

    def test_polishing_rejects_new_technical_terms_and_changed_lowercase_units(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.polish_device_specs import validate_polished_specs
        with self.assertRaises(ValueError):validate_polished_specs('延迟为 17 ms。','Guard 的延迟为 17 s。','Guard')
        with self.assertRaises(ValueError):validate_polished_specs('提供安全通信。','Guard 提供 TLS 安全通信。','Guard')

    def test_assumed_region_forces_low_confidence(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.assemble_device_record import DeviceRecordAssembler
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema import DeviceProduct
        with tempfile.TemporaryDirectory() as directory:
            product=DeviceProduct(name='Guard',vendor='Vendor',device_form='软件',region='美国',device_specs='Filters traffic.',confidence='高')
            record=DeviceRecordAssembler(Path(directory)/'ids.json').assemble(product,'https://vendor.example','https://vendor.example/product','pages/a.md',{'region':'美国','method':'assumed_us'})
            self.assertEqual(record['metadata']['confidence'],'低')
            self.assertEqual(record['metadata']['cve_search'],{'status':'not_matched'})

    def test_page_success_means_html_access_not_device_extraction(self):
        from scrapy.http import HtmlResponse,Response
        from backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.crawl_device_pages import DevicePageSpider
        class Extractor:
            async def extract_products(self,*_args):raise ValueError('model failed')
        class Region:
            async def resolve(self,*_args):return {'region':'美国','method':'assumed_us'}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            spider=DevicePageSpider([{'name':'Vendor','entry':'https://vendor.example/','edges':[{'target':'https://vendor.example/product'}]}],Extractor(),root,0,skip_cves=True)
            spider.region_resolver=Region()
            request=spider.prepare_page_requests()[0]
            html=('<html><body><article>'+('Network defense product. '*30)+'</article></body></html>').encode()
            asyncio.run(spider.parse_page(HtmlResponse(request.url,request=request,body=html,encoding='utf-8')))
            page=json.loads((root/'page_processing.jsonl').read_text(encoding='utf-8').splitlines()[0])
            self.assertEqual(page['processing_status'],'success')
            self.assertTrue((root/'extraction_issues.jsonl').is_file())

    def test_http_failure_is_binary_and_report_shows_reason(self):
        from scrapy.http import HtmlResponse
        from backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.crawl_device_pages import DevicePageSpider
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            spider=DevicePageSpider([{'name':'Vendor','entry':'https://vendor.example/','edges':[{'target':'https://vendor.example/product'}]}],None,root,0,skip_cves=True)
            request=spider.prepare_page_requests()[0]
            asyncio.run(spider.parse_page(HtmlResponse(request.url,request=request,status=403)))
            spider.closed('finished')
            page=next(iter(spider.store.pages.values()))
            self.assertEqual(page['processing_status'],'unsuccess')
            self.assertIn('unsuccess(HTTP 403)',(root/'review_report.md').read_text(encoding='utf-8'))

    def test_query_failure_keeps_matches_found_on_previous_page(self):
        import requests
        from tests.test_four_stage_workflow import cve
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records import CveSearcher
        class Session:
            calls=0
            def post(self,*_args,**_kwargs):
                self.calls+=1
                if self.calls==2:raise requests.Timeout()
                class Response:
                    def raise_for_status(self):pass
                    def json(self):return {'records':[cve()], 'pagination':{'totalPages':2,'totalIsExact':True},'warnings':[]}
                return Response()
        with tempfile.TemporaryDirectory() as directory:
            search=CveSearcher(Path(directory),Session(),delay=0)
            record={'name':'Guard','vulnerabilities':[]}
            search.search(record)
            self.assertEqual(record['cve_search'],{'status':'matched'})
            self.assertEqual(record['vulnerabilities'][0]['cve_id'],'CVE-2025-71178')
            self.assertFalse(search.last_result['completed'])

    def test_completed_log_cannot_hide_result_not_yet_saved(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher
        class Searcher:
            calls=0
            def search(self,record):
                self.calls+=1
                record['vulnerabilities']=[{'cve_id':'CVE-2025-71178'}]
                record['cve_search']={'status':'matched'}
        with tempfile.TemporaryDirectory() as directory:
            search=Searcher()
            log=Path(directory)/'cve_search_log.jsonl'
            identifier=str(uuid4())
            AcquisitionCveEnricher(search,query_log=log).enrich({'name':'Guard','metadata':{'device_id':identifier}})
            # Simulate a crash after the query log flush but before devices.json flush.
            old_disk_record={'name':'Guard','metadata':{'device_id':identifier}}
            AcquisitionCveEnricher(search,query_log=log).enrich(old_disk_record)
            self.assertEqual(search.calls,2)
            self.assertEqual(old_disk_record['cve'][0]['cve_id'],'CVE-2025-71178')

    def test_cache_write_failure_keeps_previous_verified_page(self):
        from tests.test_four_stage_workflow import cve
        from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records import CveSearcher
        class Session:
            def post(self,*_args,**kwargs):
                page=kwargs['json']['pageNumber']
                class Response:
                    def raise_for_status(self):pass
                    def json(self):return {'records':[cve()] if page==1 else [], 'pagination':{'totalPages':2,'totalIsExact':True},'warnings':[]}
                return Response()
        original_replace=Path.replace
        calls=[]
        def replace(path,target):
            calls.append(path)
            if len(calls)==2:raise OSError('disk full')
            return original_replace(path,target)
        with tempfile.TemporaryDirectory() as directory:
            search=CveSearcher(Path(directory),Session(),delay=0)
            record={'name':'Guard','vulnerabilities':[]}
            with patch.object(Path,'replace',replace):search.search(record)
            self.assertEqual(record['cve_search'],{'status':'matched'})
            self.assertEqual(record['vulnerabilities'][0]['cve_id'],'CVE-2025-71178')
            self.assertFalse(search.last_result['completed'])
            self.assertEqual(search.last_result['error_type'],'OSError')


if __name__=='__main__':unittest.main()
