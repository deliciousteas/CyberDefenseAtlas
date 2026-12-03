import unittest

from backend.app.knowledge_base.query_service.exploration import aggregate


class ExplorationAggregationTests(unittest.TestCase):
    def test_counts_distinct_devices_and_sorts_manufacturers(self):
        records = [
            {'device_id': '1', 'region': '美国', 'device_form': '软件', 'manufacturer': '甲'},
            {'device_id': '2', 'region': '美国', 'device_form': '硬件', 'manufacturer': '甲'},
            {'device_id': '2', 'region': '美国', 'device_form': '硬件', 'manufacturer': '甲'},
            {'device_id': '3', 'region': '台湾', 'device_form': '硬件', 'manufacturer': '乙'},
        ]
        result = aggregate(records)
        self.assertEqual(result['total'], 3)
        self.assertEqual(result['manufacturers'], [{'name': '甲', 'count': 2}, {'name': '乙', 'count': 1}])
        self.assertEqual(len(result['groups']), 2)
