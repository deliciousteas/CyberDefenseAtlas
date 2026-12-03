
"""将规范化设备导出为 RDF；由固定 SPARQL 模板提供查询。"""
import json
import re
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL, URIRef

from backend.app.shared.identifiers import stable_id

from backend.app.shared.device_records import record_formats as formats

KB = Namespace('https://example.org/network-defense/')


class KnowledgeStore:
    def __init__(self, graph_path, taxonomy):
        self.graph_path = Path(graph_path).resolve()
        self.graph = Graph().parse(self.graph_path, format='turtle')
        self.taxonomy = taxonomy

    def present(self,value):
        record=formats.presentation_record(json.loads(str(value)))
        status=self.graph.value(KB[record['device_id']],KB.reviewStatus)
        if status is not None:record['review_status']=str(status)
        return record

    def records(self, category_id='', manufacturer='', capability_id='', cve_id='', query='', review_status='', region='', device_form='', cve_status=''):
        if category_id and category_id not in {item['id'] for item in self.taxonomy['classes']}:
            return []
        if capability_id and capability_id not in {item['id'] for item in self.taxonomy['capabilities']}:
            return []
        if cve_id and not re.fullmatch(r'CVE-\d{4}-\d{4,}', cve_id):
            return []
        if cve_status and cve_status not in {'matched', 'not_matched'}:
            return []
        if device_form:
            device_form = {'software': '软件', 'hardware': '硬件'}.get(device_form, device_form)
            if device_form not in {'软件', '硬件'}:
                return []
        if region and region not in {'美国', '台湾'}:
            return []
        # 所有变量通过 initBindings 传入，不拼接用户输入到 SPARQL。
        statement = '''PREFIX kb: <https://example.org/network-defense/>
            PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT DISTINCT ?device ?record WHERE {
              ?device a kb:Device; kb:recordJson ?record.
        '''
        bindings = {}
        if category_id:
            statement += ' ?device (rdf:type|kb:suggestedCategory)/rdfs:subClassOf* ?category .'
            bindings['category'] = KB[category_id]
        if capability_id:
            statement += ' ?device (kb:hasCapability|kb:suggestedCapability) ?capability .'
            bindings['capability'] = KB[capability_id]
        if cve_id:
            statement += ' ?device kb:hasVulnerabilityAssociation/kb:vulnerability ?cve .'
            bindings['cve'] = KB[cve_id]
        statement += ' } ORDER BY ?device'
        records = [self.present(row.record) for row in self.graph.query(statement, initBindings=bindings)]
        return [record for record in records
                if (not manufacturer or record['manufacturer'] == manufacturer)
                and (not review_status or record['review_status'] == review_status)
                and (not region or record.get('region') == region)
                and (not device_form or record.get('device_form') == device_form)
                and (not cve_status or record.get('cve_search', {}).get('status') == cve_status)
                and (not query or query.casefold() in (record['name'] + ' ' + record.get('vendor', record['manufacturer'])).casefold())]

    def detail(self, device_id):
        record = self.graph.value(KB[device_id], KB.recordJson)
        return self.present(record) if record else None

    def source_content(self, device_id, record_id):
        device = self.detail(device_id)
        if not device:
            return None
        source = next((item for item in device.get('sources', []) if item.get('record_id') == record_id), None)
        if not source or not source.get('markdown_file'):
            return None
        evidence_root = self.graph_path.parent
        target = (evidence_root / source['markdown_file']).resolve()
        if not target.is_relative_to(evidence_root.resolve()):
            raise ValueError('正文路径越过知识库批次目录')
        if not target.is_file():
            return None
        return {'record_id': record_id, 'url': source.get('url'), 'content': target.read_text(encoding='utf-8')}

    def relations(self, device_id):
        device = self.detail(device_id)
        if not device:
            return None
        labels = {item['id']: item['name'] for item in self.taxonomy['classes'] + self.taxonomy['capabilities']}
        nodes = [{'id': device_id, 'label': device['name'], 'kind': 'device'}]
        edges = []

        def append(identifier, label, kind, relation):
            nodes.append({'id': identifier, 'label': label, 'kind': kind})
            edges.append({'source': device_id, 'target': identifier, 'label': relation})

        append('vendor', device['manufacturer'], 'manufacturer', '来源厂商')
        if device['category_id']:
            append(device['category_id'], labels[device['category_id']], 'category',
                   '归属' if device['review_status'] == 'approved' else '建议归属')
        for item in device['capabilities']:
            append(item['capability_id'], labels[item['capability_id']], 'capability',
                   '具有能力' if device['review_status'] == 'approved' else '建议能力')
        for item in device['vulnerabilities'][:12]:
            append(item['cve_id'], item['cve_id'], 'vulnerability', item['association_status'])
        return {'nodes': nodes, 'edges': edges, 'truncated': len(device['vulnerabilities']) > 12}
