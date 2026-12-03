"""导出页面与设备检查材料，不代替人工审核。"""
import csv
import json


def write_review_report(output_dir):
    devices=json.loads((output_dir/'devices.json').read_text(encoding='utf-8'))
    report=json.loads((output_dir/'processing_report.json').read_text(encoding='utf-8'))
    pages=[json.loads(line) for line in (output_dir/'page_processing.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    by_id={record['metadata']['device_id']:record for record in devices}
    with (output_dir/'device_review.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        fields=['device_id','name','vendor','device_form','region','region_method','device_specs','confidence','cve_status','cve_ids','source_urls','markdown_files']
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        for record in devices:
            meta=record['metadata']
            writer.writerow({**{key:record[key] for key in ('name','vendor','device_form','region','device_specs')},'region_method':meta['region_evidence']['method'],'device_id':meta['device_id'],'confidence':meta['confidence'],'cve_status':meta['cve_search']['status'],'cve_ids':' | '.join(item['cve_id'] for item in record.get('cve',[])),'source_urls':' | '.join(item['url'] for item in meta['sources']),'markdown_files':' | '.join(item['markdown_file'] for item in meta['sources'])})
    def cell(value):
        return str(value).replace('|','\\|').replace('\n',' ')
    lines=['# 设备采集人工检查材料','','本批次尚未人工确认。设备、拒绝记录和失败页面均保留；本次不会自动进入全量采集。','',f"候选 URL：{report['candidate_urls']}；已处理：{report['processed_urls']}；设备：{report['devices']}；拒绝产品：{report['rejected_products']}。",'', '## 页面处理清单','','| URL | 页面状态 | 设备名称 | CVE 状态 | 正文与错误 |','| --- | --- | --- | --- | --- |']
    for page in pages:
        records=[by_id[value] for value in page.get('device_ids',[]) if value in by_id]
        evidence=f"[正文]({page['markdown_file']})" if page.get('markdown_file') else page.get('failure_reason','')
        status=page['processing_status']
        if status=='unsuccess':status+=f"({page.get('failure_reason','未记录原因')})"
        lines.append('| '+' | '.join(cell(value) for value in (page['url'],status,'；'.join(item['name'] for item in records),'；'.join(item['metadata']['cve_search']['status'] for item in records),evidence))+' |')
    lines += ['', '页面 success 仅表示取得有效的 2xx HTML。提取失败、无设备或拒绝记录另见日志。not_matched 表示当前没有保存的 CVE 关联，不证明设备没有漏洞。assumed_us 表示默认美国，未核验实际位置，置信度为低。', '', '- [cve_search_log.jsonl](cve_search_log.jsonl)：查询完成情况、错误与重试依据。','- [extraction_issues.jsonl](extraction_issues.jsonl)：正文、地区和属性提取问题。','- [specs_polish_log.jsonl](specs_polish_log.jsonl)：润色结果；失败时保留原描述。']
    lines += ['', '## 检查文件','','- [devices.json](devices.json)：正式设备数组，尚未表示人工审核通过。','- [device_review.csv](device_review.csv)：设备属性、来源和 CVE 状态。','- [rejected_products.jsonl](rejected_products.jsonl)：缺少必填信息的产品及原因。','- [page_processing.jsonl](page_processing.jsonl)：页面状态和失败原因。','- [sample_urls.json](sample_urls.json)：实际候选清单及抽样信息。','- [processing_report.json](processing_report.json)：汇总统计。','', '请核对名称、厂商、软件／硬件形态、地区证据适用性、技术描述及 CVE 产品核验。产品名称匹配不等于具体设备版本受影响。']
    (output_dir/'review_report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
