
"""读取固定提取结果，形成保留来源的设备记录及合并候选。"""
import json
import unicodedata
from urllib.parse import urlsplit
from collections import Counter
from pathlib import Path

from backend.app.shared.identifiers import stable_id

MISSING_VALUES = {'', '未知', '未找到', 'not found', 'unknown'}


def normalize_name(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def normalize_devices(input_path):
    from backend.app.shared.device_records.record_formats import to_internal
    payload = json.loads(Path(input_path).read_text(encoding="utf-8-sig"))
    if isinstance(payload, list):
        manifest=Path(input_path).parent/'manifest.json'
        version=json.loads(manifest.read_text(encoding='utf-8')).get('schema_version') if manifest.is_file() else None
        if version in ('device_acquisition_v3','device_acquisition_v4'):
            from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction.device_product_schema import AcquiredDevice
            for record in payload:
                if version=='device_acquisition_v3':
                    # Normalize only the in-memory historical input, never rewrite the batch.
                    record['metadata']['cve_search']={'status':'matched' if record.get('cve') else 'not_matched'}
                AcquiredDevice.model_validate(record)
            identifiers=[record['metadata']['device_id'] for record in payload]
            if len(identifiers) != len(set(identifiers)):
                raise ValueError('设备数组包含重复 UUID')
        records = [to_internal(r) for r in payload]
        return records, {"product_mentions":len(records),"device_groups":len(records),"merged_mentions":0,"excluded_mentions":0,"page_statuses":{}}
    if payload.get("schema_version") == "device_acquisition_v2":
        return import_current_records(payload, input_path)
    input_path = Path(input_path)
    extraction = json.loads(input_path.read_text(encoding='utf-8'))
    devices, excluded = {}, []
    statuses = Counter()
    mentions = 0
    for site_index, site in enumerate(extraction['sites']):
        entry = site.get('entry') or ''
        parsed = urlsplit(entry)
        hostname = parsed.hostname if parsed.scheme in ('http', 'https') else None
        manufacturer = (site.get('name') or '').strip()
        if not manufacturer and not hostname:
            raise ValueError('Missing manufacturer and valid source hostname')
        basis = 'source_site' if manufacturer else 'source_hostname'
        manufacturer = manufacturer or hostname
        for page_index, page in enumerate(site['pages']):
            statuses[page.get('processing_status', 'unknown')] += 1
            for product_index, product in enumerate(page.get('products', [])):
                mentions += 1
                record_id = f'{site_index}/{page_index}/{product_index}'
                name = product.get('product_name', '').strip()
                if normalize_name(name) in MISSING_VALUES:
                    excluded.append({'record_id': record_id, 'reason': 'missing_product_name'})
                    continue
                # 来源站点是身份边界，不能把同名的不同来源厂商误合并。
                vendor_key = normalize_name(manufacturer) + '|' + site['entry']
                device_id = stable_id('device_', vendor_key + '|' + normalize_name(name))
                device = devices.setdefault(device_id, {
                    'device_id': device_id, 'name': name, 'manufacturer': manufacturer,
                    'manufacturer_basis': basis, 'source_hostname': hostname, 'source_entry': entry, 'aliases': [], 'device_form': None,
                    'model': None, 'version': None, 'region': None, 'device_specs': None,
                    'category_id': None, 'category_evidence': None, 'capabilities': [],
                    'review_status': 'pending', 'merge_status': 'single_source',
                    'sources': [], 'classification_status': 'not_processed',
                    'cve_search': {'status': 'not_searched'}, 'vulnerabilities': []})
                if name not in device['aliases']:
                    device['aliases'].append(name)
                description = product.get('product_description', '')
                device['sources'].append({
                    'record_id': record_id, 'url': page['url'],
                    'description': None if normalize_name(description) in MISSING_VALUES else description,
                    'markdown_file': page.get('markdown_file'),
                    'product_name_confidence': product.get('product_name_confidence'),
                    'product_description_confidence': product.get('product_description_confidence')})
    for device in devices.values():
        if len(device['sources']) > 1:
            device['merge_status'] = 'exact_name_candidate'
    report = {'input_file': str(input_path), 'product_mentions': mentions,
              'device_groups': len(devices), 'excluded_mentions': len(excluded),
              'merged_mentions': mentions - len(excluded) - len(devices),
              'page_statuses': dict(statuses), 'excluded': excluded}
    return list(devices.values()), report



from backend.app.crawler.site_information_extraction.device_taxonomy_construction.device_records.select_device_sample import select_sample
from backend.app.shared.evidence.read_source_evidence import read_device_evidence


def import_current_records(payload, input_path):
    from backend.app.shared.device_records.record_formats import to_internal
    grouped, excluded = {}, []
    statuses = Counter()
    mentions = 0
    for si, site in enumerate(payload['sites']):
        for pi, page in enumerate(site['pages']):
            statuses[page.get('processing_status','unknown')] += 1
            for di, product in enumerate(page.get('products', [])):
                mentions += 1
                from uuid import UUID
                from backend.app.crawler.site_information_extraction.device_acquisition.attribute_extraction import device_product_schema as schema
                schema.DeviceProduct(**{k:product[k] for k in ('name','device_form','region','vendor','device_specs')}, confidence=product['metadata']['confidence'])
                UUID(product['metadata']['device_id'])
                record = to_internal(product)
                identifier = record['device_id']
                for source in record['sources']:
                    source['record_id'] = f'{si}/{pi}/{di}'
                existing = grouped.get(identifier)
                if existing:
                    existing['sources'].extend(record['sources'])
                    existing['merge_status'] = 'exact_name_candidate'
                else:
                    grouped[identifier] = record
    return list(grouped.values()), {'product_mentions':mentions,'device_groups':len(grouped),'merged_mentions':mentions-len(grouped),'excluded_mentions':0,'excluded':excluded,'page_statuses':dict(statuses)}
