"""整理官方记录，保留影响条件和每个评分来源。"""
def affected_text(item):
    pieces = []
    if item.get('defaultStatus'):
        pieces.append('默认状态：' + item['defaultStatus'])
    for version in item.get('versions', []):
        text = '版本 ' + version.get('version', '*')
        if 'lessThan' in version:
            text += ' 至低于 ' + version['lessThan']
        if 'lessThanOrEqual' in version:
            text += ' 至不高于 ' + version['lessThanOrEqual']
        text += '：' + version.get('status','unknown')
        if version.get('versionType'):
            text += '；版本类型：' + version['versionType']
        for change in version.get('changes', []):
            text += '；自 ' + change['at'] + ' 起：' + change['status']
        pieces.append(text)
    for key in ('platforms','modules','programFiles','programRoutines'):
        if item.get(key):
            import json
            pieces.append(key + '：' + json.dumps(item[key],ensure_ascii=False))
    return '；'.join(pieces) or '官方未说明影响范围'

def format_cve(record, matches):
    cna = record['containers']['cna']
    containers = [cna, *record['containers'].get('adp', [])]
    metrics, weaknesses = [], []
    for container in containers:
        source = container.get('providerMetadata',{}).get('shortName') or container.get('providerMetadata',{}).get('orgId')
        for metric in container.get('metrics', []):
            for key, value in metric.items():
                if key.startswith('cvss') and isinstance(value, dict):
                    metrics.append({'score':value.get('baseScore'),'severity':value.get('baseSeverity'),'specification':value.get('version'), 'vector':value.get('vectorString'),'source':source})
        for problem in container.get('problemTypes', []):
            for desc in problem.get('descriptions', []):
                text = ': '.join(str(desc[k]) for k in ('cweId','description') if desc.get(k))
                if text and text not in weaknesses:
                    weaknesses.append(text)
    identifier = record['cveMetadata']['cveId']
    return {'cve_id':identifier,'cve_description':'\n'.join(d['value'] for d in cna.get('descriptions',[]) if d.get('value')), 'affected_devices':[{'name':a.get('product'),'vendor':a.get('vendor'),'affected_ranges':affected_text(a)} for a in cna.get('affected',[])], 'CWE':weaknesses,'CVSS':metrics,'references':list(dict.fromkeys(r['url'] for container in containers for r in container.get('references',[]) if r.get('url'))),'source':'https://www.cve.org/CVERecord?id='+identifier,'product_matches':list(dict.fromkeys(m['product'] for m in matches))}
