import unittest
from importlib import import_module
verify = import_module('backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records').verify_product

class ProductVerificationTests(unittest.TestCase):
    def record(self, product):
        return {'cveMetadata': {'state': 'PUBLISHED', 'cveId': 'CVE-2025-71178'}, 'containers': {'cna': {'affected': [{'product': product, 'defaultStatus': 'unaffected', 'versions': [{'status': 'affected', 'version': '0', 'lessThan': '11.08.082025.00'}]}]}}}
    def test_installer_and_normalization(self):
        item, reason = verify(self.record('CRUCIAL Storage Executive Installer'), 'Crucial  Storage Executive')
        self.assertIsNone(reason)
        self.assertEqual(item['product_matches'], ['CRUCIAL Storage Executive Installer'])
        self.assertIn('11.08.082025.00', item['affected_devices'][0]['affected_ranges'])
    def test_description_only_and_boundary(self):
        record = self.record('Other')
        record['containers']['cna']['descriptions'] = [{'value': 'Crucial Storage Executive'}]
        self.assertIsNone(verify(record, 'Crucial Storage Executive')[0])
        self.assertIsNone(verify(self.record('GuardPlus'), 'Guard')[0])
    def test_rejected_and_missing_product(self):
        record = self.record('Guard')
        record['cveMetadata']['state'] = 'REJECTED'
        self.assertIsNone(verify(record, 'Guard')[0])
        self.assertIsNone(verify(self.record(''), 'Guard')[0])
