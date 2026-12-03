import json
import unicodedata
from uuid import uuid4
from urllib.parse import urlsplit

class DeviceRecordAssembler:
    def __init__(self, path):
        self.path = path
        self.identities = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

    def assemble(self, product, entry, url, markdown_file, region_evidence):
        record = product.model_dump()
        if record['region'] != region_evidence['region']:
            raise ValueError('模型地区与核验结果不一致')
        key = json.dumps([urlsplit(entry).hostname, unicodedata.normalize('NFKC', record['vendor']).casefold().strip(), ' '.join(unicodedata.normalize('NFKC', record['name']).casefold().split()),record['device_form'],record['region']], ensure_ascii=False)
        identifier = self.identities.setdefault(key, str(uuid4()))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.identities, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(self.path)
        confidence = record.pop('confidence')
        if region_evidence['method']=='assumed_us':confidence='低'
        record['metadata'] = {'device_id':identifier, 'confidence':confidence, 'sources':[{'url':url, 'markdown_file':markdown_file, 'description':record['device_specs']}], 'region_evidence':region_evidence, 'cve_search':{'status':'not_matched'}}
        return record
