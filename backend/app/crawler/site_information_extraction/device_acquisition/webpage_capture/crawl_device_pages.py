"""重新抓取候选网页，保存设备数组与独立页面审计。"""
import asyncio
import copy
import hashlib
import json
from urllib.parse import urlsplit

import scrapy
from tqdm import tqdm
from scrapy.http import HtmlResponse

from backend.app.crawler.shared.web_access.normalize_urls import normalize_url
from backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.assemble_device_record import DeviceRecordAssembler
from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.device_batch_store import DeviceBatchStore
from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.save_page_markdown import save_page_markdown
from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.write_review_report import write_review_report
from backend.app.crawler.site_information_extraction.device_acquisition.content_extraction.extract_webpage_markdown import extract_webpage_markdown
from backend.app.crawler.site_information_extraction.device_acquisition.webpage_capture.filter_non_html_redirects import is_non_html_url


class DevicePageSpider(scrapy.Spider):
    name='device_page_search'

    def __init__(self, sites, extractor, output_dir, max_pages, model_concurrency=1000, skip_cves=False, cve_enricher=None, resume=False, *args, **kwargs):
        super().__init__(*args,**kwargs)
        if model_concurrency < 1:
            raise ValueError('模型并发数必须大于 0')
        self.sites=sites
        self.extractor=extractor
        self.output_dir=output_dir
        self.max_pages=max_pages
        self.model_semaphore=asyncio.Semaphore(model_concurrency)
        self.resume_inventory=None
        self.checkpoint_directory=output_dir/'resume_checkpoints'
        self.checkpoint_directory.mkdir(parents=True,exist_ok=True)
        if resume:
            from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.resume_inventory import inspect_resume_batch
            self.resume_inventory=inspect_resume_batch(output_dir)
        self.store=DeviceBatchStore(output_dir,resume=resume)
        self.record_assembler=DeviceRecordAssembler(output_dir/'identity_registry.json')
        self.region_resolver=None
        self.blocked_hosts=set()
        self.total_pages=0
        self.completed_pages=0
        self.progress={}
        self.cve_enricher=cve_enricher
        if not skip_cves and cve_enricher is None:
            from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import AcquisitionCveEnricher
            from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.search_cve_records import CveSearcher
            self.cve_enricher=AcquisitionCveEnricher(CveSearcher(output_dir/'cve_cache'),query_log=output_dir/'cve_search_log.jsonl')

    def prepare_page_requests(self):
        requests=[]
        seen=set()
        for index,site in enumerate(self.sites):
            selected=0
            host=urlsplit(site['entry']).hostname
            for edge in site['edges']:
                url=normalize_url(edge['target'])
                if not url or url in seen or urlsplit(url).hostname != host or is_non_html_url(url):
                    continue
                if self.max_pages and selected >= self.max_pages:
                    continue
                seen.add(url);selected+=1
                action=(self.resume_inventory or {}).get('actions',{}).get(url)
                if action and action.startswith('skip_'):
                    continue
                meta={'site_index':index,'site_host':host,'source':edge.get('source'),'requested_url':url}
                saved=(self.resume_inventory or {}).get('pages',{}).get(url,{})
                if saved.get('markdown_file'):
                    meta['saved_markdown_file']=saved['markdown_file']
                    meta['saved_url']=saved['url']
                requests.append(scrapy.Request(url,callback=self.parse_page,errback=self.request_failed,
                    meta=meta,dont_filter=True))
        self.total_pages=len(seen)
        self.progress={
            'access':tqdm(total=self.total_pages,initial=len(self.store.pages),desc='页面访问',position=0),
            'extraction':tqdm(total=self.total_pages,initial=sum(action.startswith('skip_') for action in (self.resume_inventory or {}).get('actions',{}).values()),desc='产品提取',position=1),
            'cve':tqdm(total=len(self.store.devices),initial=(self.resume_inventory or {}).get('cve_complete',0),desc='CVE',position=2)}
        self.store.report(self.total_pages)
        return requests

    async def start(self):
        requests=self.prepare_page_requests()
        if self.resume_inventory and self.cve_enricher is not None:
            for identifier in self.resume_inventory['cve_pending_ids']:
                snapshot=copy.deepcopy(self.store.devices[identifier])
                await asyncio.to_thread(self.cve_enricher.enrich,snapshot)
                self.store.apply_cve(identifier,snapshot)
                self.progress['cve'].update(1)
        for request in requests:
            if request.meta.get('saved_markdown_file'):
                response=HtmlResponse(request.meta['saved_url'],request=request,body=b'<html></html>',encoding='utf-8')
                await self.parse_page(response)
            else:
                yield request

    def record_page(self, record):
        previous=record.get('requested_url',record['url']) in self.store.pages
        self.store.record_page(record)
        if self.progress:
            if not previous:
                self.progress['access'].update(1)
            self.progress['extraction'].update(1)
        self.completed_pages=len(self.store.pages)
        self.store.report(self.total_pages)
        print(f"页面 {self.completed_pages}/{self.total_pages} | {record['processing_status']} | 设备 {len(record.get('device_ids',[]))} | {record['url']}",flush=True)

    def request_failed(self, failure):
        request=failure.request
        self.record_page({'url':request.url,'requested_url':request.meta['requested_url'],'source':request.meta.get('source'),
                          'processing_status':'unsuccess','failure_reason':failure.getErrorMessage()[:250],'device_ids':[]})

    async def parse_page(self,response):
        from backend.app.shared.json_storage import write_json
        from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema import ProductExtraction
        checkpoint_path=self.checkpoint_directory/(hashlib.sha256(normalize_url(response.meta.get('requested_url',response.url)).encode()).hexdigest()+'.json')
        checkpoint=json.loads(checkpoint_path.read_text(encoding='utf-8')) if checkpoint_path.exists() else {}
        site=self.sites[response.meta['site_index']]
        audit={'url':response.url,'requested_url':response.meta.get('requested_url',response.request.url),
               'site_entry':site['entry'],'source':response.meta.get('source'),'http_status':response.status,'device_ids':[]}
        if response.status in (403,429):
            self.blocked_hosts.add(response.meta['site_host'])
        if not 200 <= response.status < 300 or not isinstance(response,HtmlResponse):
            audit.update(processing_status='unsuccess',failure_reason=f'HTTP {response.status}' if not 200 <= response.status < 300 else '响应不是 HTML')
            self.record_page(audit);return
        audit['processing_status']='success'
        try:
            saved_path=response.meta.get('saved_markdown_file')
            if saved_path:
                from pathlib import Path
                path=Path(saved_path)
                if not path.is_absolute():
                    path=self.output_dir/path
                markdown=path.read_text(encoding='utf-8')
                if markdown.startswith('来源 URL: '):
                    markdown=markdown.split('\n\n',1)[1].rstrip('\n')
            else:
                markdown=extract_webpage_markdown(response.text,response.url)
            if not markdown:
                raise ValueError('正文为空')
            audit['markdown_file']=saved_path or save_page_markdown(self.output_dir,site['name'],site['entry'],response.url,markdown)
            checkpoint.update(url=response.url,requested_url=audit['requested_url'],markdown_file=audit['markdown_file'])
            write_json(checkpoint_path,checkpoint)
        except Exception as exc:
            self.store.append_log('extraction_issues.jsonl',{'url':response.url,'stage':'content_extraction','reason':str(exc),'error_type':type(exc).__name__})
            self.record_page(audit);return
        try:
            if self.region_resolver is None:
                from backend.app.crawler.site_information_extraction.device_acquisition.region_resolution.resolve_website_region import WebsiteRegionResolver
                self.region_resolver=WebsiteRegionResolver(self.crawler,self.extractor,self.output_dir/'region_cache')
            async with self.model_semaphore:
                evidence=checkpoint.get('evidence') or await self.region_resolver.resolve(site['entry'],response.url,markdown)
                if not evidence or evidence.get('region') not in ('美国','台湾'):
                    audit['region_evidence']=evidence
                    self.store.append_log('extraction_issues.jsonl',{'url':response.url,'stage':'region_resolution','reason':(evidence or {}).get('reason','缺少地区上下文')})
                    self.record_page(audit);return
                context={**evidence,'website_entry':site['entry'],'website_name_reference':site.get('name','')}
                if 'extraction' in checkpoint:
                    result=ProductExtraction.model_validate(checkpoint['extraction'])
                else:
                    result=await self.extractor.extract_products(response.url,markdown,context)
                    checkpoint.update(evidence=evidence,extraction=result.model_dump(mode='json'),url=response.url,markdown_file=audit['markdown_file'],products={})
                    write_json(checkpoint_path,checkpoint)
            audit['region_evidence']=evidence
            if not checkpoint.get('rejections_saved'):
                for rejected_index,rejected in enumerate(result.rejected_products):
                    self.store.reject({**rejected.model_dump(),'url':response.url,'markdown_file':audit['markdown_file']},operation_id=checkpoint_path.stem+':reject:'+str(rejected_index))
                checkpoint['rejections_saved']=True
                write_json(checkpoint_path,checkpoint)
            audit['rejected_products']=len(result.rejected_products)
            for product_index,product in enumerate(result.products):
                if product.region != evidence['region']:
                    self.store.reject({'name':product.name,'missing_fields':['region'],'reason':'模型地区与程序核验结果不一致','url':response.url,'markdown_file':audit['markdown_file']},operation_id=checkpoint_path.stem+':region:'+str(product_index))
                    audit['rejected_products']+=1
                    continue
                record=self.record_assembler.assemble(product,site['entry'],response.url,audit['markdown_file'],evidence)
                completed=checkpoint.get('products',{}).get(str(product_index))
                if completed:
                    identifier=completed['metadata']['device_id']
                    if identifier not in audit['device_ids']:
                        audit['device_ids'].append(identifier)
                    continue
                if hasattr(self.extractor,'polish_specs'):
                    try:
                        async with self.model_semaphore:
                            record['device_specs']=await self.extractor.polish_specs(product.name,product.device_specs,markdown)
                        self.store.append_log('specs_polish_log.jsonl',{'device_id':record['metadata']['device_id'],'url':response.url,'status':'polished'})
                    except Exception as exc:
                        self.store.append_log('specs_polish_log.jsonl',{'device_id':record['metadata']['device_id'],'url':response.url,'status':'original_preserved','reason':str(exc),'error_type':type(exc).__name__})
                saved=self.store.upsert_device(record,operation_id=checkpoint_path.stem+':product:'+str(product_index))
                checkpoint.setdefault('products',{})[str(product_index)]=copy.deepcopy(saved)
                write_json(checkpoint_path,checkpoint)
                if saved['metadata']['device_id'] not in audit['device_ids']:
                    audit['device_ids'].append(saved['metadata']['device_id'])
            checkpoint['complete']=True
            write_json(checkpoint_path,checkpoint)
        except Exception as exc:
            self.store.append_log('extraction_issues.jsonl',{'url':response.url,'stage':'attribute_extraction','reason':str(exc),'error_type':type(exc).__name__})
        self.record_page(audit)
        # The on-disk basic record exists before any CVE network request.
        if self.cve_enricher is not None:
            for identifier in audit['device_ids']:
                snapshot=copy.deepcopy(self.store.devices[identifier])
                await asyncio.to_thread(self.cve_enricher.enrich,snapshot)
                self.store.apply_cve(identifier,snapshot)
                if self.progress:
                    self.progress['cve'].total=max(self.progress['cve'].total,len(self.store.devices))
                    self.progress['cve'].update(1)
                self.store.report(self.total_pages)

    def closed(self,reason):
        for progress in self.progress.values():
            progress.close()
        self.store.flush()
        self.store.report(self.total_pages,reason)
        write_review_report(self.output_dir)
