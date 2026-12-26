"""Check comparability before computing a deterministic feature distance."""
from __future__ import annotations

import math

from .records import profile, require, number

WEIGHTS = {"synth_cells": 2, "flop_fraction": 2, "synth_period_ns": 2, "synth_area_um2": 1,
           "std_util": 2, "macros": 3}


def characterize(doc):
    require(doc.get("schema") == "sipath.profile/v1", "expected a target profile")
    return profile(doc["profile"])


def features(p):
    values = dict(p["features"])
    if values.get("synth_cells") and "synth_flops" in values:
        values["flop_fraction"] = values["synth_flops"] / values["synth_cells"]
    return values


def match(source, target, *, transfer=False, weights=None):
    """Exact identity first. A changed local design is never mistaken for a held-out design."""
    scale = dict(WEIGHTS)
    if weights is not None:
        require(isinstance(weights, dict) and set(weights) <= scale.keys() and
                all(number(v) and 0 <= v <= 100 for v in weights.values()), "invalid feature weights")
        scale.update(weights)
    require(sum(scale.values()) > 0, "need a positive feature weight")
    mismatch = [key for key in ("pdk", "technology", "tools") if source[key] != target[key]]
    if mismatch:
        return dict(compatible=False, reason="different " + ", ".join(mismatch))
    if source["inputs"] == target["inputs"]:
        if source["constraints"] != target["constraints"] or source["design"] != target["design"]:
            return dict(compatible=False, reason="inconsistent input identity")
        return dict(compatible=True, kind="exact", distance=0.0, differences={})
    if source["design"] == target["design"]:
        return dict(compatible=False, reason="same design with changed inputs or constraints")
    if not transfer:
        return dict(compatible=False, reason="cross-design transfer disabled")
    a, b = features(source), features(target)
    if not all(a.get(key) and b.get(key) for key in ("synth_cells", "synth_period_ns")):
        return dict(compatible=False, reason="missing cell count or period for transfer")
    if bool(a.get("macros")) != bool(b.get("macros")):
        return dict(compatible=False, reason="macro presence differs")
    if max(a["synth_period_ns"], b["synth_period_ns"]) > 2 * min(a["synth_period_ns"], b["synth_period_ns"]):
        return dict(compatible=False, reason="clock periods differ by more than 2x")
    differences = {}
    for key, weight in scale.items():
        if weight:
            if key not in a or key not in b:
                dif = 1.0  # unknown comparisons earn no similarity
            else:
                dif = abs(a[key] - b[key]) / (max(a[key], b[key]) or 1.0)
            differences[key] = dif
    mean = math.fsum(scale[k] * v for k, v in differences.items()) / sum(scale.values())
    return dict(compatible=True, kind="transfer", distance=round(mean, 8),
                constraints_differ=source["constraints"] != target["constraints"],
                differences={k: round(v, 8) for k, v in differences.items()})
