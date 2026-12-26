import unittest

from sipath_lab import benchmark, exchange
from sipath_lab.records import meets, read, score
from sipath_lab.recommend import recommend
from test_exchange import comparison, EXAMPLES


class SlackPrecision(unittest.TestCase):
    def test_tie_across_all_consumers(self):
        cold, seeded, source = comparison()
        for t in (seeded["trials"][0], source["trials"][1]):
            t["metrics"]["signoff.wns"] = 0.42002
        report = benchmark.compare(cold, seeded, source)
        self.assertEqual(report["winner"], "cold")
        self.assertEqual(report["seeds"][0]["outcome"], "tied")
        self.assertAlmostEqual(report["delta"]["signoff.wns"], 0.00002)
        self.assertEqual(exchange.share([source])["suggestions"][0]["params"], {"place.density": 0.55})
        explanation = recommend([source], source["profile"], read(EXAMPLES / "search.json"), limit=2)
        self.assertEqual([p["support"][0]["rank"] for p in explanation["playbooks"]], [1, 1])

    def test_secondary_objective_raw_gate_and_distinct_slack(self):
        for metric in ("signoff.wns", "signoff.whs", "signoff.tns", "signoff.wns_ss"):
            goals = [{"metric": metric, "goal": "max"}, {"metric": "extract.cell_area_um2", "goal": "min"}]
            a = {"metrics": {metric: -0.00002, "extract.cell_area_um2": 1.00001}}
            b = {"metrics": {metric: 0, "extract.cell_area_um2": 1.00002}}
            self.assertLess(score(a, goals), score(b, goals))
            self.assertFalse(meets(a["metrics"], {metric: {"min": 0}}))
            b["metrics"][metric] = 0.001
            self.assertLess(score(b, goals), score(a, goals))
