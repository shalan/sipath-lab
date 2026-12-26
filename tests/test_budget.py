import unittest

from sipath_lab import benchmark, exchange, history
from sipath_lab.records import read
from sipath_lab.recommend import recommend
from test_exchange import comparison, EXAMPLES


class BudgetEvidence(unittest.TestCase):
    def test_exhaustion_has_no_vote_even_with_an_old_report(self):
        cold, seeded, source = comparison()
        t = seeded["trials"][0]
        t.update(status="failed", execution="budget", verification="inconclusive",
                 checks={}, metrics={}, producers={})
        result = benchmark.compare(cold, seeded, source)
        self.assertEqual(result["seeded"]["attempted"], 1)
        self.assertEqual(result["seeded"]["outcomes"], {"budget": 1})
        self.assertEqual(result["seeds"][0]["outcome"], "budget")
        self.assertIsNone(result["winner"])
        spec = read(EXAMPLES / "search.json")
        with history.database(":memory:") as db:
            history.index(db, [source, seeded])
            history.record(db, result)
            for old in (False, True):
                if old:
                    result["seeds"][0]["outcome"] = "failed"
                    history.record(db, result)
                answer = recommend(history.studies(db), cold["profile"], spec, transfer=True,
                                   transfers=history.transfers(db))
                self.assertEqual(answer["candidates"][0]["params"], t["params"])
                self.assertFalse(answer["playbooks"][0]["failures"])
        t.update(execution="failed")
        answer = recommend([seeded, source], cold["profile"], spec, transfer=True)
        self.assertNotIn(t["params"], [r["params"] for r in answer["candidates"]])

    def test_sharing_keeps_the_verified_point(self):
        _, _, s = comparison()
        trial = s["trials"][-1]
        trial.update(params=s["trials"][1]["params"], execution="budget")
        self.assertEqual(exchange.share([s])["suggestions"][0]["params"], trial["params"])
        trial.update(execution="failed")
        self.assertFalse(exchange.share([s])["suggestions"])
