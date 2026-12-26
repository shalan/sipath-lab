import copy
from pathlib import Path
import tempfile
import unittest

from sipath_lab import history
from sipath_lab.records import read


def sample():
    return read(Path(__file__).parents[1] / "examples" / "synthetic-study.json")


class History(unittest.TestCase):
    def test_idempotence_and_provenance(self):
        s = sample()
        with history.database(":memory:") as db:
            result = history.index(db, [s, s])
            self.assertEqual(result["duplicate_studies"], 1)
            self.assertEqual(list(history.studies(db, "unknown")), [])
            self.assertEqual(history.inspect(db, s["study"]), s)
            changed = copy.deepcopy(s)
            changed["trials"][0]["metrics"]["signoff.wns"] = 4.4
            with self.assertRaisesRegex(ValueError, "different evidence"):
                history.index(db, [changed])
            with self.assertRaisesRegex(ValueError, "already indexed"):
                history.index(db, [dict(s, study="f" * 64)])

    def test_atomic_invalid_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db"
            with self.assertRaises(ValueError):
                with history.database(path) as db:
                    history.index(db, [sample(), {}])
            with history.database(path) as db:
                self.assertFalse(list(history.studies(db)))

    def test_unverified_missing_and_nonfinite(self):
        for field, bad in (("checks", {}), ("verification", "omitted"), ("metrics", {}),
                           ("metrics", {"signoff.wns": float("nan")})):
            s = sample()
            s["trials"][0][field] = bad
            with history.database(":memory:") as db, self.assertRaises(ValueError):
                history.index(db, [s])
