import unittest

from backend.app.crawler.site_information_extraction.device_taxonomy_construction.result_storage.device_statistics import (
    analyze_devices,
    render_report,
)


class DeviceStatisticsTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = {'classes': [
            {'id': 'p1', 'name': '示例一级1设备', 'level': 1, 'parent_id': None},
            {'id': 's1', 'name': '示例二级1设备', 'level': 2, 'parent_id': 'p1'},
            {'id': 'p2', 'name': '示例一级2设备', 'level': 1, 'parent_id': None},
            {'id': 's2', 'name': '示例二级2设备', 'level': 2, 'parent_id': 'p2'},
        ]}
        self.devices = [
            {'vendor': '甲公司', 'region': '美国', 'device_form': '软件',
             'classification': {'category': {'first_devices_class': '示例一级1设备', 'second_devices_class': '示例二级1设备'}}},
            {'vendor': '甲公司', 'region': '美国', 'device_form': '硬件',
             'classification': {'category': {'first_devices_class': '示例一级1设备', 'second_devices_class': '示例二级1设备'}}},
            {'vendor': '乙公司', 'region': '台湾', 'device_form': '软件',
             'classification': {'category': None}},
        ]

    def test_unclassified_records_remain_in_overall_statistics(self):
        result = analyze_devices(self.devices, self.taxonomy)
        self.assertEqual(result['total'], 3)
        self.assertEqual(result['unclassified'], 1)
        self.assertEqual(result['regions']['台湾'], 1)
        self.assertEqual(result['region_unclassified']['台湾'], 1)
        self.assertEqual(result['forms']['软件'], 2)
        self.assertEqual(result['primary_counts']['示例一级1设备'], 2)
        self.assertEqual(len(result['primary_vendor_sets']['示例一级1设备']), 1)
        self.assertEqual(result['secondary_counts']['示例二级2设备'], 0)

    def test_report_documents_unclassified_policy_and_zero_count_taxonomy(self):
        report = render_report(analyze_devices(self.devices, self.taxonomy))
        self.assertIn('统计 3 台设备', report)
        self.assertIn('未分类设备共 1 台', report)
        self.assertIn('示例二级2设备 | 0 | 0', report)

    def test_inconsistent_category_hierarchy_is_rejected(self):
        self.devices[0]['classification']['category']['first_devices_class'] = '错误一级分类'
        with self.assertRaises(ValueError):
            analyze_devices(self.devices, self.taxonomy)


if __name__ == '__main__':
    unittest.main()
