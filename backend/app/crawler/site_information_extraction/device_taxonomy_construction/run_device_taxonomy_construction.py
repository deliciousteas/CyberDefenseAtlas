"""依据已有分类体系归类设备并整理能力证据，不查询 CVE 或构建图谱。"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse
import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from pathlib import Path
from backend.app.shared.project_rules import load_project_rules
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.load_taxonomy_catalog import load_taxonomy
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.device_records import import_extracted_products as records_module
from backend.app.shared.device_records import record_formats as formats
from backend.app.shared.evidence.materialize_evidence import materialize_evidence as materialize
from backend.app.shared.json_storage import write_json
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence import classify_device,ClassificationSuggestion,CLASSIFICATION_INSTRUCTIONS
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.review.apply_device_reviews import apply_reviews
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.result_storage.write_classification_report import write_classification_report
from backend.app.integrations.llm.deepseek_client import load_config
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classification_prompt import build_classification_prompt
from backend.app.shared.device_records.classification_formats import mark_readable
from backend.app.crawler.site_information_extraction.device_taxonomy_construction.review.review_records import export_review_records,restore_review_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--sample-size', type=int, default=30)
    parser.add_argument('--model-concurrency', type=int, default=2)
    parser.add_argument('--skip-classification', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--convert-legacy', action='store_true', help='显式将旧采集格式转换到新批次，保留旧标识映射和置信度')
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--convert-classification',action='store_true',help='只转换已有分类格式，保留判断及置信度，不调用模型')
    args = parser.parse_args()
    if args.sample_size < 0 or not 1 <= args.model_concurrency <= 8:
        parser.error('样本大小必须非负，模型并发必须为 1～8')
    output = args.output_dir
    source = json.loads(args.input.read_text(encoding='utf-8-sig'))
    if args.convert_classification:args.skip_classification=True
    legacy = (isinstance(source,dict) and source.get('schema_version') != 'device_acquisition_v2') or (isinstance(source,list) and any('metadata' not in r for r in source))
    if legacy and not args.convert_legacy:
        parser.error('旧格式必须显式使用 --convert-legacy，生成独立批次')
    _, hashes = load_project_rules()
    taxonomy_snapshot_path = output / 'taxonomy.json'
    saved_manifest_path = output / 'manifest.json'
    if args.resume and saved_manifest_path.is_file():
        if not taxonomy_snapshot_path.is_file():
            parser.error('续跑批次缺少 taxonomy.json 词表快照')
        saved_manifest = json.loads(saved_manifest_path.read_text(encoding='utf-8'))
        taxonomy = json.loads(taxonomy_snapshot_path.read_text(encoding='utf-8'))
        snapshot_hash = hashlib.sha256(
            json.dumps(taxonomy, ensure_ascii=False, sort_keys=True).encode('utf-8')
        ).hexdigest()
        if (saved_manifest.get('taxonomy_sha256') != snapshot_hash
                or saved_manifest.get('taxonomy_version') != taxonomy.get('version')):
            parser.error('续跑批次的词表快照与 manifest 不一致')
    else:
        taxonomy = load_taxonomy()
    if args.convert_classification:
        catalog=args.input.parent/'taxonomy.json'
        if not catalog.is_file():parser.error('转换已有分类必须提供原批次 taxonomy.json 快照')
        taxonomy=json.loads(catalog.read_text(encoding='utf-8'))
    prompt=build_classification_prompt()
    config=load_config()
    manifest = {'schema_version':'device_enrichment_v4','input_sha256':hashlib.sha256(args.input.read_bytes()).hexdigest(),'taxonomy_version':taxonomy['version'],'rules_sha256':hashes,'sample_size':args.sample_size,'legacy_conversion':legacy,'format_conversion':args.convert_classification,
                'taxonomy_sha256':hashlib.sha256(json.dumps(taxonomy,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest(),
                'prompt_sha256':hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
                'model':{key:config[key] for key in ('model','base_url','temperature','max_tokens','timeout')},
                'skip_classification':args.skip_classification,'human_review':'pending','full_run_authorized':False}
    if args.input.resolve().is_relative_to(output.resolve()):
        parser.error('输入不能位于输出目录中')
    occupied = output.exists() and any(output.iterdir())
    if occupied:
        if not args.resume or not (output/'manifest.json').exists() or json.loads((output/'manifest.json').read_text(encoding='utf-8')) != manifest:
            parser.error('输出目录非空或批次输入、规则、词表不一致，请使用新目录')
    output.mkdir(parents=True,exist_ok=True)
    checkpoint = output/'devices.json'
    resuming=occupied and checkpoint.exists()
    identities = json.loads((output/'identity_map.json').read_text(encoding='utf-8')) if (output/'identity_map.json').exists() else {}
    if resuming:
        devices = [formats.to_internal(r) for r in json.loads(checkpoint.read_text(encoding='utf-8'))]
        report = json.loads((output/'report.json').read_text(encoding='utf-8')) if (output/'report.json').exists() else records_module.normalize_devices(args.input)[1]
    else:
        devices, report = records_module.normalize_devices(args.input)
        if args.sample_size:
            devices = records_module.select_sample(devices,args.sample_size)
        devices = [formats.to_internal(formats.to_canonical(r,identities)) for r in devices]
        materialize(devices,args.input,output)
    for record in devices:mark_readable(record,taxonomy)
    review_path=(output if resuming else args.input.parent)/'review_records.json'
    source_v4=isinstance(source,list) and any('category' in r.get('classification',{}) for r in source)
    if (resuming or source_v4) and not review_path.is_file():raise FileNotFoundError('缺少独立审核文件 review_records.json，拒绝推定全部记录为待审核')
    if review_path.is_file():
        reviews=json.loads(review_path.read_text(encoding='utf-8'))
        if not resuming:
            selected_ids={r['device_id'] for r in devices}
            reviews=[r for r in reviews if r['device_id'] in selected_ids]
        restore_review_records(devices,reviews)
    def fingerprint(record):
        return hashlib.sha256(json.dumps(record['_readable_classification'],ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()
    progress_path=output/'processing_records.json'
    progress=json.loads(progress_path.read_text(encoding='utf-8')) if resuming and progress_path.is_file() else {}
    if resuming:
        for record in devices:
            state=progress.get(record['device_id'],{})
            record['classification_status']=state.get('status','not_processed') if state.get('classification_sha256')==fingerprint(record) else 'not_processed'
    write_json(output/'identity_map.json',identities)
    write_json(output/'manifest.json',manifest)
    write_json(output/'taxonomy.json',taxonomy)
    (output/'prompt_snapshot.txt').write_text(prompt,encoding='utf-8')
    (output/'classification_errors.jsonl').touch(exist_ok=True)
    def save():
        write_json(checkpoint,[formats.to_canonical(r,identities) for r in devices])
        write_json(output/'review_records.json',export_review_records(devices))
        write_json(progress_path,{r['device_id']:{'status':r['classification_status'],'classification_sha256':fingerprint(r)} for r in devices})
    save()
    report.update({'schema_version':'device_enrichment_v4','selected_devices':len(devices),'run_status':'running'})
    write_json(output/'report.json',report)
    evidence = {r['device_id']:records_module.read_device_evidence(r,checkpoint) for r in devices}
    if args.convert_classification:
        from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence import validate_suggestion
        for record in devices:
            validate_suggestion(ClassificationSuggestion.model_validate(record['_readable_classification']),evidence[record['device_id']],taxonomy)
            record['classification_status']='reviewed' if record.get('review_status')=='approved' else 'suggested'
    if not args.skip_classification:
        from backend.app.integrations.llm.deepseek_client import DeepSeekClient
        client = DeepSeekClient()
        def classify(record):
            record=copy.deepcopy(record)
            try:
                return classify_device(record,evidence[record['device_id']],taxonomy,client)
            except Exception as exc:
                record['classification_status']='failed'
                record['classification_error']=type(exc).__name__
                record['_classification_failure']={'device_id':record['device_id'],'error_type':type(exc).__name__,'reason':str(exc)[:2000]}
                return record
        pending=[r for r in devices if r['classification_status'] in ('not_processed','failed')]
        with ThreadPoolExecutor(max_workers=args.model_concurrency) as executor:
            for future in as_completed([executor.submit(classify,r) for r in pending]):
                record=future.result()
                failure=record.pop('_classification_failure',None)
                if failure:
                    with (output/'classification_errors.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(failure,ensure_ascii=False)+'\n')
                else:record.pop('classification_error',None);record.get('metadata',{}).pop('classification_error',None)
                devices=[record if r['device_id']==record['device_id'] else r for r in devices]
                save()
                completed=sum(r['classification_status'] in ('suggested','reviewed','failed') for r in devices)
                print(f"分类 {completed}/{len(devices)} | {record['classification_status']} | {record['name']} | 能力 {len(record['capabilities'])}",flush=True)
    if args.reviews:
        apply_reviews(devices,json.loads(args.reviews.read_text(encoding='utf-8')),taxonomy,evidence,strict_v4=True)
    save()
    write_json(output/'identity_map.json',identities)
    write_json(output/'review_queue.json',[{'device_id':r['device_id'],'device_name':r['name'],'status':'待审核',
               'classification':copy.deepcopy(r['_readable_classification'])} for r in devices if r['review_status']!='approved'])
    report.update({'schema_version':'device_enrichment_v4','selected_devices':len(devices),'run_status':'finished',**write_classification_report(output,devices,taxonomy)})
    write_json(output/'report.json',report)
    print(json.dumps(report,ensure_ascii=True))

if __name__ == '__main__':
    main()
