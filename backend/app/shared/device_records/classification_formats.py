"""公开 JSON 使用名称；稳定标识只供内部检索和历史格式适配。"""
import copy
from backend.app.shared.identifiers import stable_id


def readable_to_internal(value,taxonomy=None):
    category=value.get('category')
    result={'_classification_v4':True,'_readable_classification':copy.deepcopy(value),
            'category_id':None,'category_evidence':None,'capabilities':[]}
    if category:
        result.update(category_id=stable_id('class_',category['second_devices_class']),
                      category_confidence=category['confidence'],category_evidence=copy.deepcopy(category.get('evidence')),
                      classification_reason=category['classification_reason'])
    result['capabilities']=[{'capability_id':stable_id('capability_',c['capability_name']),
                            'confidence':c['confidence'],'reason':c['classification_reason'],
                            'evidence':copy.deepcopy(c.get('evidence'))} for c in value.get('capability',[])]
    return result


def internal_to_readable(record,taxonomy):
    if record.get('_readable_classification') is not None:
        return copy.deepcopy(record['_readable_classification'])
    classes={c['id']:c for c in taxonomy['classes']}
    capabilities={c['id']:c for c in taxonomy['capabilities']}
    sources={s['record_id']:s['url'] for s in record.get('sources',[])}
    def evidence(value):
        if not value:return None
        if 'source_url' in value:return copy.deepcopy(value)
        return {'source_url':sources[value['record_id']],'quote':value['quote']}
    def reason(text,basis):
        text=text or ''
        if basis=='inferred':text+=' 该判断包含模型推断。'
        elif basis=='direct_evidence':text+=' 该判断以网页正文为依据。'
        return text.strip()
    category=None
    if record.get('category_id'):
        child=classes[record['category_id']]
        category={'first_devices_class':classes[child['parent_id']]['name'],
                  'second_devices_class':child['name'],'confidence':record.get('category_confidence'),
                  'classification_reason':reason(record.get('classification_reason'),record.get('category_basis')),
                  'evidence':evidence(record.get('category_evidence'))}
    return {'category':category,'capability':[{
        'capability_name':capabilities[c['capability_id']]['name'],'confidence':c.get('confidence'),
        'classification_reason':reason(c.get('reason'),c.get('basis')),'evidence':evidence(c.get('evidence'))
    } for c in record.get('capabilities',[])]}


def mark_readable(record,taxonomy):
    value=internal_to_readable(record,taxonomy)
    record.update(readable_to_internal(value,taxonomy))
    # Evidence types belong to historical input only; do not infer new flags from prose.
    record.pop('category_basis',None)
    return record
