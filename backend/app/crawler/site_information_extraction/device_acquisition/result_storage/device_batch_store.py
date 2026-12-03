"""设备数组和独立页面、拒绝日志的持久化。"""
from collections import Counter
import copy
import json
from pathlib import Path

from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema import AcquiredDevice
from backend.app.shared.json_storage import write_json


class DeviceBatchStore:
    def __init__(self, output_dir, resume=False):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True,exist_ok=True)
        if (self.output_dir/'devices.json').exists() and not resume:
            raise FileExistsError('新采集不能复用或覆盖已有设备数组')
        self.devices = {}
        self.primary_priorities = {}
        self.pages = {}
        self.rejected_count = 0
        self.mentions = 0
        self.operations = set()
        self.unknown_primary_priorities = set()
        if resume:
            self._restore()
        for name in ('page_processing.jsonl','rejected_products.jsonl','extraction_issues.jsonl','specs_polish_log.jsonl','cve_search_log.jsonl'):
            (self.output_dir/name).touch(exist_ok=True)
        self.flush()

    def _restore(self):
        """Validate saved artifacts before opening any append logs or rewriting devices."""
        from backend.app.crawler.site_information_extraction.device_acquisition.result_storage.resume_inventory import read_json_lines
        records = json.loads((self.output_dir/'devices.json').read_text(encoding='utf-8-sig'))
        for record in records:
            AcquiredDevice.model_validate(record)
            identifier = record['metadata']['device_id']
            if identifier in self.devices:
                raise ValueError('Duplicate device UUID in saved batch')
            self.devices[identifier] = copy.deepcopy(record)
            self.primary_priorities[identifier] = self.priority(record)
            if len(record['metadata']['sources']) > 1:
                self.unknown_primary_priorities.add(identifier)
        for name in ('page_processing.jsonl', 'rejected_products.jsonl', 'extraction_issues.jsonl', 'specs_polish_log.jsonl', 'cve_search_log.jsonl'):
            saved = read_json_lines(self.output_dir/name)
            if name == 'page_processing.jsonl':
                for page in saved:
                    if page['processing_status'] not in ('success', 'unsuccess'):
                        raise ValueError('Invalid saved page status')
                    self.pages[page.get('requested_url', page['url'])] = copy.deepcopy(page)
            elif name == 'rejected_products.jsonl':
                self.rejected_count = len(saved)
        report_path = self.output_dir/'processing_report.json'
        if report_path.exists():
            report = json.loads(report_path.read_text(encoding='utf-8-sig'))
            self.mentions = max(len(self.devices), report['product_mentions'])
        else:
            self.mentions = sum(len(record['metadata']['sources']) for record in records)
        state_path=self.output_dir/'resume_store_state.json'
        if state_path.exists():
            state=json.loads(state_path.read_text(encoding='utf-8'))
            identifiers=[]
            for record in state['devices']:
                AcquiredDevice.model_validate(record)
                identifiers.append(record['metadata']['device_id'])
            if len(identifiers) != len(set(identifiers)) or set(identifiers) != set(state['primary_priorities']):
                raise ValueError('Invalid resume state identities or priorities')
            if not all(isinstance(value,list) and len(value)==2 and isinstance(value[0],int) and isinstance(value[1],str) for value in state['primary_priorities'].values()):
                raise ValueError('Invalid resume priorities')
            if not all(isinstance(state[key],int) and state[key]>=0 for key in ('mentions','rejected_count')):
                raise ValueError('Invalid resume counters')
            if not isinstance(state['operations'],list) or not all(isinstance(value,str) for value in state['operations']):
                raise ValueError('Invalid resume operations')
            self.devices={record['metadata']['device_id']:record for record in state['devices']}
            self.primary_priorities={key:tuple(value) for key,value in state['primary_priorities'].items()}
            self.mentions=state['mentions']
            self.rejected_count=state['rejected_count']
            self.operations=set(state['operations'])
            self.unknown_primary_priorities=set(state.get('unknown_primary_priorities',[]))

    @staticmethod
    def priority(record):
        return (-{'高':3,'中':2,'低':1}[record['metadata']['confidence']], min(source['url'] for source in record['metadata']['sources']))

    def upsert_device(self, record, operation_id=None):
        record = AcquiredDevice.model_validate(record).model_dump(mode='json',exclude_none=True)
        identifier = record['metadata']['device_id']
        if operation_id is not None and operation_id in self.operations:
            return self.devices[identifier]
        self.mentions += 1
        previous = self.devices.get(identifier)
        if previous:
            incoming_priority=self.priority(record)
            wins=incoming_priority < self.primary_priorities[identifier]
            if identifier in self.unknown_primary_priorities:
                wins=incoming_priority[0] < self.primary_priorities[identifier][0]
            if wins:
                primary=record
                self.primary_priorities[identifier]=incoming_priority
                self.unknown_primary_priorities.discard(identifier)
            else:
                primary=previous
            merged = copy.deepcopy(primary)
            sources = {(item['url'],item['markdown_file']):item for item in previous['metadata']['sources']+record['metadata']['sources']}
            merged['metadata']['sources'] = [sources[key] for key in sorted(sources)]
            merged['metadata']['cve_search'] = copy.deepcopy(previous['metadata']['cve_search'])
            if 'cve' in previous:
                merged['cve'] = copy.deepcopy(previous['cve'])
            previous.clear()
            previous.update(merged)
        else:
            self.devices[identifier] = record
            self.primary_priorities[identifier] = self.priority(record)
        if operation_id is not None:
            self.operations.add(operation_id)
        self.flush()
        return self.devices[identifier]

    def apply_cve(self, identifier, enriched):
        current = self.devices[identifier]
        if 'cve' in enriched:
            current['cve'] = copy.deepcopy(enriched['cve'])
        current['metadata']['cve_search'] = {'status':'matched' if current.get('cve') else 'not_matched'}
        self.flush()

    def flush(self):
        # The atomic state is authoritative after interruption; devices.json remains
        # the unchanged public business schema and is repaired from state on resume.
        write_json(self.output_dir/'resume_store_state.json',{
            'devices':[self.devices[key] for key in sorted(self.devices)],
            'primary_priorities':self.primary_priorities,'mentions':self.mentions,
            'unknown_primary_priorities':sorted(self.unknown_primary_priorities),
            'rejected_count':self.rejected_count,'operations':sorted(self.operations)})
        write_json(self.output_dir/'devices.json',[self.devices[key] for key in sorted(self.devices)])

    def append_log(self, filename, record):
        with (self.output_dir/filename).open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(record,ensure_ascii=False)+'\n')

    def reject(self, record, operation_id=None):
        if operation_id is not None and operation_id in self.operations:
            return
        if operation_id is not None:
            # Recover a log append that completed before the state commit.
            for line in (self.output_dir/'rejected_products.jsonl').read_text(encoding='utf-8').splitlines():
                if json.loads(line).get('resume_operation_id') == operation_id:
                    self.operations.add(operation_id)
                    self.flush()
                    return
            record={**record,'resume_operation_id':operation_id}
        self.rejected_count += 1
        self.append_log('rejected_products.jsonl',record)
        if operation_id is not None:
            self.operations.add(operation_id)
        self.flush()

    def record_page(self, record):
        if record['processing_status'] not in ('success','unsuccess'):
            raise ValueError('页面状态只能是 success 或 unsuccess')
        key = record.get('requested_url',record['url'])
        self.pages[key] = copy.deepcopy(record)
        self.append_log('page_processing.jsonl',record)

    def report(self, total_pages, finish_reason='running'):
        report = {'schema_version':'device_acquisition_v4', 'finish_reason':finish_reason,
                  'candidate_urls':total_pages, 'processed_urls':len(self.pages), 'devices':len(self.devices),
                  'product_mentions':self.mentions, 'merged_mentions':self.mentions-len(self.devices),
                  'rejected_products':self.rejected_count,
                  'page_statuses':dict(Counter(page['processing_status'] for page in self.pages.values())),
                  'cve_statuses':dict(Counter(record['metadata']['cve_search']['status'] for record in self.devices.values()))}
        write_json(self.output_dir/'processing_report.json',report)
        return report
