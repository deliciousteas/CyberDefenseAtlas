import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import asyncio

from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.resume_inventory import inspect_resume_batch, prepare_resume_batch
from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.device_batch_store import DeviceBatchStore


class ResumeInventoryTests(unittest.TestCase):
    def test_saved_markdown_is_processed_without_yielding_network_request(self):
        from backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.crawl_device_pages import DevicePageSpider
        class Resolver:
            async def resolve(self,entry,url,markdown):
                self.markdown=markdown
                return {'reason':'out_of_scope'}
        with TemporaryDirectory() as temporary:
            root=Path(temporary)
            url='https://example.com/product'
            sites=[{'name':'Vendor','entry':'https://example.com/','edges':[{'target':url}]}]
            (root/'devices.json').write_text('[]',encoding='utf-8')
            (root/'sample_urls.json').write_text(json.dumps({'sites':sites}),encoding='utf-8')
            (root/'body.md').write_text('来源 URL: '+url+'\n\nSaved body\n',encoding='utf-8')
            (root/'page_processing.jsonl').write_text(json.dumps({'url':url,'processing_status':'success','markdown_file':'body.md'})+'\n',encoding='utf-8')
            spider=DevicePageSpider(sites,None,root,0,skip_cves=True,resume=True)
            spider.region_resolver=Resolver()
            async def consume():
                return [request async for request in spider.start()]
            self.assertEqual(asyncio.run(consume()),[])
            self.assertEqual(spider.region_resolver.markdown,'Saved body')
            for progress in spider.progress.values():
                progress.close()

    def test_reject_operation_is_idempotent_across_restart(self):
        with TemporaryDirectory() as temporary:
            store=DeviceBatchStore(temporary)
            store.reject({'name':'rejected'},operation_id='page:reject:0')
            resumed=DeviceBatchStore(temporary,resume=True)
            resumed.reject({'name':'rejected'},operation_id='page:reject:0')
            self.assertEqual(resumed.rejected_count,1)
            self.assertEqual(len((Path(temporary)/'rejected_products.jsonl').read_text(encoding='utf-8').splitlines()),1)

    def test_incomplete_checkpoint_overrides_legacy_success(self):
        with TemporaryDirectory() as temporary:
            directory=Path(temporary)
            (directory/'devices.json').write_text('[]',encoding='utf-8')
            (directory/'sample_urls.json').write_text('{"sites": []}',encoding='utf-8')
            page={'url':'https://example.com/product','processing_status':'success','rejected_products':0}
            (directory/'page_processing.jsonl').write_text(json.dumps(page)+'\n',encoding='utf-8')
            (directory/'resume_checkpoints').mkdir()
            checkpoint=directory/'resume_checkpoints'/'page.json'
            checkpoint.write_text(json.dumps({'url':page['url'],'complete':False}),encoding='utf-8')
            self.assertEqual(inspect_resume_batch(directory)['actions'][page['url']],'resume_extraction')
            checkpoint.write_text(json.dumps({'url':page['url'],'complete':True}),encoding='utf-8')
            self.assertEqual(inspect_resume_batch(directory)['actions'][page['url']],'skip_extraction_complete')

    def test_corrupt_log_prevents_snapshot_preparation(self):
        with TemporaryDirectory() as temporary:
            directory=Path(temporary)
            (directory/'devices.json').write_text('[]',encoding='utf-8')
            (directory/'sample_urls.json').write_text('{"sites": []}',encoding='utf-8')
            (directory/'rejected_products.jsonl').write_text('{broken',encoding='utf-8')
            with self.assertRaises(ValueError):
                prepare_resume_batch(directory)
            self.assertFalse((directory/'resume_snapshots').exists())
