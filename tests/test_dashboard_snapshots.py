"""Smoke checks for two dashboard paths backed by the saved model snapshot."""

import unittest

from api.main import peers, scenario


class DashboardSnapshotTest(unittest.TestCase):
    def test_peer_list_can_be_ranked(self):
        result = peers("01-0010")
        self.assertEqual(len(result["members"]), 12)
        self.assertTrue(all(member["district_code"] != "01-0010" for member in result["members"]))

    def test_scenario_starts_at_its_own_baseline(self):
        result = scenario("01-0010", None)
        self.assertEqual(result["difference"], 0)


if __name__ == "__main__":
    unittest.main()
