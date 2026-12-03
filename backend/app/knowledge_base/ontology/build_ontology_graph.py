
"""将规范化设备导出为 RDF；由固定 SPARQL 模板提供查询。"""
import json
import re

from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL, URIRef

from backend.app.shared.identifiers import stable_id

from backend.app.shared.device_records import record_formats as formats

KB = Namespace('https://example.org/network-defense/')


def build_graph(taxonomy, devices):
    graph = Graph()
    graph.bind('kb', KB)
    graph.bind('owl', OWL)
    for name in ('Device', 'Manufacturer', 'Capability', 'Vulnerability', 'VulnerabilityAssociation', 'Source'):
        graph.add((KB[name], RDF.type, OWL.Class))
    for name in ('vendor', 'cve', 'hasCapability', 'hasSource', 'hasVulnerabilityAssociation', 'vulnerability'):
        graph.add((KB[name], RDF.type, OWL.ObjectProperty))
    for item in taxonomy['classes']:
        subject = KB[item['id']]
        graph.add((subject, RDF.type, OWL.Class))
        graph.add((subject, RDFS.label, Literal(item['name'], lang='zh')))
        graph.add((subject, RDFS.comment, Literal(item['definition'], lang='zh')))
        graph.add((subject, RDFS.subClassOf, KB[item['parent_id']] if item['parent_id'] else KB.Device))
    for item in taxonomy['capabilities']:
        graph.add((KB[item['id']], RDF.type, KB.Capability))
        graph.add((KB[item['id']], RDFS.label, Literal(item['name'], lang='zh')))
    for original in devices:
        device = formats.to_internal(original)
        subject = KB[device['device_id']]
        graph.add((subject, RDF.type, KB.Device))
        graph.add((subject, RDFS.label, Literal(device['name'])))
        graph.add((subject, KB.reviewStatus, Literal(device['review_status'])))
        # JSON 快照用于接口详情，分类筛选仍由 SPARQL 查询 RDF 关系完成。
        graph.add((subject, KB.recordJson, Literal(json.dumps(formats.to_canonical(original), ensure_ascii=False))))
        vendor = KB[stable_id('manufacturer_', device['manufacturer'])]
        graph.add((vendor, RDF.type, KB.Manufacturer))
        graph.add((vendor, RDFS.label, Literal(device['manufacturer'])))
        graph.add((subject, KB.vendor, vendor))
        graph.add((subject, KB.name, Literal(device['name'])))
        for field in ('device_form', 'region', 'device_specs'):
            if device.get(field):
                graph.add((subject, KB[field], Literal(device[field])))
        # 自动建议以单独谓词保存；只有人工审核后才成为类别和能力事实。
        if device.get('category_id'):
            if device['review_status'] == 'approved':
                graph.add((subject, RDF.type, KB[device['category_id']]))
            else:
                graph.add((subject, KB.suggestedCategory, KB[device['category_id']]))
        for capability in device['capabilities']:
            predicate = KB.hasCapability if device['review_status'] == 'approved' else KB.suggestedCapability
            graph.add((subject, predicate, KB[capability['capability_id']]))
        for source in device['sources']:
            node = KB[stable_id('source_', device['device_id'] + source['record_id'])]
            graph.add((subject, KB.hasSource, node))
            graph.add((node, RDF.type, KB.Source))
            graph.add((node, KB.url, Literal(source['url'])))
            graph.add((node, KB.recordId, Literal(source['record_id'])))
            for field in ('markdown_file','description','confidence'):
                if source.get(field) is not None:
                    graph.add((node, KB[field], Literal(source[field])))
        for item in device['vulnerabilities']:
            node = KB[stable_id('association_', device['device_id'] + item['cve_id'])]
            vulnerability = KB[item['cve_id']]
            graph.add((subject, KB.hasVulnerabilityAssociation, node))
            graph.add((node, RDF.type, KB.VulnerabilityAssociation))
            graph.add((node, KB.vulnerability, vulnerability))
            graph.add((subject, KB.cve, vulnerability))
            for matched in item.get('product_matches', []):
                graph.add((node, KB.product_matches, Literal(matched)))
            if item.get('association_status'):
                graph.add((node, KB.associationStatus, Literal(item['association_status'])))
            for field in ('cve_id','cve_description','source'):
                if item.get(field):
                    graph.add((vulnerability, KB[field], Literal(item[field])))
            for field in ('affected_devices','CWE','CVSS','references'):
                for index, value in enumerate(item.get(field, [])):
                    if isinstance(value, dict):
                        detail = KB[stable_id(field+'_', item['cve_id']+'|'+str(index)+'|'+json.dumps(value,sort_keys=True))]
                        graph.add((vulnerability, KB[field], detail))
                        for key, text in value.items():
                            if key == 'vendor' and text:
                                manufacturer = KB[stable_id('manufacturer_',text)]
                                graph.add((manufacturer,RDF.type,KB.Manufacturer))
                                graph.add((manufacturer,RDFS.label,Literal(text)))
                                graph.add((detail,KB.vendor,manufacturer))
                            elif text is not None:
                                graph.add((detail, KB[key], Literal(text) if not isinstance(text,(dict,list)) else Literal(json.dumps(text,ensure_ascii=False),datatype=RDF.JSON)))
                    else:
                        graph.add((vulnerability, KB[field], Literal(value)))
            graph.add((node, KB.recordJson, Literal(json.dumps(item, ensure_ascii=False))))
            graph.add((vulnerability, RDF.type, KB.Vulnerability))
            graph.add((vulnerability, RDFS.label, Literal(item['cve_id'])))
    for field in ('name','device_form','region','device_specs','cve_id','cve_description','affected_ranges','source','CWE','references','product_matches','score','severity','specification','vector'):
        graph.add((KB[field], RDF.type, OWL.DatatypeProperty))
    for field in ('affected_devices','CVSS'):
        graph.add((KB[field], RDF.type, OWL.ObjectProperty))
    return graph
