import hashlib
from pathlib import Path
import tempfile
import unittest

from backend.app.shared.project_paths import REPOSITORY_ROOT
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.load_taxonomy_catalog import load_taxonomy


SOURCE = REPOSITORY_ROOT / 'examples/demo/taxonomy.md'


class TaxonomyCatalogSourceTests(unittest.TestCase):
    def test_default_source_and_catalog(self):
        catalog = load_taxonomy()
        self.assertEqual(catalog['source'], SOURCE.relative_to(REPOSITORY_ROOT).as_posix())
        self.assertEqual(catalog['version'], hashlib.sha256(SOURCE.read_text(encoding='utf-8-sig').encode('utf-8')).hexdigest())
        self.assertEqual(sum(item['level'] == 1 for item in catalog['classes']), 6)
        self.assertEqual(sum(item['level'] == 2 for item in catalog['classes']), 26)
        self.assertEqual(len(catalog['capabilities']), 26)
        parents = {item['id'] for item in catalog['classes'] if item['level'] == 1}
        self.assertTrue(all(item['parent_id'] in parents for item in catalog['classes'] if item['level'] == 2))

    def test_custom_source_and_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'catalog.md'
            with self.assertRaises(FileNotFoundError):
                load_taxonomy(path)
            path.write_text(SOURCE.read_text(encoding='utf-8-sig'), encoding='utf-8')
            self.assertEqual(load_taxonomy(path)['source'], path.resolve().as_posix())
            path.write_text('没有分类词表', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'catalog.md'):
                load_taxonomy(path)
