import unittest
P='backend.app.crawler.site_capture.result_processing.url_word_analysis.'
from backend.app.crawler.site_capture.result_processing.url_word_analysis.url_parsing import parse_url_path
from backend.app.crawler.site_capture.result_processing.url_word_analysis.frequency_count import count_url_words, load_capture_urls
from backend.app.crawler.site_capture.result_processing.url_word_analysis.visualization import render_word_cloud, render_frequency_bars
from backend.app.crawler.site_capture.result_processing.site_links import capture_paths

class UrlFrequencyRulesTests(unittest.TestCase):
    def test_path_only_global_blacklist_and_full_words(self):
        parse=parse_url_path
        words=parse.tokenize_url_path('https://security.example/en-US/JP/ja/AI/IT/products-and-security%20solutions.html?news=secret#topic')
        self.assertEqual(words,['products','security','solutions'])
        self.assertEqual(parse.tokenize_url_path('https://example.com/encryption/campaigns/123/security-security'),['encryption','campaigns','security','security'])

    def test_unique_urls_occurrences_and_document_counts(self):
        count=count_url_words.count_url_words
        rows=count(['https://x/security-security','https://x/security-security','https://x/security'])
        self.assertEqual(rows,[{'word':'security','occurrences':3,'url_count':2}])

    def test_color_linear_and_equal_frequency(self):
        render=render_word_cloud
        low=render.frequency_rgb(1,1,3);mid=render.frequency_rgb(2,1,3);high=render.frequency_rgb(3,1,3)
        self.assertEqual(high,(23,54,93))
        for a,b,c in zip(low,mid,high):self.assertLessEqual(abs((a+c)/2-b),1)
        self.assertEqual(render.frequency_rgb(5,5,5),high)

    def test_bar_top_twenty_and_ties(self):
        rank=render_frequency_bars.rank_top_words
        rows=rank({str(i):100-i for i in range(30)})
        self.assertEqual(len(rows),20)
        self.assertEqual(rank({'b':2,'a':2}),[('a',2),('b',2)])

class UrlFrequencyInputTests(unittest.TestCase):
    def test_loader_uses_edges_instead_of_stale_frequency_table(self):
        import json
        import tempfile
        from pathlib import Path
        loader=load_capture_urls.load_capture_urls
        count=count_url_words.count_url_words
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'input.json'
            path.write_text(json.dumps({'sites':[{'edges':[{'target':'https://example.com/en/security'}, {'target':'https://example.com/en/security'}, {'target':'not-a-url'}]}],'word_frequency':[{'word':'stale','occurrences':999}]}),encoding='utf-8')
            urls,report=loader(path)
            self.assertEqual(report['invalid_edge_targets'],1)
            self.assertEqual(count(urls),[{'word':'security','occurrences':1,'url_count':1}])

    def test_empty_filtered_input_reports_error_without_creating_output(self):
        import json
        import tempfile
        import subprocess
        import sys
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'input.json';output=root/'output'
            source.write_text(json.dumps({'sites':[{'edges':[{'target':'https://example.com/en-us/and/index.html'}]}]}),encoding='utf-8')
            result=subprocess.run([sys.executable,'-m','backend.app.crawler.site_capture.result_processing.url_word_analysis.run_word_frequency_charts','--input',str(source),'--output-dir',str(output)],capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertIn('No words remain',result.stderr)
            self.assertFalse(output.exists())

    def test_latest_capture_preferred_and_bar_limit_enforced(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        paths=capture_paths
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.object(paths,'HERE',root):
                self.assertEqual(paths.default_capture_input(),root/'results/site_links/historical_capture/accessible_site_links_and_url_word_counts.json')
                latest=root/'results/site_links/latest_capture/accessible_site_links_and_url_word_counts.json';latest.parent.mkdir(parents=True);latest.write_text('{}',encoding='utf-8')
                self.assertEqual(paths.default_capture_input(),latest)
        rank=render_frequency_bars.rank_top_words
        with self.assertRaises(ValueError):rank({'security':1},21)
