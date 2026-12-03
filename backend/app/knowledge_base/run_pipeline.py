"""第四步：从第三步结果构建知识库，不执行采集、分类或漏洞查询。"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse
import hashlib
import json

from pathlib import Path
from backend.app.knowledge_base.ontology.build_ontology_graph import build_graph
from backend.app.shared.json_storage import write_json

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args()
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error('输出目录必须为新空目录')
    manifest_path=args.input_dir/'manifest.json'
    if not manifest_path.exists() or json.loads(manifest_path.read_text(encoding='utf-8')).get('schema_version') not in ('device_enrichment_v2','device_enrichment_v3','device_enrichment_v4'):
        parser.error('请提供第三步 device_enrichment_v2、v3 或 v4 批次')
    devices=json.loads((args.input_dir/'devices.json').read_text(encoding='utf-8'))
    taxonomy=json.loads((args.input_dir/'taxonomy.json').read_text(encoding='utf-8'))
    from backend.app.shared.device_records import record_formats as formats
    from backend.app.shared.evidence.materialize_evidence import materialize_evidence as materialize
    prepared=[formats.to_internal(r) for r in devices]
    from backend.app.crawler.site_information_extraction.device_taxonomy_construction.review.review_records import restore_review_records,export_review_records
    review_file=args.input_dir/'review_records.json'
    if json.loads(manifest_path.read_text(encoding='utf-8'))['schema_version']=='device_enrichment_v4' and not review_file.is_file():
        raise FileNotFoundError('v4 批次缺少独立审核文件，不能构建知识库')
    if review_file.is_file():restore_review_records(prepared,json.loads(review_file.read_text(encoding='utf-8')))
    args.output_dir.mkdir(parents=True,exist_ok=True)
    materialize(prepared,args.input_dir/'devices.json',args.output_dir)
    devices=[formats.to_canonical(r) for r in prepared]
    # Internal review state is restored separately; public record JSON stays readable.
    graph=build_graph(taxonomy,prepared)
    graph.serialize(args.output_dir/'knowledge.ttl',format='turtle')
    write_json(args.output_dir/'devices.json',devices)
    write_json(args.output_dir/'taxonomy.json',taxonomy)
    if any(r.get('_classification_v4') for r in prepared):write_json(args.output_dir/'review_records.json',export_review_records(prepared))
    write_json(args.output_dir/'manifest.json',{'schema_version':'knowledge_base_v2','source_manifest':json.loads(manifest_path.read_text(encoding='utf-8')),'devices_sha256':hashlib.sha256((args.input_dir/'devices.json').read_bytes()).hexdigest()})
    write_json(args.output_dir/'report.json',{'devices':len(devices),'triples':len(graph)})
    print(f'devices={len(devices)}, triples={len(graph)}')

if __name__=='__main__':
    main()
