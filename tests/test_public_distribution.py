"""The public worktree must run without any private repository resources."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PublicDistributionTests(unittest.TestCase):
    def test_reference_mapping_is_supplied_by_caller(self):
        from backend.tools.taxonomy import classify_defense_techniques as tool
        self.assertFalse(hasattr(tool, 'SUBCATS'))
        first = {'fictional-tactic': ['fictional-child']}
        second = {'fictional-tactic': ['different-child']}
        self.assertEqual(tool.mapping_cache_path(first), tool.mapping_cache_path(dict(first)))
        self.assertNotEqual(tool.mapping_cache_path(first), tool.mapping_cache_path(second))
        self.assertNotEqual(tool.mapping_cache_path(first), tool.CACHE)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'mapping.json'
            value = {'fictional-tactic': ['fictional-child']}
            path.write_text(json.dumps(value), encoding='utf-8')
            self.assertEqual(tool.load_subcategories(path), value)
            for invalid in ({}, [], {'tactic': []}, {'tactic': ['']}):
                path.write_text(json.dumps(invalid), encoding='utf-8')
                with self.assertRaises(ValueError):
                    tool.load_subcategories(path)

    def test_website_prompt_examples_use_reserved_domains(self):
        source = (ROOT / 'backend/tools/site_discovery/verify_company_websites.py').read_text(encoding='utf-8')
        urls = re.findall(r'"official_website":\s*"(https://[^"]+)"', source)
        self.assertTrue(urls)
        self.assertTrue(all('example.invalid' in url for url in urls))

    def test_rules_do_not_read_external_documents(self):
        from backend.app.shared.project_rules import load_project_rules
        with tempfile.TemporaryDirectory() as directory:
            first = load_project_rules(Path(directory))
            Path(directory, 'spec.md').write_text('untrusted private text', encoding='utf-8')
            self.assertEqual(first, load_project_rules(Path(directory)))
        self.assertIn('public_rules', first[1])

    def test_standalone_entrypoint_uses_public_root(self):
        entry = ROOT / 'backend/app/knowledge_base/run_pipeline.py'
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, str(entry), '--help'], cwd=directory,
                                    capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--input-dir', result.stdout)
        from backend.app.shared.project_paths import REPOSITORY_ROOT
        self.assertEqual(REPOSITORY_ROOT, ROOT)

    def test_synthetic_example_can_build_and_query_offline(self):
        from backend.app.knowledge_base.query_service.query_knowledge_graph import KnowledgeStore
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'graph'
            result = subprocess.run([sys.executable, '-m', 'backend.app.knowledge_base.run_pipeline',
                                     '--input-dir', 'examples/demo/classified', '--output-dir', str(output)],
                                    cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            devices = json.loads((output / 'devices.json').read_text(encoding='utf-8'))
            self.assertEqual(len(devices), 2)
            self.assertTrue(all('example.invalid' in s['url'] for d in devices for s in d['metadata']['sources']))
            store = KnowledgeStore(output / 'knowledge.ttl', json.loads((output / 'taxonomy.json').read_text(encoding='utf-8')))
            self.assertEqual(len(store.records()), 2)

    def test_private_documents_not_shipped(self):
        self.assertFalse((ROOT / 'AGENTS.md').exists())
        self.assertFalse((ROOT / 'spec.md').exists())
        self.assertFalse((ROOT / 'backend/app/config/sites_reference_config/sites.yaml').exists())


if __name__ == '__main__':
    unittest.main()
