"""按持久化设备标识统计关系探索数据。"""
from collections import Counter


def aggregate(records):
    unique = {record['device_id']: record for record in records}.values()
    manufacturers = Counter()
    groups = {}
    for record in unique:
        region = record.get('region') or '未提供'
        manufacturer = record.get('manufacturer') or '未提供'
        form = record.get('device_form') or '未提供'
        form = {'software': '软件', 'hardware': '硬件'}.get(form, form)
        manufacturers[manufacturer] += 1
        group = groups.setdefault((region, manufacturer), {'region': region, 'manufacturer': manufacturer, 'count': 0, 'forms': Counter()})
        group['count'] += 1
        group['forms'][form] += 1
    return {'total': sum(manufacturers.values()),
            'manufacturers': [{'name': name, 'count': count} for name, count in sorted(manufacturers.items(), key=lambda x: (-x[1], x[0]))],
            'groups': [{**group, 'forms': dict(group['forms'])} for group in groups.values()]}
