"""历史 v3 保持可读；模型生成及新版约束由 test_taxonomy_v4 覆盖。"""
import json
import unittest
from uuid import uuid4
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.legacy_classification_schema import ClassificationSuggestion
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.load_taxonomy_catalog import load_taxonomy
from backend.app.shared.device_records.record_formats import to_internal,to_canonical


class HistoricalTaxonomyV3Tests(unittest.TestCase):
    def test_v3_schema_keeps_original_inference_constraints(self):
        data={'category_id':'old_class','category_confidence':'低','category_basis':'inferred',
              'category_evidence':None,'reason':'Historical judgement',
              'capabilities':[{'capability_id':'old_cap','confidence':'低','basis':'inferred','reason':'Historical inference','evidence':None}]}
        self.assertEqual(ClassificationSuggestion.model_validate(data).category_confidence,'低')
        data['category_confidence']='高'
        with self.assertRaises(ValueError):ClassificationSuggestion.model_validate(data)

    def test_v3_read_and_legacy_roundtrip_do_not_invent_new_confidence(self):
        taxonomy=load_taxonomy()
        child=next(c for c in taxonomy['classes'] if c['level']==2)
        record={'name':'Guard','vendor':'Vendor','device_form':'软件','region':'美国','device_specs':'Original description',
                'metadata':{'device_id':str(uuid4()),'confidence':'高','sources':[]},
                'classification':{'category_id':child['id'],'category_evidence':None,'category_confidence':'低',
                 'category_basis':'inferred','classification_reason':'Historical judgement','capabilities':[],
                 'review_status':'pending','classification_status':'suggested'}}
        before=json.dumps(record,sort_keys=True)
        internal=to_internal(record)
        self.assertEqual(internal['category_id'],child['id'])
        self.assertEqual(to_canonical(internal)['classification'],record['classification'])
        self.assertEqual(json.dumps(record,sort_keys=True),before)


if __name__=='__main__':unittest.main()
