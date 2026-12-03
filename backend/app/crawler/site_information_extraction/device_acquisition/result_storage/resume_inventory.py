"""只读盘点中断批次；访问成功不等于属性提取完成。"""
import json
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter

from backend.app.crawler.shared.web_access.normalize_urls import normalize_url
from backend.app.crawler.site_information_extraction.device_acquisition.cve_enrichment.enrich_device_cves import cve_fingerprint


def read_json_lines(path):
    if not path.exists():return []
    records=[]
    lines=path.read_text(encoding='utf-8-sig').splitlines()
    for index,line in enumerate(lines):
        if not line.strip():continue
        try:records.append(json.loads(line))
        except ValueError as exc:
            raise ValueError(f'{path.name}:{index+1} contains invalid JSON; preserve and repair before resuming') from exc
    return records


def inspect_resume_batch(directory):
    directory=Path(directory)
    devices=json.loads((directory/'devices.json').read_text(encoding='utf-8-sig'))
    ids=[d['metadata']['device_id'] for d in devices]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate device UUID in saved batch')
    pages={normalize_url(p.get('requested_url',p['url'])):p for p in read_json_lines(directory/'page_processing.jsonl')}
    problems={}
    for issue in read_json_lines(directory/'extraction_issues.jsonl'):
        problems.setdefault(normalize_url(issue['url']),[]).append(issue)
    selection=json.loads((directory/'sample_urls.json').read_text(encoding='utf-8-sig'))
    queries={q['device_id']:q for q in read_json_lines(directory/'cve_search_log.jsonl')}
    actions={}
    for url,page in pages.items():
        if page['processing_status']=='unsuccess':
            actions[url]='skip_access_failure';continue
        issues=problems.get(normalize_url(page['url']),[])
        terminal=any(i.get('stage')=='region_resolution' and i.get('reason') in ('out_of_scope','conflicting_evidence') for i in issues)
        failed=any(i.get('stage') in ('attribute_extraction','content_extraction') for i in issues)
        if terminal:actions[url]='skip_region_excluded'
        elif failed:actions[url]='resume_extraction'
        elif 'rejected_products' in page:actions[url]='skip_extraction_complete'
        else:actions[url]='resume_extraction'
    for path in (directory/'resume_checkpoints').glob('*.json'):
        checkpoint=json.loads(path.read_text(encoding='utf-8'))
        url=normalize_url(checkpoint['url'])
        if url not in pages and checkpoint.get('markdown_file'):
            pages[url]={'url':checkpoint['url'],'requested_url':checkpoint.get('requested_url',checkpoint['url']),
                        'markdown_file':checkpoint['markdown_file'],'processing_status':'success'}
        actions[url]='skip_extraction_complete' if checkpoint.get('complete') else 'resume_extraction'
    cve_pending=[]
    for device in devices:
        identifier=device['metadata']['device_id'];query=queries.get(identifier,{})
        if not query.get('completed') or query.get('result_sha256')!=cve_fingerprint(device.get('cve',[])):
            cve_pending.append(identifier)
    return {'devices':len(devices),'pages':pages,'actions':actions,'selection':selection,
            'action_counts':dict(Counter(actions.values())),'cve_pending_ids':cve_pending,
            'cve_complete':len(devices)-len(cve_pending)}


def prepare_resume_batch(directory):
    """Snapshot immutable legacy artifacts before creating any resume metadata."""
    directory=Path(directory)
    inventory=inspect_resume_batch(directory)
    for name in ('rejected_products.jsonl','specs_polish_log.jsonl'):
        read_json_lines(directory/name)
    destination=directory/'resume_snapshots'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    destination.mkdir(parents=True,exist_ok=False)
    hashes={}
    for path in directory.iterdir():
        if path.is_file():
            shutil.copy2(path,destination/path.name)
            hashes[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
    from backend.app.shared.json_storage import write_json
    write_json(destination/'snapshot_hashes.json',hashes)
    write_json(directory/'resume_preparation.json',{
        'snapshot':destination.relative_to(directory).as_posix(),
        'legacy_model_configuration':'unknown',
        'action_counts':inventory['action_counts'],
        'cve_pending_ids':inventory['cve_pending_ids']})
    return inventory
