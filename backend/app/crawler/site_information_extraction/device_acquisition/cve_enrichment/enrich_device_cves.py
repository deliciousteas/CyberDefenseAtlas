"""设备只保存二元匹配结果；查询完成情况与重试依据独立记录。"""
import copy
import hashlib
from datetime import datetime,timezone
import json
from pathlib import Path
from threading import RLock

from backend.app.shared.json_storage import write_json


def cve_fingerprint(values):
    serialized=json.dumps(sorted(values or [],key=lambda item:item['cve_id']),sort_keys=True,ensure_ascii=False)
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()


class AcquisitionCveEnricher:
    def __init__(self,searcher,refresh=False,query_log=None):
        self.searcher=searcher
        self.refresh=refresh
        self.lock=RLock()
        self.completed={}
        self.query_history={}
        self.query_log=None
        if query_log is not None:self.set_query_log(query_log)

    def set_query_log(self,path):
        self.query_log=Path(path)
        if self.query_log.is_file():
            for line in self.query_log.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    entry=json.loads(line)
                    self.query_history[entry['device_id']]=entry

    def enrich(self,record):
        metadata=record.setdefault('metadata',{})
        identifier=metadata['device_id']
        with self.lock:
            history=self.query_history.get(identifier)
            if identifier in self.completed:
                fields=self.completed[identifier]
            elif (not self.refresh and history and history.get('completed')
                  and history.get('result_sha256')==cve_fingerprint(record.get('cve',[]))):
                metadata['cve_search']={'status':'matched' if record.get('cve') else 'not_matched'}
                return record
            else:
                old_summary=metadata.get('cve_search',{})
                internal={'name':record['name'],'vulnerabilities':copy.deepcopy(record.get('cve',[])),
                          '_retry_incomplete':bool(history and not history.get('completed')) or old_summary.get('status')=='incomplete'}
                details={'query':record['name'],'retrieved_at':datetime.now(timezone.utc).isoformat(),'attempted':True,'completed':False}
                try:
                    self.searcher.search(internal)
                    technical=copy.deepcopy(getattr(self.searcher,'last_result',{}))
                    if technical:
                        details.update(technical)
                    else:
                        # Read-only compatibility for historical adapters and injected clients.
                        old_status=internal.get('cve_search',{}).get('status')
                        details['completed']=old_status not in (None,'request_failed','incomplete','not_searched')
                        if old_status=='request_failed':details['error_type']=internal['cve_search'].get('error_type','RequestFailed')
                except Exception as exc:
                    details['error_type']=type(exc).__name__
                if not details['completed']:
                    previous={item['cve_id']:copy.deepcopy(item) for item in record.get('cve',[])}
                    latest={item['cve_id']:copy.deepcopy(item) for item in internal.get('vulnerabilities',[])}
                    internal['vulnerabilities']=list((previous|latest).values())
                values=copy.deepcopy(internal.get('vulnerabilities',[]))
                fields={'cve_search':{'status':'matched' if values else 'not_matched'}}
                if details['completed'] or values or 'cve' in record:
                    fields['cve']=values
                details['device_id']=identifier
                details['result_sha256']=cve_fingerprint(values)
                self.query_history[identifier]=details
                if self.query_log is not None:
                    self.query_log.parent.mkdir(parents=True,exist_ok=True)
                    with self.query_log.open('a',encoding='utf-8') as stream:stream.write(json.dumps(details,ensure_ascii=False)+'\n')
                self.completed[identifier]=fields
            metadata['cve_search']=copy.deepcopy(fields['cve_search'])
            if 'cve' in fields:record['cve']=copy.deepcopy(fields['cve'])
        return record


def enrich_saved_batch(input_path,enricher):
    input_path=Path(input_path)
    payload=json.loads(input_path.read_text(encoding='utf-8-sig'))
    if isinstance(payload,list):records=payload
    elif isinstance(payload,dict) and payload.get('schema_version')=='device_acquisition_v2':
        records=[record for site in payload['sites'] for page in site.get('pages',[]) for record in page.get('products',[])]
    else:raise ValueError('CVE retry requires a devices.json array or explicit legacy v2 batch')
    if enricher.query_log is None:enricher.set_query_log(input_path.parent/'cve_search_log.jsonl')
    enricher.completed.clear()
    for record in records:
        enricher.enrich(record)
        write_json(input_path,payload)
    return payload
