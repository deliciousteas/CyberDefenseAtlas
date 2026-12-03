"""按防御能力逐行导出，保留类别与能力各自的置信度和依据。"""
from collections import Counter
import csv


def write_classification_report(output,devices,taxonomy):
    classes={item['id']:item for item in taxonomy['classes']}
    capabilities={item['id']:item for item in taxonomy['capabilities']}
    classified=[r for r in devices if r.get('classification_status') in ('suggested','reviewed')]
    def category(record):return classes.get(record.get('category_id'),{})
    def parent(record):return classes.get(category(record).get('parent_id'),{})
    summary={'classification_statuses':dict(Counter(r['classification_status'] for r in devices)),
             'classified_devices':len(classified),
             'primary_categories':dict(Counter(parent(r).get('name','') for r in classified)),
             'secondary_categories':dict(Counter(category(r).get('name','') for r in classified)),
             'category_confidences':dict(Counter(r.get('category_confidence','历史未记录') for r in classified)),
             'capability_confidences':dict(Counter(c.get('confidence','历史未记录') for r in classified for c in r['capabilities'])),
             'capability_counts':dict(Counter(capabilities[c['capability_id']]['name'] for r in classified for c in r['capabilities'])),
             'capabilities_per_device':dict(Counter(str(len(r['capabilities'])) for r in classified)),
             'capability_associations':sum(len(r['capabilities']) for r in classified)}
    fields=['设备UUID','设备名称','厂商','处理状态','一级类别','二级类别','类别置信度','分类理由','分类引文','分类来源URL',
            '防御能力','能力置信度','能力理由','能力引文','能力来源URL','审核状态','错误']
    basis_names={'direct_evidence':'原文直接支持','inferred':'模型推断'}
    with (output/'classification_review.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        for record in devices:
            sources={s['record_id']:s['url'] for s in record.get('sources',[])}
            ce=record.get('category_evidence') or {}
            for capability in record.get('capabilities') or [{}]:
                evidence=capability.get('evidence') or {}
                writer.writerow({'设备UUID':record['device_id'],'设备名称':record['name'],'厂商':record.get('manufacturer',''),
                    '处理状态':record['classification_status'],'一级类别':parent(record).get('name',''),'二级类别':category(record).get('name',''),
                    '类别置信度':record.get('category_confidence',''),
                    '分类理由':record.get('classification_reason',''),'分类引文':ce.get('quote',''),'分类来源URL':ce.get('source_url') or sources.get(ce.get('record_id'),''),
                    '防御能力':capabilities.get(capability.get('capability_id'),{}).get('name',''),'能力置信度':capability.get('confidence',''),
                    '能力理由':capability.get('reason',''),
                    '能力引文':evidence.get('quote',''),'能力来源URL':evidence.get('source_url') or sources.get(evidence.get('record_id'),''),
                    '审核状态':'已审核' if record.get('review_status')=='approved' else '待审核','错误':record.get('classification_error','')})
    def cell(value):return str(value).replace('|','\\|').replace('\n',' ')
    lines=['# 设备分类与防御能力检查','','本批次包含模型建议，尚不代表人工审核通过。置信度表示判断的确定程度，不是防御效果评分。',
           '',f"设备 {len(devices)} 台；分类完成 {len(classified)} 台；能力关联 {summary['capability_associations']} 项。",'',
           '| 设备 | 一级类别 | 二级类别 | 类别置信度 | 防御能力（置信度） | 处理状态 |',
           '| --- | --- | --- | --- | --- | --- |']
    for record in devices:
        labels='；'.join(f"{capabilities[c['capability_id']]['name']}（{c.get('confidence','未记录')}）" for c in record.get('capabilities',[]))
        lines.append('| '+' | '.join(cell(v) for v in (record['name'],parent(record).get('name',''),category(record).get('name',''),
                     record.get('category_confidence',''),labels,record['classification_status']))+' |')
    lines += ['', '## 核对方式','','- [中文检查表](classification_review.csv)：每项能力一行，包含分类理由、能力理由、原文引文及来源。',
              '- [设备 JSON](devices.json)：分类字段位于 classification，设备与 CVE 继续保留。',
              '- [统计报告](report.json)：类别、能力和置信度分布。','- [人工审核队列](review_queue.json)：模型建议与审核结论分开保存。',
              '- [异常日志](classification_errors.jsonl)：模型调用或校验失败，不伪造业务结果。','',
              '推断及判断局限由自由表达的理由说明，不从理由关键词自动判定。中、高置信度要求逐字引文；所有提供的引文均校验。审核状态独立保存在 review_records.json，处理检查点保存在 processing_records.json。',
              '请重点检查：设备主要用途是否符合所选类别，能力是否专属于该设备，是否将通用功能误认为专门防御能力。',
              '本批次不扩充词表、不重新采集、不查询 CVE、不构建知识库，也不测量检测率、误报率或阻断效果。']
    (output/'classification_report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return summary
