"""按名称判断类别与能力，校验层级、去重和逐字引文。"""
import json
from backend.app.shared.project_rules import load_project_rules
from backend.app.shared.device_records.classification_formats import readable_to_internal
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classification_schema import ClassificationSuggestion
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classification_prompt import build_classification_prompt,CLASSIFICATION_INSTRUCTIONS

def validate_suggestion(result,evidence,taxonomy):
    classes={c['name']:c for c in taxonomy['classes']}
    child=classes.get(result.category.second_devices_class)
    parent=classes.get(result.category.first_devices_class)
    if not child or child['level']!=2 or not parent or parent['level']!=1 or child['parent_id']!=parent['id']:
        raise ValueError('一级、二级类别名称或父子关系不符合词表')
    names={c['name'] for c in taxonomy['capabilities']}
    seen=set()
    for item in result.capability:
        if item.capability_name not in names or item.capability_name in seen:
            raise ValueError('防御能力不存在或重复')
        seen.add(item.capability_name)
    for item in [result.category,*result.capability]:
        if item.evidence is not None:
            texts=[e['text'] for e in evidence if e['url']==item.evidence.source_url]
            if not any(item.evidence.quote in text for text in texts):
                raise ValueError(f'来源 {item.evidence.source_url} 的引文 {item.evidence.quote!r} 无法逐字定位，禁止引用摘要或翻译正文')
    return result

def classify_device(device,evidence,taxonomy,client):
    rules,hashes=load_project_rules()
    supplied=[{**e,'text':e['text'][:24000]} for e in evidence[:4]]
    by_id={c['id']:c for c in taxonomy['classes']}
    payload={'name':device['name'],'vendor':device['manufacturer'],'device_specs':device.get('device_specs'),
             'classes':[{'first_devices_class':by_id[c['parent_id']]['name'],'second_devices_class':c['name'],'definition':c['definition']} for c in taxonomy['classes'] if c['level']==2],
             'capability':[{'capability_name':c['name'],'definition':c['definition']} for c in taxonomy['capabilities']],
             'evidence':[{'url':e['url'],'text':e['text']} for e in supplied]}
    messages=[{'role':'system','content':rules+'\n\n'+build_classification_prompt()},
              {'role':'user','content':json.dumps(payload,ensure_ascii=False)}]
    for attempt in range(2):
        raw=client.chat(messages,json_mode=True)
        try:
            result=validate_suggestion(ClassificationSuggestion.model_validate_json(raw),supplied,taxonomy)
            break
        except ValueError as exc:
            if attempt==1:raise
            messages += [{'role':'assistant','content':raw},{'role':'user','content':'请纠正后返回完整 JSON：'+str(exc)}]
    device.update(readable_to_internal(result.model_dump(),taxonomy))
    device.update(classification_status='suggested',review_status='pending',rules_sha256=hashes)
    return device
