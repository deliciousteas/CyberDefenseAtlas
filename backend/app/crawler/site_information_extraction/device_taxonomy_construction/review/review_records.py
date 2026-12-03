"""独立审核记录；已审核结论绑定具体分类内容。"""
import copy


def export_review_records(devices):
    records=[]
    for device in devices:
        item={'device_id':device['device_id'],'device_name':device['name'],
              'status':'已审核' if device.get('review_status')=='approved' else '待审核'}
        if item['status']=='已审核':
            review=device.get('review',{})
            if not review.get('reviewer') or not review.get('reviewed_at'):
                raise ValueError('已审核记录缺少实际审核人或时间')
            item.update(copy.deepcopy(review))
            item['classification']=copy.deepcopy(device['_readable_classification'])
        records.append(item)
    return records


def restore_review_records(devices,records):
    working=copy.deepcopy(devices)
    indexed={d['device_id']:d for d in working}
    seen=set()
    for item in records:
        identifier=item['device_id']
        if identifier not in indexed or identifier in seen:raise ValueError('审核记录 UUID 不存在或重复')
        seen.add(identifier)
        device=indexed[identifier]
        if item['status']=='待审核':
            device['review_status']='pending'
        elif item['status']=='已审核':
            if not item.get('reviewer') or not item.get('reviewed_at'):raise ValueError('审核缺少审核人或时间')
            if item.get('classification')!=device.get('_readable_classification'):raise ValueError('审核记录与当前分类内容不一致')
            device['review_status']='approved'
            device['review']={k:item[k] for k in ('reviewer','reviewed_at')}
        else:raise ValueError('审核状态只能是待审核或已审核')
    if seen!=set(indexed):raise ValueError('审核文件未覆盖本批次全部设备，不能推定缺失设备为待审核')
    devices[:]=working
