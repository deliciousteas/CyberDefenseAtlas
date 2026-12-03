"""人可读分类结构、独立审核与离线转换。"""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
from xml.etree import ElementTree

from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classification_schema import ClassificationSuggestion
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classification_prompt import build_classification_prompt
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence import validate_suggestion
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.load_taxonomy_catalog import load_taxonomy
from backend.app.shared.device_records.classification_formats import readable_to_internal, internal_to_readable
from backend.app.shared.device_records.record_formats import to_internal,to_canonical
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence import classify_device


def classification():
    evidence={'source_url':'https://vendor.example/product','quote':'Encrypts communication messages.'}
    return {'category':{'first_devices_class':'示例一级1设备','second_devices_class':'示例二级1设备',
                        'confidence':'中','classification_reason':'主要提供通信保护。','evidence':evidence},
            'capability':[{'capability_name':'示例能力1','confidence':'高','classification_reason':'正文说明示例能力1。','evidence':evidence}]}


class TaxonomyV4Tests(unittest.TestCase):
    def setUp(self):
        self.taxonomy=load_taxonomy()
        self.evidence=[{'record_id':'0','url':'https://vendor.example/product','text':'Encrypts communication messages.'}]

    def test_prompt_is_xml_and_describes_same_schema(self):
        root=ElementTree.fromstring(build_classification_prompt())
        self.assertTrue(root.findtext('role'))
        self.assertTrue(root.findtext('goal'))
        self.assertGreaterEqual(len(root.findall('workflow/step')),5)
        schema=json.loads(root.findtext('output_schema'))
        self.assertEqual(set(schema['properties']),{'category','capability'})

    def test_names_hierarchy_quotes_and_nonempty_capabilities(self):
        data=classification()
        validate_suggestion(ClassificationSuggestion.model_validate(data),self.evidence,self.taxonomy)
        for kind in ('parent','capability','empty','quote','missing_evidence'):
            invalid=copy.deepcopy(data)
            if kind=='parent':invalid['category']['first_devices_class']='示例一级2设备'
            if kind=='capability':invalid['capability'][0]['capability_name']='新能力'
            if kind=='empty':invalid['capability']=[]
            if kind=='quote':invalid['capability'][0]['evidence']['quote']='Fabricated quote.'
            if kind=='missing_evidence':invalid['category']['evidence']=None
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                validate_suggestion(ClassificationSuggestion.model_validate(invalid),self.evidence,self.taxonomy)
        low=copy.deepcopy(data)
        low['capability'][0].update(confidence='低',evidence=None,classification_reason='根据用途推断可能具备该项能力。')
        validate_suggestion(ClassificationSuggestion.model_validate(low),self.evidence,self.taxonomy)

    def test_readable_roundtrip_has_no_process_or_review_fields(self):
        record={'name':'Guard','vendor':'Vendor','device_form':'软件','region':'美国','device_specs':'Protects messages.',
                'metadata':{'device_id':str(uuid4()),'confidence':'高','sources':[{'record_id':'0','url':self.evidence[0]['url'],'description':'原描述'}]},
                'classification':classification(),'cve':[]}
        internal=to_internal(record)
        self.assertTrue(internal['category_id'].startswith('class_'))
        internal['review_status']='approved';internal['classification_status']='reviewed'
        result=to_canonical(internal)
        self.assertEqual(result['classification'],classification())
        forbidden={'category_id','capability_id','basis','category_basis','classification_status','review_status','review'}
        def inspect(value):
            if isinstance(value,dict):
                self.assertFalse(forbidden.intersection(value))
                for child in value.values():inspect(child)
            elif isinstance(value,list):
                for child in value:inspect(child)
        inspect(result)

    def test_legacy_conversion_preserves_confidence_and_inference_in_reason(self):
        internal=readable_to_internal(classification(),self.taxonomy)
        internal.pop('_readable_classification');internal.pop('_classification_v4')
        internal['category_basis']='inferred';internal['category_confidence']='低'
        internal['sources']=[{'record_id':'0','url':self.evidence[0]['url']}]
        converted=internal_to_readable(internal,self.taxonomy)
        self.assertEqual(converted['category']['confidence'],'低')
        self.assertIn('推断',converted['category']['classification_reason'])
        self.assertEqual(converted['capability'][0]['capability_name'],'示例能力1')

    def test_model_corrects_one_invalid_reply_and_does_not_parse_reason_prefix(self):
        valid=classification();invalid=copy.deepcopy(valid);invalid['capability']=[]
        class Client:
            calls=0
            def chat(self,*_args,**_kwargs):
                self.calls+=1
                return json.dumps(invalid if self.calls==1 else valid)
        client=Client()
        result=classify_device({'name':'Guard','manufacturer':'Vendor'},self.evidence,self.taxonomy,client)
        self.assertEqual(client.calls,2)
        self.assertEqual(result['_readable_classification'],valid)

    def test_offline_conversion_resume_review_and_graph_keep_public_json_clean(self):
        from backend.app.crawler.site_information_extraction.device_taxonomy_construction.run_device_taxonomy_construction import main
        from backend.app.crawler.site_information_extraction.device_taxonomy_construction.review.apply_device_reviews import apply_reviews
        from backend.app.crawler.site_information_extraction.device_taxonomy_construction.review.review_records import export_review_records,restore_review_records
        from backend.app.knowledge_base.ontology.build_ontology_graph import build_graph,KB
        from backend.app.knowledge_base.query_service.query_knowledge_graph import KnowledgeStore
        from rdflib import RDF
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);input_dir=root/'input';input_dir.mkdir()
            (input_dir/'body.md').write_text(self.evidence[0]['text'],encoding='utf-8')
            legacy=readable_to_internal(classification(),self.taxonomy)
            legacy.pop('_readable_classification');legacy.pop('_classification_v4')
            legacy['category_evidence']={'record_id':'0','quote':self.evidence[0]['text']}
            legacy['capabilities'][0]['evidence']=copy.deepcopy(legacy['category_evidence'])
            legacy.update(device_id=str(uuid4()),name='Guard',manufacturer='Vendor',device_form='软件',region='美国',device_specs='Encrypts messages.',
                          sources=[{'record_id':'0','url':self.evidence[0]['url'],'description':'Original description','markdown_file':'body.md'}],
                          cve_search={'status':'matched'},vulnerabilities=[{'cve_id':'CVE-2025-71178'}],review_status='pending',classification_status='suggested')
            source=input_dir/'devices.json';source.write_text(json.dumps([to_canonical(legacy)]),encoding='utf-8')
            original=source.read_bytes()
            (input_dir/'taxonomy.json').write_text(json.dumps(self.taxonomy),encoding='utf-8')
            output=root/'v4'
            command=['run','--input',str(source),'--output-dir',str(output),'--sample-size','0','--convert-classification']
            with patch('sys.argv',command),patch('backend.app.integrations.llm.deepseek_client.DeepSeekClient',side_effect=AssertionError('Offline conversion called model')):
                main()
            records=json.loads((output/'devices.json').read_text(encoding='utf-8'))
            self.assertEqual(set(records[0]['classification']),{'category','capability'})
            self.assertEqual(records[0]['cve'],legacy['vulnerabilities'])
            self.assertEqual(source.read_bytes(),original)
            with patch('sys.argv',command+['--resume']):main()
            self.assertEqual(records,json.loads((output/'devices.json').read_text(encoding='utf-8')))
            audit_path=output/'review_records.json';audit_bytes=audit_path.read_bytes()
            checkpoint_bytes=(output/'devices.json').read_bytes()
            audit_path.unlink()
            with patch('sys.argv',command+['--resume']),self.assertRaises(FileNotFoundError):main()
            self.assertEqual((output/'devices.json').read_bytes(),checkpoint_bytes)
            audit_path.write_bytes(audit_bytes)
            internal=[to_internal(records[0])]
            review={'device_id':internal[0]['device_id'],'status':'已审核','reviewer':'Expert','reviewed_at':'2026-11-26',
                    'classification':copy.deepcopy(records[0]['classification'])}
            apply_reviews(internal,[review],self.taxonomy,{internal[0]['device_id']:self.evidence},strict_v4=True)
            audits=export_review_records(internal)
            restored=[to_internal(to_canonical(internal[0]))]
            self.assertEqual(restored[0]['review_status'],'pending')
            with self.assertRaises(ValueError):restore_review_records(restored,[])
            other=copy.deepcopy(restored[0]);other['device_id']=str(uuid4())
            pending=[copy.deepcopy(restored[0]),other]
            with self.assertRaises(ValueError):restore_review_records(pending,audits)
            self.assertEqual(pending[0]['review_status'],'pending')
            restore_review_records(restored,audits)
            graph=build_graph(self.taxonomy,restored)
            subject=KB[legacy['device_id']]
            self.assertIn((subject,RDF.type,KB[legacy['category_id']]),graph)
            file=root/'graph.ttl';graph.serialize(file,format='turtle')
            store=KnowledgeStore(file,self.taxonomy)
            self.assertEqual(store.detail(legacy['device_id'])['review_status'],'approved')
            self.assertEqual(len(store.records(review_status='approved')),1)
            altered=copy.deepcopy(audits);altered[0]['classification']['category']['classification_reason']='Changed judgement'
            with self.assertRaises(ValueError):restore_review_records(restored,altered)

    def test_input_audit_can_cover_more_devices_than_selected_sample(self):
        from backend.app.crawler.site_information_extraction.device_taxonomy_construction.run_device_taxonomy_construction import main
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'body.md').write_text(self.evidence[0]['text'],encoding='utf-8')
            records=[{'name':'Guard','vendor':'Vendor','device_form':'软件','region':'美国','device_specs':'Protects messages.',
                'metadata':{'device_id':str(uuid4()),'confidence':'高','sources':[{'url':self.evidence[0]['url'],'markdown_file':'body.md','description':'Original'}]},
                'classification':classification()} for _ in range(2)]
            source=root/'devices.json';source.write_text(json.dumps(records),encoding='utf-8')
            (root/'taxonomy.json').write_text(json.dumps(self.taxonomy),encoding='utf-8')
            (root/'review_records.json').write_text(json.dumps([{'device_id':r['metadata']['device_id'],'status':'待审核'} for r in records]),encoding='utf-8')
            output=root/'sample'
            with patch('sys.argv',['run','--input',str(source),'--output-dir',str(output),'--sample-size','1','--convert-classification']):main()
            self.assertEqual(len(json.loads((output/'devices.json').read_text(encoding='utf-8'))),1)

    def test_resume_rejects_catalog_edit_even_when_version_is_unchanged(self):
        from backend.app.crawler.site_information_extraction.device_taxonomy_construction.run_device_taxonomy_construction import main
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'body.md').write_text(self.evidence[0]['text'],encoding='utf-8')
            identifier=str(uuid4())
            record={'name':'Guard','vendor':'Vendor','device_form':'软件','region':'美国','device_specs':'Protects messages.',
                    'metadata':{'device_id':identifier,'confidence':'高','sources':[{'url':self.evidence[0]['url'],'markdown_file':'body.md','description':'Original'}]},
                    'classification':classification()}
            source=root/'devices.json';source.write_text(json.dumps([record]),encoding='utf-8')
            catalog=root/'taxonomy.json';catalog.write_text(json.dumps(self.taxonomy),encoding='utf-8')
            (root/'review_records.json').write_text(json.dumps([{'device_id':identifier,'status':'待审核'}]),encoding='utf-8')
            output=root/'new'
            command=['run','--input',str(source),'--output-dir',str(output),'--sample-size','0','--convert-classification']
            with patch('sys.argv',command):main()
            original=(output/'taxonomy.json').read_bytes()
            edited=copy.deepcopy(self.taxonomy);edited['classes'][0]['definition']+=' Changed definition'
            catalog.write_text(json.dumps(edited),encoding='utf-8')
            with patch('sys.argv',command+['--resume']),self.assertRaises(SystemExit):main()
            self.assertEqual((output/'taxonomy.json').read_bytes(),original)


if __name__=='__main__':unittest.main()
