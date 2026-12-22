import unittest

from tools import reference_delta as ref


def sample(size, fixed, no_map=False):
    return {"fixed": [{"ranges": fixed, "no_map": no_map, "reusable": False}],
            "dynamic": [{"node": "wifi", "size": size, "no_map": False, "reusable": True}]}


class DeltaTest(unittest.TestCase):
    def test_dynamic_requests_stay_out_of_the_fixed_totals(self):
        current = sample(28, [(100, 110), (111, 120)])
        previous = sample(24, [(104, 115)], True)
        report = ref.diff(current, previous)
        self.assertEqual(report["lineage_only"]["bytes"], 9)
        self.assertEqual(report["aucb_only"], {"bytes": 1, "ranges": [["0x6e", "0x6f"]]})
        self.assertEqual(report["aucb_no_map_only"]["bytes"], 11)
        self.assertEqual(report["dynamic"]["wifi"]["aucb"]["size"], 24)
        self.assertEqual(report["dynamic"]["wifi"]["lineage"]["size"], 28)

    def test_one_sided_or_ambiguous_dynamic_nodes(self):
        first = sample(1, [(1, 2)])
        other = sample(1, [(1, 2)])
        self.assertEqual(ref.diff(first, other)["dynamic"], {})
        other["dynamic"].clear()
        self.assertIsNone(ref.diff(first, other)["dynamic"]["wifi"]["aucb"])
        first["dynamic"] *= 2
        with self.assertRaises(ValueError):
            ref.diff(first, other)


if __name__ == "__main__":
    unittest.main()
