import json

def attach_cve_records(devices, records_dir):
    """关联官方 cvelistV5 本地快照；不把 CNA 影响范围升级为本设备受影响事实。"""
    for device in devices:
        for candidate in device['vulnerabilities']:
            identifier = candidate['cve_id']
            _, year, number = identifier.split('-')
            bucket = (number[:-3] or '0') + 'xxx'
            path = records_dir / 'cves' / year / bucket / (identifier + '.json')
            if not path.is_file():
                continue
            record = json.loads(path.read_text(encoding='utf-8'))
            if record['cveMetadata']['cveId'] != identifier:
                raise ValueError('CVE 快照标识与文件名不一致')
            candidate['cve_record'] = record
            candidate['cve_source'] = f'https://github.com/CVEProject/cvelistV5/blob/main/cves/{year}/{bucket}/{identifier}.json'
            if record['cveMetadata'].get('state') == 'REJECTED':
                candidate['association_status'] = 'rejected'
    return devices
