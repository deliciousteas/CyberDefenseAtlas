import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

P='backend.app.crawler.site_information_extraction.'

def cve(identifier='CVE-2025-71178', product='Guard Installer'):
    return {'cveMetadata':{'state':'PUBLISHED','cveId':identifier},'containers':{'cna':{'affected':[{'product':product,'vendor':'A','defaultStatus':'unaffected','versions':[{'version':'0','lessThan':'2','status':'affected'}]}],'descriptions':[{'lang':'en','value':'Description'}], 'providerMetadata':{'shortName':'CNA'},'metrics':[{'cvssV4_0':{'baseScore':7.1,'version':'4.0','baseSeverity':'HIGH','vectorString':'CVSS:4.0/test'}}]}}}

class CveSearchTests(unittest.TestCase):
    def test_pagination_filter_cache_and_failure(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records')
        class Session:
            calls=0
            def post(self, endpoint, json, timeout):
                self.calls+=1
                page=json['pageNumber']
                class Response:
                    def raise_for_status(self):pass
                    def json(self):
                        return {'records':[cve(product='Other' if page==1 else 'Guard Installer')], 'pagination':{'totalPages':2,'totalIsExact':True},'warnings':[]}
                return Response()
        with tempfile.TemporaryDirectory() as directory:
            session=Session();search=m.CveSearcher(Path(directory),session,delay=0)
            record={'name':'Guard','vulnerabilities':[]}
            search.search(record)
            self.assertEqual(record['cve_search'],{'status':'matched'})
            self.assertTrue(search.last_result['completed'])
            self.assertEqual(record['vulnerabilities'][0]['CVSS'][0]['source'],'CNA')
            search.search(record);self.assertEqual(session.calls,2)
            for path in search.cache_dir.glob('*.json'):path.write_text('{',encoding='utf-8')
            search.search(record)
            self.assertEqual(record['cve_search'],{'status':'matched'})
            self.assertEqual(session.calls,4)
            import requests
            with patch.object(session,'post',side_effect=requests.Timeout):
                search.search({'name':'New','vulnerabilities':[]})
            self.assertNotIn('NVD',search.endpoint)

    def test_filtered_and_empty_both_mean_not_matched(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records')
        class Session:
            records=[]
            def post(self,*args,**kwargs):
                owner=self
                class Response:
                    def raise_for_status(self):pass
                    def json(self):return {'records':owner.records,'pagination':{'totalPages':1,'totalIsExact':True},'warnings':[]}
                return Response()
        for records,expected in [([], 'not_matched'),([cve(product='Other')],'not_matched')]:
            with tempfile.TemporaryDirectory() as d:
                session=Session();session.records=records
                record={'name':'Guard','vulnerabilities':[]}
                m.CveSearcher(Path(d),session,delay=0).search(record)
                self.assertEqual(record['cve_search']['status'],expected)

class RegionTests(unittest.TestCase):
    def test_official_address_precedes_ip_and_cache(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.resolve_website_region')
        class Extractor:
            calls=0
            async def inspect_location(self,url,text):
                self.calls+=1
                return {'region':'美国','method':'vendor_page','source':url,'quote':'Address'}
        with tempfile.TemporaryDirectory() as d:
            extractor=Extractor();resolver=m.WebsiteRegionResolver(None,extractor,Path(d))
            with patch.object(resolver,'lookup_ip',side_effect=AssertionError('must not query IP')):
                async def run():
                    return await resolver.resolve('https://example.com','https://example.com/p','Address'),await resolver.resolve('https://example.com','https://example.com/q','Address')
                one,two=asyncio.run(run())
            self.assertEqual(one,two);self.assertEqual(extractor.calls,1)

    def test_ip_must_be_public_and_country_supported(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.resolve_website_region')
        class Session:
            code='US'
            def get(self,*args,**kwargs):
                code=self.code
                class Response:
                    def raise_for_status(self):pass
                    def json(self):return {'success':True,'country_code':code}
                return Response()
        for code,expected in [('US','美国'),('TW','台湾'),('DE',None)]:
            with tempfile.TemporaryDirectory() as d:
                session=Session();session.code=code
                resolver=m.WebsiteRegionResolver(None,None,Path(d),session)
                with patch.object(m.socket,'getaddrinfo',return_value=[(0,0,0,'',('8.8.8.8',0))]):
                    result=resolver.lookup_ip('example.com')
                self.assertEqual(result['region'] if result else None,expected)
        with tempfile.TemporaryDirectory() as d:
            resolver=m.WebsiteRegionResolver(None,None,Path(d),Session())
            with patch.object(m.socket,'getaddrinfo',return_value=[(0,0,0,'',('127.0.0.1',0))]):self.assertIsNone(resolver.lookup_ip('example.com'))

class FourStageIntegrationTests(unittest.TestCase):
    def test_acquisition_to_classification_resume_to_graph(self):
        schema=import_module('backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema')
        assembler=import_module('backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.assemble_device_record').DeviceRecordAssembler
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'page.md').write_text('Guard filters malicious traffic',encoding='utf-8')
            product=schema.DeviceProduct(name='Guard',device_form='软件',region='美国',vendor='Vendor',device_specs='Filters malicious traffic',confidence='高')
            factory=assembler(root/'identity.json')
            record=factory.assemble(product,'https://example.com','https://example.com/p','page.md',{'region':'美国','method':'vendor_page'})
            again=assembler(root/'identity.json').assemble(product,'https://example.com','https://example.com/q','page.md',{'region':'美国','method':'vendor_page'})
            self.assertEqual(record['metadata']['device_id'],again['metadata']['device_id'])
            UUID(record['metadata']['device_id'])
            from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher
            from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records import verify_product
            class SavedCve:
                def search(self, device):
                    item, reason = verify_product(cve(), device['name'])
                    assert reason is None
                    device['vulnerabilities'] = [item]
                    device['cve_search'] = {'status':'products_matched'}
            enrich = AcquisitionCveEnricher(SavedCve())
            enrich.enrich(record)
            enrich.enrich(again)
            record['metadata']['sources'].extend(again['metadata']['sources'])
            source=root/'devices.json';source.write_text(json.dumps([record]),encoding='utf-8')
            (root/'manifest.json').write_text(json.dumps({'schema_version':'device_acquisition_v3'}),encoding='utf-8')
            stage3=root/'stage3'
            command=[sys.executable,'-W','ignore','-m','backend.app.crawler.site_information_extraction.device_taxonomy_construction.run_device_taxonomy_construction','--input',str(source),'--output-dir',str(stage3),'--skip-classification','--sample-size','0']
            result=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            records=json.loads((stage3/'devices.json').read_text(encoding='utf-8'))
            self.assertEqual(len(records),1)
            self.assertNotIn('manufacturer',records[0]);self.assertNotIn('device_id',records[0])
            self.assertEqual(len(records[0]['metadata']['sources']),2)
            self.assertEqual(records[0]['cve'][0]['cve_id'], 'CVE-2025-71178')
            result=subprocess.run(command+['--resume'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(records,json.loads((stage3/'devices.json').read_text(encoding='utf-8')))
            stage4=root/'stage4'
            result=subprocess.run([sys.executable,'-m','backend.app.knowledge_base.run_pipeline','--input-dir',str(stage3),'--output-dir',str(stage4)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            built=json.loads((stage4/'devices.json').read_text(encoding='utf-8'))
            self.assertTrue((stage4/built[0]['metadata']['sources'][0]['markdown_file']).is_file())
            m=import_module('backend.app.knowledge_base.ontology.build_ontology_graph')
            from rdflib import Graph,Literal
            graph=Graph().parse(stage4/'knowledge.ttl',format='turtle')
            subject=m.KB[record['metadata']['device_id']]
            self.assertIn((subject,m.KB.device_form,Literal('软件')),graph)
            self.assertTrue(list(graph.objects(subject,m.KB.vendor)))
            self.assertFalse(list(graph.objects(subject,m.KB.version)))
            query=import_module('backend.app.knowledge_base.query_service.query_knowledge_graph')
            store=query.KnowledgeStore(stage4/'knowledge.ttl',json.loads((stage4/'taxonomy.json').read_text(encoding='utf-8')))
            self.assertEqual(store.detail(record['metadata']['device_id'])['vendor'],'Vendor')
            self.assertEqual(store.detail(record['metadata']['device_id'])['vulnerabilities'][0]['cve_id'], 'CVE-2025-71178')
            self.assertEqual(len(store.records(query='Guard')),1)


class RegionPriorityRegressionTests(unittest.TestCase):
    def test_new_official_evidence_upgrades_cached_ip(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.resolve_website_region')
        class Extractor:
            async def inspect_location(self,url,text):return {'region':'台湾','method':'vendor_page','source':url,'quote':text}
        with tempfile.TemporaryDirectory() as d:
            resolver=m.WebsiteRegionResolver(None,Extractor(),Path(d))
            resolver.cache['example.com']={'region':'美国','method':'website_ip'}
            result=asyncio.run(resolver.resolve('https://example.com','https://example.com/p','台湾实体地址'))
            self.assertEqual(result['method'],'vendor_page')
            self.assertEqual(result['region'],'台湾')
