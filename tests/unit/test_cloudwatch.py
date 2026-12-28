import unittest
from datetime import datetime, timedelta

from benchmarks.cloudwatch import episodes, features, match, parse, read, robust


class CloudWatch(unittest.TestCase):
    def test_validation(self):
        for raw in (
            "timestamp,value\n2020-01-01,nan",
            "timestamp,value\n2020-01-01,12\n2020-01-01,13",
            "wrong,value",
        ):
            with self.assertRaises(ValueError):
                parse(raw)
        with self.assertRaises(ValueError):
            read("../unexpected", False)

    def test_causal(self):
        xs = list(range(30))
        self.assertEqual(features(xs + [90])[:-1], features(xs))
        self.assertEqual(robust(features([5] * 12), features([5, 95])), [False, True])

    def test_event_accounting(self):
        t = [datetime(2020, 1, 1) + timedelta(minutes=i) for i in range(8)]
        predicted = episodes(t, [False, True, True, True, False, True, True, False])
        self.assertEqual(predicted, [(t[2], t[3]), (t[6], t[6])])
        self.assertEqual(match(predicted, [(t[1], t[6])]), {"tp": 1, "fp": 1, "fn": 0})
        self.assertEqual(match([(t[0], t[7])], predicted), {"tp": 1, "fp": 0, "fn": 1})
