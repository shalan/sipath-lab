from pathlib import Path
import json
import unittest

from sipath_lab import benchmark, exchange, history
from sipath_lab.recommend import recommend
from sipath_lab.records import read
from test_history import sample

EXAMPLES = Path(__file__).parents[1] / "examples"


def comparison():
    a, b, source = sample(), sample(), sample()
    for index, study in enumerate((a, b)):
        study.update(profile=read(EXAMPLES / "target.json")["profile"],
                     attempted=1, budget=1, study=str(index) * 64)
        row = study["trials"][index]
        study["trials"] = [dict(row, trial=1, id=str(index + 2) * 64)]
    b["trials"][0]["initial_source"] = source["trials"][1]["id"]
    return a, b, source


class Sharing(unittest.TestCase):
    def test_export_allowlist(self):
        s = sample()
        s["profile"]["design"] = "CONFIDENTIAL"
        s["trials"][1]["log"] = "/secret/log"
        doc = exchange.share([s, s])
        raw = json.dumps(doc)
        self.assertEqual(len(doc["suggestions"]), 1)
        for value in ("CONFIDENTIAL", "secret", s["study"], s["trials"][1]["id"],
                      s["profile"]["inputs"], "signoff", "passed"):
            self.assertNotIn(value, raw)
        s["trials"][1]["params"]["user.path"] = "/private/design"
        self.assertEqual(exchange.share([s])["suggestions"], [])

    def test_shared_is_separate_and_lower_priority(self):
        source = sample()
        doc = exchange.share([source])
        target = read(EXAMPLES / "target.json")["profile"]
        spec = read(EXAMPLES / "search.json")
        with history.database(":memory:") as db:
            self.assertEqual(exchange.ingest(db, doc)["suggestions_added"], 1)
            self.assertEqual(exchange.ingest(db, doc)["duplicates"], 1)
            self.assertFalse(list(history.studies(db)))
            hints = list(exchange.shared(db))
            self.assertFalse(recommend([], target, spec, shared=hints)["candidates"])
            result = recommend([], target, spec, transfer=True, shared=hints)
            self.assertEqual(result["playbooks"][0]["kind"], "shared")
            self.assertFalse(result["playbooks"][0]["support"])
            local = recommend([source], target, spec, transfer=True, shared=hints)
            self.assertEqual(local["playbooks"][0]["kind"], "transfer")
            for p, policy in ((dict(target, tools="9" * 16), spec), (target, dict(spec, constraints={}))):
                self.assertFalse(recommend([], p, policy, transfer=True, shared=hints)["candidates"])

    def test_refuse_custom_fields_code_and_floats_for_flags(self):
        doc = exchange.share([sample()])
        h = doc["suggestions"][0]
        with history.database(":memory:") as db:
            for other in (dict(h, winner=True), dict(h, params={"place.density": "run()"}),
                          dict(h, params={"place.improve_placement": 1}), dict(h, params={"plugin.path": 1})):
                with self.assertRaises(ValueError):
                    exchange.ingest(db, dict(doc, suggestions=[h, other]))
            self.assertFalse(list(exchange.shared(db)))


class HeldOut(unittest.TestCase):
    def test_compare_and_report_regression(self):
        a, b, source = comparison()
        self.assertEqual(benchmark.compare(a, b, source)["winner"], "seeded")
        b["trials"][0]["metrics"]["signoff.wns"] = 0
        report = benchmark.compare(a, b, source)
        self.assertEqual(report["winner"], "cold")
        self.assertAlmostEqual(report["delta"]["signoff.wns"], -0.42)
        self.assertEqual(report["cold"]["first_feasible"], 1)
        b["trials"][0]["status"] = "failed"
        report = benchmark.compare(a, b, source)
        self.assertEqual(report["seeded"]["outcomes"], {"failed": 1})
        self.assertIsNone(report["winner"])

    def test_regression_memory_is_local_and_scoped(self):
        a, b, source = comparison()
        b["trials"][0]["metrics"]["signoff.wns"] = 0
        spec = read(EXAMPLES / "search.json")
        target = a["profile"]
        with history.database(":memory:") as db:
            result = benchmark.compare(a, b, source)
            self.assertEqual(result["seeds"][0]["outcome"], "regressed")
            history.record(db, result)
            history.record(db, result)
            reports = list(history.transfers(db))
            self.assertEqual(len(reports), 1)
            again = recommend([source], target, spec, transfer=True, transfers=reports)
            self.assertEqual(again["candidates"][0]["params"]["place.density"], 0.55)
            self.assertTrue(any(r.get("report") == reports[0]["id"] for r in again["rejected"]))
            other = recommend([source], dict(target, inputs="d" * 16), spec, transfer=True, transfers=reports)
            self.assertEqual(other["candidates"][0]["params"]["place.density"], 0.65)

    def test_refuse_mismatched_or_leaked_results(self):
        for change in ({"budget": 2}, {"search": "e" * 16}, {"constraints": {}},
                       {"profile": sample()["profile"]}):
            a, b, source = comparison()
            with self.assertRaises(ValueError):
                benchmark.compare(a, dict(b, **change), source)
        for change in ({"params": {"place.density": 0.75}}, {"initial_source": "7" * 64},
                       {"id": "2" * 64}):
            a, b, source = comparison()
            b["trials"][0].update(change)
            with self.assertRaises(ValueError):
                benchmark.compare(a, b, source)
        a, b, source = comparison()
        source["profile"] = a["profile"]
        with self.assertRaises(ValueError):
            benchmark.compare(a, b, source)
