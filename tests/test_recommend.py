import copy
from pathlib import Path
import unittest

from sipath_lab.match import characterize
from sipath_lab.records import read
from sipath_lab.recommend import in_space, proposals, recommend, warm_spec
from test_history import sample


class Recommendation(unittest.TestCase):
    def setUp(self):
        examples = Path(__file__).parents[1] / "examples"
        self.target = characterize(read(examples / "target.json"))
        self.spec = read(examples / "search.json")
        self.study = sample()

    def test_exact_and_transfer(self):
        s = self.study
        exact = recommend([s], s["profile"], self.spec, limit=2)
        self.assertEqual([p["params"]["place.density"] for p in exact["candidates"]], [0.65, 0.55])
        self.assertEqual(exact["playbooks"][0]["kind"], "exact")
        self.assertFalse(recommend([s], self.target, self.spec)["candidates"])
        result = recommend([s], self.target, self.spec, transfer=True)
        packet = proposals(result)
        self.assertEqual(packet["target"], self.target["inputs"])
        self.assertEqual(packet["candidates"], [{"params": {"place.density": 0.65}, "source": "6" * 64}])
        warm = warm_spec(self.spec, result)
        self.assertEqual(warm.pop("initial_trials"), packet["candidates"])
        self.assertEqual(warm, self.spec)
        self.assertEqual(result["playbooks"][0]["kind"], "transfer")

    def test_no_stale_or_wrong_policy(self):
        s = self.study
        for target, spec in ((dict(s["profile"], inputs="e" * 16), self.spec),
                             (s["profile"], dict(self.spec, constraints={})),
                             (s["profile"], dict(self.spec, objectives={"signoff.wns": "min"}))):
            result = recommend([s], target, spec, transfer=True)
            self.assertFalse(result["candidates"])
            with self.assertRaises(ValueError):
                warm_spec(spec, result)
        with self.assertRaises(ValueError):
            recommend([s], self.target, self.spec, limit=3)
        with self.assertRaises(ValueError):
            recommend([s], self.target, dict(self.spec, initial_trials=[]))

    def test_failure_history(self):
        s = self.study
        other = copy.deepcopy(s)
        other["study"] = "b" * 64
        failed = other["trials"][-1]
        failed["params"] = {"place.density": 0.65}
        other["trials"] = [failed]
        result = recommend([s, other], s["profile"], self.spec, limit=2)
        self.assertEqual([c["params"]["place.density"] for c in result["candidates"]], [0.55])
        self.assertIn("previous failure on target", [r["reason"] for r in result["rejected"]])
        x = recommend([s, other], self.target, self.spec, transfer=True, limit=2)
        self.assertTrue(any(p["failures"] for p in x["playbooks"]))
        self.assertEqual(x["candidates"], recommend([other, s], self.target, self.spec,
                                                    transfer=True, limit=2)["candidates"])

    def test_space_matches_typed_choices_and_lattice(self):
        self.assertFalse(in_space({"x": 1}, {"x": [True]}))
        self.assertFalse(in_space({"x": 1}, {"x": [1], "y": [1]}))
        axis = {"x": {"low": 0.5, "high": 0.7, "step": 0.05}}
        self.assertTrue(in_space({"x": 0.65}, axis))
        self.assertFalse(in_space({"x": 0.655}, axis))
        self.assertFalse(in_space({"x": 0.8}, axis))
