import unittest
from importlib import import_module
from uuid import UUID
P='backend.app.crawler.site_information_extraction.'

class NewAcquisitionContractTests(unittest.TestCase):
    def test_required_fields_and_program_metadata(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema')
        fields=set(m.DeviceProduct.model_fields)
        self.assertEqual(fields, {'name','device_form','region','vendor','device_specs','confidence'})
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            m.DeviceProduct(name='',device_form='软件',region='美国',vendor='A',device_specs='Firewall',confidence='高')
        with self.assertRaises(ValidationError):
            m.DeviceProduct(name='A',device_form='platform',region='美国',vendor='A',device_specs='Firewall',confidence='高')

    def test_cve_is_owned_by_device_acquisition(self):
        m=import_module('backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records')
        record={'cveMetadata':{'state':'PUBLISHED','cveId':'CVE-2025-71178'},'containers':{'cna':{'affected':[{'product':'Guard Installer','vendor':'A','versions':[{'version':'0','lessThan':'2','status':'affected'}]}],'descriptions':[{'lang':'en','value':'Description'}]}}}
        item,reason=m.verify_product(record,'Guard')
        self.assertIsNone(reason)
        self.assertEqual(item['cve_description'],'Description')
        self.assertEqual(item['product_matches'],['Guard Installer'])
        self.assertIsInstance(item['affected_devices'][0]['affected_ranges'],str)
        self.assertNotIn('association_status',item)


class GraphAssociationTests(unittest.TestCase):
    def test_match_evidence_is_owned_by_device_association(self):
        graph_module=import_module('backend.app.knowledge_base.ontology.build_ontology_graph')
        taxonomy=import_module('backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.load_taxonomy_catalog').load_taxonomy()
        from uuid import uuid4
        records=[]
        for name in ('Guard','Guard Installer'):
            records.append({'name':name,'device_form':'软件','region':'美国','vendor':'Vendor','device_specs':'Firewall','metadata':{'device_id':str(uuid4()),'confidence':'高','sources':[]},'cve':[{'cve_id':'CVE-2025-71178','cve_description':'Description','affected_devices':[],'CWE':[],'CVSS':[],'references':[],'source':'https://www.cve.org/CVERecord?id=CVE-2025-71178','product_matches':[name]}]})
        graph=graph_module.build_graph(taxonomy,records);kb=graph_module.KB
        self.assertFalse(list(graph.objects(kb['CVE-2025-71178'],kb.product_matches)))
        for record in records:
            association=next(graph.objects(kb[record['metadata']['device_id']],kb.hasVulnerabilityAssociation))
            self.assertEqual([str(x) for x in graph.objects(association,kb.product_matches)],[record['name']])
