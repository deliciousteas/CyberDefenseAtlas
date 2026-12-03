"""磁盘使用统一字段；历史格式只在边界适配。"""
import copy
import json
from uuid import UUID, uuid4

RELATION_FIELDS = ('category_id','category_evidence','category_confidence','category_basis','capabilities','review_status','classification_status','classification_reason','review')

def to_internal(record):
    if 'metadata' not in record or all(key in record for key in ('device_id','sources','vulnerabilities')):
        return copy.deepcopy(record)
    r = copy.deepcopy(record)
    meta = r['metadata']
    r['device_id'] = meta['device_id']
    r['manufacturer'] = r.get('vendor')
    r['sources'] = copy.deepcopy(meta.get('sources', []))
    for index, source in enumerate(r['sources']):
        source.setdefault('record_id', str(index))
        source.setdefault('description', r.get('device_specs'))
        source['confidence'] = meta.get('confidence')
    r['vulnerabilities'] = copy.deepcopy(r.get('cve', []))
    r['cve_search'] = copy.deepcopy(meta.get('cve_search', {'status':'not_searched'}))
    relations = r.get('classification', {})
    if set(relations)=={'category','capability'}:
        from backend.app.shared.device_records.classification_formats import readable_to_internal
        r.update(readable_to_internal(relations))
    else:r.update(relations)
    for key, value in {'category_id':None,'category_evidence':None,'capabilities':[],'review_status':'pending','classification_status':'not_processed','aliases':[],'merge_status':'single_source','model':None,'version':None}.items():
        r.setdefault(key,value)
    return r

def to_canonical(record, identity_map=None):
    r = to_internal(record)
    meta = copy.deepcopy(record.get('metadata', {}))
    identifier = r['device_id']
    try:
        UUID(identifier)
    except ValueError:
        if identity_map is None:
            # Read-only adaptation must not silently create identities.
            meta.setdefault('legacy_device_id', identifier)
        else:
            meta['legacy_device_id'] = identifier
            meta.setdefault('legacy_fields', {k:copy.deepcopy(v) for k,v in record.items() if k not in ('metadata','sources','vulnerabilities')})
            identifier = identity_map.setdefault(identifier, str(uuid4()))
    meta['device_id'] = identifier
    meta.setdefault('confidence', None)
    meta['sources'] = copy.deepcopy(r.get('sources', []))
    meta['cve_search'] = copy.deepcopy(r.get('cve_search', {'status':'not_searched'}))
    if 'rules_sha256' in r:
        meta['rules_sha256'] = r['rules_sha256']
    if 'classification_error' in r:
        meta['classification_error'] = r['classification_error']
    if 'legacy_device_id' in meta:
        meta['legacy_format'] = True
    specs = r.get('device_specs') or '\n'.join(dict.fromkeys(s['description'] for s in r.get('sources', []) if s.get('description')))
    extras = [f'{key}: {r[key]}' for key in ('model','version') if r.get(key)]
    if extras:
        specs = '\n'.join([specs or '', *extras]).strip()
    result = {'name':r.get('name'), 'device_form':{'software':'软件','hardware':'硬件'}.get(r.get('device_form'),r.get('device_form')), 'region':r.get('region'), 'vendor':r.get('vendor') or r.get('manufacturer'), 'device_specs':specs or None, 'metadata':meta}
    if r.get('_classification_v4'):
        result['classification']=copy.deepcopy(r['_readable_classification'])
        for key in ('classification_error','classification_status','review_status','review'):
            meta.pop(key,None)
    else:result['classification'] = {key:copy.deepcopy(r[key]) for key in RELATION_FIELDS if key in r}
    if r.get('vulnerabilities') or r.get('cve_search',{}).get('status') not in (None,'not_searched','request_failed'):
        result['cve'] = copy.deepcopy(r.get('vulnerabilities', []))
    return result

def presentation_record(record):
    r = to_internal(record)
    for item in r.get('vulnerabilities', []):
        item.setdefault('association_status', 'product_matched' if item.get('product_matches') else 'candidate')
        review = r.get('metadata',{}).get('cve_reviews',{}).get(item['cve_id'])
        if review:
            item['association_status'] = review['association_status']
    return r
