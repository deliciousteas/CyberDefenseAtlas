import asyncio
import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from scrapy.http import HtmlResponse, Request
from scrapy.utils.misc import load_object

PREFIX = 'backend.app.crawler.site_information_extraction.device_acquisition.'

def module(name):
    return import_module(PREFIX + name)

class DeviceExtractionLayoutTests(unittest.TestCase):
    def test_prompt_and_schema_use_current_fields(self):
        schema = import_module('backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema')
        prompt = import_module('backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_extraction_prompt')
        self.assertEqual(set(schema.DeviceProduct.model_fields), {'name','device_form','region','vendor','device_specs','confidence'})
        self.assertIn(json.dumps(schema.ProductExtraction.model_json_schema(), ensure_ascii=False, indent=2), prompt.build_product_extractor_prompt())

    def test_paths_and_middleware(self):
        model = import_module('backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.model_connection.create_device_page_model')
        self.assertEqual(model.APP_DIR, Path(__file__).resolve().parents[1] / 'backend/app')
        cls = load_object('backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.filter_non_html_redirects.NonHtmlRedirectBoundaryMiddleware')
        request = Request('https://example.com/product')
        response = HtmlResponse(request.url, status=302, headers={'Location': '/manual.pdf'}, request=request)
        cls().process_response(request, response)
        self.assertTrue(request.meta['dont_redirect'])

    def test_local_page_to_saved_results(self):
        schema = import_module('backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema')
        class Extractor:
            async def extract_products(self, url, markdown, region_evidence):
                return schema.ProductExtraction(products=[schema.DeviceProduct(name='Guard',device_form='软件',region=region_evidence['region'],vendor='Vendor',device_specs='Network defense',confidence='高')])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / 'input.json'
            input_path.write_text(json.dumps({'sites': [{'name': 'Vendor', 'entry': 'https://example.com/', 'edges': ['https://example.com/product', 'https://other.com/product', 'https://example.com/manual.pdf']}]}), encoding='utf-8')
            sites = import_module('backend.app.crawler.site_information_extraction.device_acquisition.candidate_input.load_product_site_links').load_product_site_links(input_path, 1)
            enriched = []
            class Cves:
                def enrich(self, product):
                    saved = json.loads((root/'output/devices.json').read_text(encoding='utf-8'))
                    saved_product = saved[0]
                    self_identifier = product['metadata']['device_id']
                    assert saved_product['metadata']['device_id'] == self_identifier
                    assert 'cve' not in saved_product
                    product['metadata']['cve_search'] = {'status':'request_failed'}
                    enriched.append(self_identifier)
            spider = import_module('backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.crawl_device_pages').DevicePageSpider(sites, Extractor(), root / 'output', 2, 1, cve_enricher=Cves())
            class Region:
                async def resolve(self, entry, url, text):
                    return {'region':'美国','method':'vendor_page','source':url,'quote':'Address'}
            spider.region_resolver = Region()
            requests = spider.prepare_page_requests()
            self.assertEqual(len(requests), 1)
            text = '<html><body><article><h1>Guard Firewall</h1><p>' + 'Guard protects networks against malicious traffic. ' * 30 + '</p></article></body></html>'
            response = HtmlResponse(requests[0].url, body=text.encode(), encoding='utf-8', request=requests[0])
            asyncio.run(spider.parse_page(response))
            result = json.loads((root / 'output/devices.json').read_text(encoding='utf-8'))
            page = json.loads((root/'output/page_processing.jsonl').read_text(encoding='utf-8').splitlines()[0])
            self.assertEqual(page['processing_status'], 'success')
            self.assertEqual(result[0]['name'], 'Guard')
            self.assertEqual(enriched, [result[0]['metadata']['device_id']])
            self.assertEqual(result[0]['metadata']['cve_search'], {'status':'not_matched'})
            markdown = root / 'output' / page['markdown_file']
            self.assertTrue(markdown.is_file())
            self.assertIn('Guard', markdown.read_text(encoding='utf-8'))
