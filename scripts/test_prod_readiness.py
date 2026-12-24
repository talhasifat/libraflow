"""No AWS credentials or cloud connection required."""

import datetime as dt
import unittest
from unittest.mock import Mock

import prod_readiness as ready


class ReadinessTests(unittest.TestCase):
    def test_observer_compiles(self):
        compile(ready.OBSERVE, "<SSM reader>", "exec")

    def test_missing_receipt_blocks_s3_access(self):
        client = Mock()
        with self.assertRaises(ready.Blocked):
            ready.fetch(client, "", "", {"receipt": {}}, {}, None)
        client.head_object.assert_not_called()
        client.get_object.assert_not_called()

    def test_stale_missed_or_failed_sample(self):
        now = dt.datetime.now(dt.UTC)
        for ages, values, expected in (
            ([1, 2, 3], [1, 1, 1], True),
            ([4, 5, 6], [1, 1, 1], False),
            ([1, 3, 4], [1, 1, 1], False),
            ([1, 2, 3], [1, 0, 1], False),
        ):
            cw = Mock()
            cw.get_metric_data.return_value = {
                "MetricDataResults": [
                    {
                        "Label": "frontend",
                        "StatusCode": "Complete",
                        "Timestamps": [now - dt.timedelta(minutes=i) for i in ages],
                        "Values": values,
                    }
                ]
            }
            cw.get_paginator.return_value.paginate.return_value = []
            result, _, _ = ready.clouds(cw, "test", now)
            self.assertEqual(result["frontend"], expected)

    def test_rehearsal_rejects_missing_pins(self):
        metadata = {"workload_specs": [], "running_pod_image_ids": []}
        self.assertFalse(ready.chart_check(None, metadata, "", None, None))


if __name__ == "__main__":
    unittest.main()
