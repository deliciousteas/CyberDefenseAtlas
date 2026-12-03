"""Summarize device records by region, vendor, form, and taxonomy."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def analyze_devices(devices, taxonomy):
    classes = taxonomy['classes']
    primary = [item for item in classes if item['level'] == 1]
    secondary = [item for item in classes if item['level'] == 2]
    by_id = {item['id']: item for item in classes}
    primary_counts = Counter()
    secondary_counts = Counter()
    regions = Counter()
    forms = Counter()
    vendors = defaultdict(set)
    region_forms = Counter()
    region_vendors = defaultdict(set)
    region_unclassified = Counter()
    primary_details = defaultdict(Counter)
    secondary_details = defaultdict(Counter)
    unclassified = 0

    for device in devices:
        region = device.get('region') or '未提供'
        form = device.get('device_form') or '未提供'
        vendor = (device.get('vendor') or '').strip()
        category = (device.get('classification') or {}).get('category') or {}
        first_name = category.get('first_devices_class')
        second_name = category.get('second_devices_class')

        regions[region] += 1
        forms[form] += 1
        region_forms[(region, form)] += 1
        if vendor:
            vendors['all'].add(vendor)
            region_vendors[region].add(vendor)

        if not first_name and not second_name:
            unclassified += 1
            region_unclassified[region] += 1
            continue
        second = next((item for item in secondary if item['name'] == second_name), None)
        if not second or by_id[second['parent_id']]['name'] != first_name:
            raise ValueError(f"分类名称或父子关系与 taxonomy 不一致：{first_name!r} / {second_name!r}")
        primary_counts[first_name] += 1
        secondary_counts[second_name] += 1
        primary_details[first_name]['devices'] += 1
        primary_details[first_name][f'form:{form}'] += 1
        primary_details[first_name][f'region:{region}'] += 1
        secondary_details[second_name]['devices'] += 1
        secondary_details[second_name][f'form:{form}'] += 1
        secondary_details[second_name][f'region:{region}'] += 1
        if vendor:
            primary_details[first_name][f'vendor:{vendor}'] += 1
            secondary_details[second_name][f'vendor:{vendor}'] += 1

    primary_vendor_sets = defaultdict(set)
    secondary_vendor_sets = defaultdict(set)
    for device in devices:
        category = (device.get('classification') or {}).get('category') or {}
        vendor = (device.get('vendor') or '').strip()
        if not vendor or not category.get('second_devices_class'):
            continue
        primary_vendor_sets[category['first_devices_class']].add(vendor)
        secondary_vendor_sets[category['second_devices_class']].add(vendor)

    return {
        'total': len(devices), 'unclassified': unclassified,
        'regions': regions, 'forms': forms, 'region_forms': region_forms,
        'region_unclassified': region_unclassified,
        'vendors': vendors['all'], 'region_vendors': region_vendors,
        'primary': primary, 'secondary': secondary,
        'primary_counts': primary_counts, 'secondary_counts': secondary_counts,
        'primary_vendor_sets': primary_vendor_sets, 'secondary_vendor_sets': secondary_vendor_sets,
        'primary_details': primary_details, 'secondary_details': secondary_details,
    }


def _table(headers, rows):
    lines = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    lines.extend('| ' + ' | '.join(str(value).replace('|', r'\|').replace('\n', ' ') for value in row) + ' |' for row in rows)
    return '\n'.join(lines)


def render_report(stats):
    regions = sorted(stats['regions'])
    forms = sorted(stats['forms'])
    lines = [
        '# 设备分类统计报告', '',
        f"本报告统计 {stats['total']:,} 台设备。分类信息完整的设备为 {stats['total'] - stats['unclassified']:,} 台；未分类设备 {stats['unclassified']:,} 台，单独列示。",
        '厂商数量按对应统计组内去重后的 `vendor` 计算。设备形态、地区及厂商统计包含未分类设备；分类统计只将有有效分类关系的记录计入对应类别。', '',
        '## 国别分布', '',
        _table(['地区', '设备数量', '厂商数量', *[f'{form}设备' for form in forms], '未分类设备'], [
            [region, stats['regions'][region], len(stats['region_vendors'][region]),
             *[stats['region_forms'][(region, form)] for form in forms],
             stats['region_unclassified'][region]] for region in regions
        ]),
    ]
    lines.extend(['', '## 设备形态分布', '', _table(['设备形态', '设备数量'], [[form, stats['forms'][form]] for form in forms]),
                  '', '## 一级分类分布', '',
                  _table(['一级分类', '设备数量', '厂商数量', *[f'{form}设备' for form in forms], *[f'{region}设备' for region in regions]], [
                      [item['name'], stats['primary_counts'][item['name']], len(stats['primary_vendor_sets'][item['name']]),
                       *[stats['primary_details'][item['name']][f'form:{form}'] for form in forms],
                       *[stats['primary_details'][item['name']][f'region:{region}'] for region in regions]]
                      for item in stats['primary']]),
                  '', '## 二级分类分布', '',
                  _table(['一级分类', '二级分类', '设备数量', '厂商数量', *[f'{form}设备' for form in forms], *[f'{region}设备' for region in regions]], [
                      [next(parent['name'] for parent in stats['primary'] if parent['id'] == item['parent_id']),
                       item['name'], stats['secondary_counts'][item['name']], len(stats['secondary_vendor_sets'][item['name']]),
                       *[stats['secondary_details'][item['name']][f'form:{form}'] for form in forms],
                       *[stats['secondary_details'][item['name']][f'region:{region}'] for region in regions]]
                      for item in stats['secondary']]),
                  '', '## 未分类记录', '',
                  f"未分类设备共 {stats['unclassified']:,} 台。它们已纳入总设备数、地区、厂商和设备形态统计；不计入一级或二级分类数量。", ''])
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='设备批次 devices.json')
    parser.add_argument('--taxonomy', type=Path, default=None, help='分类词表 taxonomy.json；默认与设备文件同目录')
    parser.add_argument('--output', type=Path, required=True, help='Markdown 报告输出路径')
    args = parser.parse_args()
    taxonomy_path = args.taxonomy or args.input.with_name('taxonomy.json')
    devices = json.loads(args.input.read_text(encoding='utf-8'))
    taxonomy = json.loads(taxonomy_path.read_text(encoding='utf-8'))
    report = render_report(analyze_devices(devices, taxonomy))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding='utf-8')
    print(f'统计设备数：{len(devices)}；报告：{args.output}')


if __name__ == '__main__':
    main()
