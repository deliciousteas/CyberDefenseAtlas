"""Exercise the responsibilities and local workflow of site capture."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from scrapy.http import HtmlResponse, Request, Response
from twisted.python.failure import Failure


class SiteCaptureLayoutTests(unittest.TestCase):
    def test_accessible_output_follows_json_output(self):
        from backend.app.crawler.site_capture import run_pipeline

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/'new batch/result.json'
            arguments = ['run_pipeline', '--output', str(output)]
            with patch.object(sys, 'argv', arguments), patch.object(run_pipeline, 'load_sites', return_value=([{'name': 'A', 'url': 'https://example.com'}], [])), patch.object(run_pipeline, 'run_capture') as capture:
                run_pipeline.main()
            self.assertEqual(capture.call_args.args[2], output)
            self.assertEqual(capture.call_args.args[3], output.parent/'accessible_sites.yaml')

    def test_existing_output_is_rejected_before_any_request(self):
        import contextlib
        import io
        from backend.app.crawler.site_capture import run_pipeline

        for existing_name in ('result.json', 'accessible.yaml'):
            with self.subTest(existing_name=existing_name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                existing = root/existing_name
                existing.write_text('preserve this result', encoding='utf-8')
                arguments = ['run_pipeline', '--input', str(root/'sites.yaml'), '--output', str(root/'result.json'), '--accessible-output', str(root/'accessible.yaml')]
                with patch.object(sys, 'argv', arguments), patch.object(run_pipeline, 'load_sites', return_value=([{'name': 'A', 'url': 'https://example.com'}], [])), patch.object(run_pipeline, 'run_capture') as capture, contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as raised:
                        run_pipeline.main()
                    self.assertEqual(raised.exception.code, 2)
                    capture.assert_not_called()
                self.assertEqual(existing.read_text(encoding='utf-8'), 'preserve this result')

    def test_accessibility_and_link_capture_are_separate(self):
        from backend.app.crawler.site_capture.site_input.check_site_accessibility import SiteAccessibilitySpider
        from backend.app.crawler.site_capture.link_capture.crawl_site_links import SiteLinkSpider
        from backend.app.crawler.site_capture.result_processing.site_links.build_site_link_results import build_site_link_results

        entries = [{'name': 'A', 'url': 'https://example.com/'}]
        results = {}
        check = SiteAccessibilitySpider(entries=entries, results=results)
        request = check.make_request(entries[0]['url'])
        check.parse_response(HtmlResponse(request.url, request=request, body=b'<a href="/ignored">x</a>'))
        self.assertEqual(len(check.accessible_sites), 1)
        self.assertEqual(results[request.url]['edges'], [])
        capture = SiteLinkSpider(entries=check.accessible_sites, results=results)
        request = capture.make_request(entries[0]['url'])
        capture.parse_response(HtmlResponse(request.url, request=request, body=b'<a href="/en/products/security">a</a><a href="/en/products/security">b</a><a href="https://outside.com">c</a><a href="#same">d</a>'))
        output = build_site_link_results(results, [], 'finished')
        self.assertEqual(output['summary']['unique_child_urls'], 1)
        self.assertEqual(output['word_frequency'][0]['word'], 'products')
        self.assertEqual(results[request.url]['edges'], [{'source': request.url, 'target': 'https://example.com/en/products/security'}])

    def test_failed_checks_and_non_html_discovery_remain_visible(self):
        from backend.app.crawler.site_capture.site_input.check_site_accessibility import SiteAccessibilitySpider
        from backend.app.crawler.site_capture.link_capture.crawl_site_links import SiteLinkSpider

        entries = [{'name': 'A', 'url': 'https://example.com/'}]
        for status in (403, 429, 500):
            results = {}
            check = SiteAccessibilitySpider(entries=entries, results=results)
            request = check.make_request(entries[0]['url'])
            check.parse_response(Response(request.url, request=request, status=status))
            self.assertFalse(check.accessible_sites)
            self.assertFalse(results[request.url]['accessible'])
            self.assertTrue(results[request.url]['error'])
        results = {}
        check = SiteAccessibilitySpider(entries=entries, results=results)
        request = check.make_request(entries[0]['url'])
        failure = Failure(RuntimeError('request failed'))
        failure.request = request
        check.request_failed(failure)
        self.assertEqual(check.checked_count, 1)
        check.parse_response(Response(request.url, request=request))
        capture = SiteLinkSpider(entries=entries, results=results)
        request = capture.make_request(entries[0]['url'])
        capture.parse_response(Response(request.url, request=request))
        self.assertTrue(results[request.url]['accessible'])
        self.assertIn('HTML', results[request.url]['error'])

    def test_local_pipeline_and_offline_charts(self):
        requests = []

        class LocalHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                body = b'User-agent: *\nAllow: /\n' if self.path == '/robots.txt' else b'<html><a href="/en/products/security">device</a></html>'
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain' if self.path == '/robots.txt' else 'text/html')
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), LocalHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix='site capture ') as directory:
                root = Path(directory)
                source = root/'sites.yaml'
                source.write_text(f'sites:\n  - name: Local\n    url: http://127.0.0.1:{server.server_port}/\n', encoding='utf-8')
                output = root/'result.json'
                accessible = root/'accessible.yaml'
                module = 'backend.app.crawler.site_capture.run_pipeline'
                repository = Path(__file__).resolve().parents[1]
                completed = subprocess.run([sys.executable, '-W', 'ignore', '-m', module, '--input', str(source), '--output', str(output), '--accessible-output', str(accessible)], cwd=repository, capture_output=True, text=True, timeout=60)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                payload = json.loads(output.read_text(encoding='utf-8'))
                self.assertEqual(payload['summary']['accessible_entries'], 1)
                self.assertEqual(payload['summary']['unique_child_urls'], 1)
                self.assertEqual(requests.count('/'), 2)
                self.assertTrue(accessible.is_file())
                selected = root/'selected.json'
                classifier = repository/'backend/app/crawler/site_information_extraction/url_classification/filter_product_url_edges.py'
                completed = subprocess.run([sys.executable, str(classifier), '--input', str(output), '--output', str(selected)], cwd=root, capture_output=True, text=True, timeout=15)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertEqual(json.loads(selected.read_text(encoding='utf-8'))['summary']['product_site_pages_num'], 1)
                charts = root/'charts'
                completed = subprocess.run([sys.executable, '-m', 'backend.app.crawler.site_capture.result_processing.url_word_analysis.run_word_frequency_charts', '--input', str(output), '--output-dir', str(charts)], cwd=repository, capture_output=True, text=True, timeout=60)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertTrue((charts/'url_word_cloud.png').is_file())
                self.assertTrue((charts/'url_word_frequency_top.png').is_file())
                self.assertEqual(len(requests), 4)  # Two robots requests and two entry requests.
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_accessible_list_save_failure_stops_link_capture(self):
        from types import SimpleNamespace
        from twisted.internet.defer import succeed
        from backend.app.crawler.site_capture import run_pipeline

        calls = []

        class FakeProcess:
            def create_crawler(self, spider_class):
                calls.append(spider_class)
                return SimpleNamespace(stats=SimpleNamespace(get_value=lambda _key: 'finished'))

            def crawl(self, crawler, **kwargs):
                crawler.spider = SimpleNamespace(accessible_sites=kwargs['entries'], blocked_hosts=set())
                return succeed(None)

            def start(self):
                pass

        with patch.object(run_pipeline, 'CrawlerProcess', return_value=FakeProcess()), patch.object(run_pipeline, 'save_accessible_sites', side_effect=OSError('save failed')), patch.object(run_pipeline, 'save_site_link_results') as save_results:
            with self.assertRaisesRegex(OSError, 'save failed'):
                run_pipeline.run_capture([{'name': 'A', 'url': 'https://example.com'}], [], Path('unused.json'), Path('unused.yaml'))
        self.assertEqual(calls, [run_pipeline.SiteAccessibilitySpider])
        save_results.assert_not_called()

    def test_no_accessible_sites_preserves_failure_records(self):
        from types import SimpleNamespace
        from twisted.internet.defer import succeed
        from backend.app.crawler.site_capture import run_pipeline

        class FakeProcess:
            def create_crawler(self, spider_class):
                return SimpleNamespace(stats=SimpleNamespace(get_value=lambda _key: 'finished'))

            def crawl(self, crawler, **kwargs):
                spider = run_pipeline.SiteAccessibilitySpider(**kwargs)
                request = spider.make_request(kwargs['entries'][0]['url'])
                spider.parse_response(Response(request.url, status=503, request=request))
                crawler.spider = spider
                return succeed(None)

            def start(self):
                pass

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/'result.json'
            accessible = Path(directory)/'accessible.yaml'
            with patch.object(run_pipeline, 'CrawlerProcess', return_value=FakeProcess()):
                run_pipeline.run_capture([{'name': 'A', 'url': 'https://example.com/'}], [], output, accessible)
            result = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(result['summary']['accessible_entries'], 0)
            self.assertEqual(result['sites'][0]['accessibility_status'], 503)
            self.assertTrue(result['sites'][0]['error'])
            self.assertEqual(result['word_frequency'], [])

    def test_no_dynamic_imports_in_first_stage(self):
        import ast
        root = Path(__file__).resolve().parents[1]/'backend/app/crawler/site_capture'
        self.assertTrue(root.is_dir())
        for path in root.rglob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8-sig'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse(any(alias.name == 'importlib' or alias.name.startswith('importlib.') for alias in node.names), path)
                if isinstance(node, ast.ImportFrom):
                    self.assertNotEqual(node.module, 'importlib', path)
                    self.assertEqual(node.level, 0, path)


if __name__ == '__main__':
    unittest.main()
