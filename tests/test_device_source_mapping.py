import importlib
import json
import tempfile
import unittest
from pathlib import Path

import_products = importlib.import_module('backend.app.crawler.site_information_extraction.device_taxonomy_construction.device_records.import_extracted_products').normalize_devices

class SourceMappingTests(unittest.TestCase):
    def test_product_fields_and_hostname_fallback(self):
        for name, entry, expected in [('Vendor', 'https://www.vendor.com:443/', 'Vendor'), ('', 'https://security.vendor.co.uk/', 'security.vendor.co.uk'), ('Vendor', 'https://vendor.com/', 'Vendor')]:
            with self.subTest(entry=entry), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'input.json'
                path.write_text(json.dumps({'sites': [{'name': name, 'entry': entry, 'pages': [{'url': entry, 'products': [{'product_name': 'Product A', 'product_description': 'Original description'}]}]}]}), encoding='utf-8')
                devices, _ = import_products(path)
                self.assertEqual(devices[0]['manufacturer'], expected)
                self.assertEqual(devices[0]['name'], 'Product A')
                self.assertEqual(devices[0]['sources'][0]['description'], 'Original description')
                self.assertNotIn(':443', devices[0]['source_hostname'])

    def test_missing_name_and_invalid_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.json'
            path.write_text(json.dumps({'sites': [{'entry': 'invalid', 'pages': []}]}), encoding='utf-8')
            with self.assertRaises(ValueError):
                import_products(path)
