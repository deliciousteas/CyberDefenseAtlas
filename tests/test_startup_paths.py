import json
from importlib import import_module
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
P='backend.app.knowledge_base.'

class StartupConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        (self.root/'frontend/dist').mkdir(parents=True);(self.root/'frontend/dist/index.html').touch()
        self.new=self.root/'backend/app/knowledge_base/results/graph_batches/demo'
        self.old=self.root/'backend/app/knowledge_base/results/legacy_demo'
    def tearDown(self):self.temp.cleanup()
    def batch(self,path):
        path.mkdir(parents=True,exist_ok=True);(path/'knowledge.ttl').touch();(path/'taxonomy.json').write_text('{}',encoding='utf-8')
    def resolve(self,*args,**kwargs):
        return import_module('backend.app.knowledge_base.query_service.startup_config').resolve_startup(*args,repository_root=self.root,**kwargs)
    def test_history_fallback_and_new_precedence(self):
        self.batch(self.old)
        self.assertEqual(self.resolve()['data_source'],'historical')
        self.batch(self.new)
        self.assertEqual(self.resolve()['output_directory'],self.new)
    def test_partial_new_batch_is_error_not_silent_fallback(self):
        self.batch(self.old);self.new.mkdir(parents=True);(self.new/'knowledge.ttl').touch()
        with self.assertRaises(ValueError):self.resolve()
    def test_explicit_relative_path_uses_project_root(self):
        self.batch(self.root/'custom batch')
        self.assertEqual(self.resolve('custom batch')['output_directory'],self.root/'custom batch')
        with self.assertRaises(ValueError):self.resolve('missing')
    def test_port_precedence_validation_and_static_build(self):
        self.batch(self.old)
        with patch.dict('os.environ',{'KB_API_PORT':'9010'}):
            self.assertEqual(self.resolve()['port'],9010)
            self.assertEqual(self.resolve(port=9011)['port'],9011)
        for port in ('abc',0,65536):
            with self.assertRaises(ValueError):self.resolve(port=port)
        (self.root/'frontend/dist/index.html').unlink()
        with self.assertRaises(ValueError):self.resolve()

class LegacyToolPathsTests(unittest.TestCase):
    def test_cards_preserve_fields_and_language_is_declared_only(self):
        cards=import_module('backend.app.crawler.shared.site_metadata.load_site_cards').load_site_cards
        detect=import_module('backend.app.crawler.shared.site_metadata.detect_declared_language').detect_language
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'sites.yaml';path.write_text('sites:\n  - name: Vendor\n    url: https://example.com\n    region: USA\n    site_type: Enterprise\n',encoding='utf-8')
            record=cards(path)[0]
            self.assertEqual(record['region'],'USA');self.assertEqual(record['site_type'],'Enterprise')
        self.assertEqual(detect('<html lang="zh-TW">')[0],'zh')
        self.assertEqual(detect('<html></html>','en-US')[0],'en')
        self.assertEqual(detect('This text has no declared language')[0],'unknown')

class StartupLaunchIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(__file__).resolve().parents[1]
    def test_cmd_and_powershell_check_from_other_directory(self):
        import os
        import subprocess
        import sys
        if sys.platform!='win32':self.skipTest('Windows launchers')
        with tempfile.TemporaryDirectory() as d:
            env={**os.environ,'KB_API_PORT':'9012'}
            cmd=f'cmd.exe /d /s /c ""{self.root / "start_knowledge_workbench.cmd"}" --check"'
            checked=subprocess.run(cmd,cwd=d,capture_output=True,text=True,env=env,timeout=30)
            self.assertEqual(checked.returncode,0,checked.stderr)
            result=json.loads(checked.stdout)
            self.assertEqual(Path(result['repository_root']),self.root)
            self.assertEqual(result['port'],9012)
            ps=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(self.root/'start_knowledge_workbench.ps1'),'-Check','-Port','9013'],cwd=d,capture_output=True,text=True,env=env,timeout=30)
            self.assertEqual(ps.returncode,0,ps.stderr)
            self.assertEqual(json.loads(ps.stdout)['port'],9013)
    def test_help_does_not_require_static_build(self):
        import subprocess
        import sys
        result=subprocess.run([sys.executable,'-m','backend.app.knowledge_base.serve_knowledge_base','--help'],cwd=self.root,capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('--check',result.stdout)
    def test_old_tools_help_and_offline_checks(self):
        import subprocess
        import sys
        for name in ('check_site_permission.py','check_sites_accessibility.py'):
            result=subprocess.run([sys.executable,str(self.root/'backend/tools/site_checks'/name),'--help'],cwd=self.root,capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse((self.root/'backend/tools/site_checks/serve_kb.py').exists())
        utility=import_module('backend.tools.site_checks.check_sites_accessibility')
        with patch.object(utility,'fetch',return_value=(None,None,'offline test')):
            result=utility.check_site({'name':'A','url':'https://example.com','region':'USA','site_type':'Enterprise'})
            self.assertFalse(result['ok'])
            self.assertEqual(result['region'],'USA')
    def test_real_local_server_static_and_api(self):
        import os
        import socket
        import subprocess
        import sys
        import time
        from urllib.request import urlopen
        # Reserve a free local port, then start a child server. Always terminate it.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'server.log'
            with log.open('wb') as stream:
                # Let the actual venv child exit itself when its input closes.
                # Killing only the Windows launcher can leave its child holding the log.
                child_script=(
                    'import os,runpy,sys,threading; '
                    'threading.Thread(target=lambda: (os.read(sys.stdin.fileno(), 1), os._exit(0)), daemon=True).start(); '
                    f'runpy.run_module({'backend.app.knowledge_base.serve_knowledge_base'!r}, run_name="__main__")'
                )
                process=subprocess.Popen([sys.executable,'-W','ignore','-c',child_script,'--port',str(port)],cwd=self.root,stdin=subprocess.PIPE,stdout=stream,stderr=stream)
                try:
                    base=f'http://127.0.0.1:{port}'
                    for _ in range(100):
                        if process.poll() is not None:self.fail(log.read_text(encoding='utf-8',errors='replace'))
                        try:
                            with urlopen(base+'/api/devices?page_size=1',timeout=1) as response:listing=json.load(response)
                            break
                        except OSError:time.sleep(0.1)
                    else:self.fail('Server did not become ready')
                    self.assertGreater(listing['total'],0)
                    with urlopen(base,timeout=3) as response:self.assertEqual(response.status,200)
                    with urlopen(base+'/api/taxonomy',timeout=3) as response:self.assertIn('classes',json.load(response))
                    identifier=listing['items'][0]['device_id']
                    with urlopen(base+'/api/devices/'+identifier,timeout=3) as response:self.assertEqual(json.load(response)['device_id'],identifier)
                finally:
                    process.stdin.close()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)

class LegacyReportTests(unittest.TestCase):
    def test_relative_input_and_report_paths_use_repository_root(self):
        import contextlib
        import io
        import sys
        for name in ('check_site_permission', 'check_sites_accessibility'):
            utility=import_module('backend.tools.site_checks.'+name)
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                arguments=[name,'--json','nested/report.json']
                if name == 'check_sites_accessibility':
                    arguments += ['--file','inputs/sites.yaml']
                with patch.object(utility,'REPOSITORY_ROOT',root),patch.object(utility,'load_site_cards',return_value=[]) as load,patch.object(sys,'argv',arguments),contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(utility.main(),0)
                self.assertEqual(json.loads((root/'nested/report.json').read_text(encoding='utf-8')),[])
                if name == 'check_sites_accessibility':
                    load.assert_called_once_with(root/'inputs/sites.yaml')

    def test_both_tools_save_reports_to_explicit_nested_path_without_network(self):
        import contextlib
        import io
        import sys
        for name in ('check_site_permission','check_sites_accessibility'):
            utility=import_module('backend.tools.site_checks.'+name)
            with tempfile.TemporaryDirectory() as d:
                output=Path(d)/'nested/report.json'
                with patch.object(utility,'load_site_cards',return_value=[]),patch.object(sys,'argv',[name,'--json',str(output)]),contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(utility.main(),0)
                self.assertEqual(json.loads(output.read_text(encoding='utf-8')),[])
