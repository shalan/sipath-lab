import unittest

from sipath_lab.match import match
from test_history import sample


class Match(unittest.TestCase):
    def setUp(self):
        self.p = sample()["profile"]
        self.q = dict(self.p, inputs="f" * 16, design="another", constraints="9" * 16)

    def test_compatibility(self):
        self.assertEqual(match(self.p, self.p)["kind"], "exact")
        self.assertFalse(match(self.p, self.q)["compatible"])
        self.assertTrue(match(self.p, self.q, transfer=True)["constraints_differ"])
        for key in ("pdk", "tools", "technology"):
            self.assertFalse(match(self.p, dict(self.q, **{key: "z"}), transfer=True)["compatible"])
        self.assertFalse(match(self.p, dict(self.q, design=self.p["design"]), transfer=True)["compatible"])
        self.assertFalse(match(self.p, dict(self.p, constraints="z"))["compatible"])

    def test_distance_and_missing_features(self):
        far = dict(self.q, features=dict(self.q["features"], synth_cells=600))
        d = match(self.p, far, transfer=True)
        self.assertGreater(d["distance"], 0)
        self.assertEqual(d["distance"], match(far, self.p, transfer=True)["distance"])
        self.assertGreater(match(self.p, far, transfer=True, weights={"synth_cells": 20})["distance"],
                           d["distance"])
        for f in ({}, {"synth_period_ns": 21}, {"macros": 2}):
            q = dict(self.q, features=dict(self.q["features"], **f) if f else {})
            self.assertFalse(match(self.p, q, transfer=True)["compatible"])
        with self.assertRaises(ValueError):
            match(self.p, far, transfer=True, weights={"unknown": 0})
