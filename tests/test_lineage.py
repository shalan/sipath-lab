import unittest

from sipath_lab.benchmark import compare
from sipath_lab.records import validate
from test_exchange import comparison


class StagedProposals(unittest.TestCase):
    def test_charge_all_attempts_and_count_one_graph(self):
        a, b, s = comparison()
        for study in (a, b):
            study.update(budget=3, attempted=3)
            study["trials"][0].update(trial=2, proposal_trials=[1, 2, 3])
        result = compare(a, b, s)
        self.assertEqual(result["seeded"]["attempted"], 3)
        self.assertEqual(result["seeded"]["first_feasible"], 2)
        self.assertEqual(result["seeded"]["outcomes"], {"feasible": 1})
        self.assertEqual(result["seeds"][0]["source"], b["trials"][0]["initial_source"])
        self.assertEqual(result["winner"], "seeded")
        del b["trials"][0]["proposal_trials"]
        with self.assertRaises(ValueError):
            compare(a, b, s)

    def test_ambiguous_history_is_rejected(self):
        a, b, s = comparison()
        for proposals in ([], [2], [1, 2], [1, 1], [True], [0], [None]):
            b["trials"][0]["proposal_trials"] = proposals
            with self.subTest(proposals=proposals), self.assertRaises(ValueError):
                validate(b)
        s["trials"][0]["proposal_trials"] = [1, 2]
        with self.assertRaisesRegex(ValueError, "overlap"):
            validate(s)
        a.update(attempted=3, budget=3)
        a["trials"][0]["proposal_trials"] = [1, 3]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate(a)
