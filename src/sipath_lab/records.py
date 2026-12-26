"""The v1 contract is data only. Only index exports from trusted workers."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

GATES = ("setup", "hold", "drc", "lvs", "drv", "annotation", "antenna", "density")
FEATURES = ("synth_cells", "synth_flops", "synth_period_ns", "synth_area_um2", "std_util", "macros")


def require(test, message):
    if not test:
        raise ValueError(message)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON key")
    return result


def read(path):
    data = json.loads(Path(path).read_bytes(), object_pairs_hook=_unique)
    canonical(data)  # reject NaN and infinity anywhere
    return data


def identifier(value, label, length=64):
    require(isinstance(value, str) and len(value) == length and re.fullmatch("[a-f0-9]+", value),
            f"invalid {label} digest")


def profile(p):
    require(isinstance(p, dict), "expected design profile")
    for key in ("design", "pdk"):
        require(isinstance(p.get(key), str) and p[key].strip(), f"missing {key}")
    for key in ("inputs", "technology", "tools", "constraints"):
        identifier(p.get(key), key, 16)
    features = p.get("features")
    require(isinstance(features, dict) and set(features) <= set(FEATURES), "invalid feature names")
    require(all(number(v) and v >= 0 for v in features.values()), "invalid feature value")
    return p


def objectives(value):
    if isinstance(value, dict):
        value = [dict(metric=k, goal=v) for k, v in value.items()]
    require(isinstance(value, list) and value, "expected ordered objectives")
    seen = set()
    for item in value:
        require(isinstance(item, dict) and set(item) == {"metric", "goal"} and item["goal"] in ("min", "max")
                and isinstance(item["metric"], str) and "." in item["metric"] and item["metric"] not in seen,
                "invalid or duplicate objective")
        seen.add(item["metric"])
    return value


def constraints(value):
    require(isinstance(value, dict), "invalid bounds")
    for key, limits in value.items():
        require("." in key and isinstance(limits, dict) and limits and set(limits) <= {"min", "max"}
                and all(number(v) for v in limits.values())
                and limits.get("min", -math.inf) <= limits.get("max", math.inf), f"invalid bound {key}")
    return value


def meets(metrics, bounds):
    return all(number(metrics.get(k)) and limits.get("min", -math.inf) <= metrics[k] <= limits.get("max", math.inf)
               for k, limits in bounds.items())


def score(t, goals):
    """Compare signoff slacks in ns at SiPath's 1 ps resolution, leaving evidence intact."""
    def value(goal):
        metric = goal["metric"]
        raw = t["metrics"][metric]
        if metric.startswith(("signoff.wns_", "signoff.whs_", "signoff.tns_")) or metric in (
                "signoff.wns", "signoff.whs", "signoff.tns"):
            raw = round(raw, 3)
        return raw if goal["goal"] == "min" else -raw

    return tuple(value(o) for o in goals)


def eligible(t):
    return (t["status"] == "feasible" and t["execution"] == "completed" and t["verification"] == "passed"
            and all(t.get("checks", {}).get(g) == "passed" for g in GATES))


def outcome(trial):
    """Resource exhaustion is evidence about the budget, not the design point."""
    return "budget" if trial.get("execution") == "budget" else trial["status"]


def validate(study):
    require(study.get("schema") == "sipath.experiments/v1", "expected sipath.experiments/v1")
    identifier(study.get("study"), "study")
    identifier(study.get("search"), "search", 16)
    profile(study["profile"])
    goals = objectives(study["objectives"])
    require(type(study["objectives"]) is list, "study objectives must be an ordered list")
    bounds = constraints(study["constraints"])
    trials = study["trials"]
    require(isinstance(trials, list) and trials and type(study["budget"]) is int and
            type(study["attempted"]) is int and len(trials) <= study["attempted"] <= study["budget"],
            "invalid trial count or budget")
    ids, numbers, claimed = set(), set(), set()
    for t in trials:
        identifier(t["id"], "trial")
        require(type(t["trial"]) is int and 1 <= t["trial"] <= study["attempted"]
                and t["id"] not in ids and t["trial"] not in numbers, "duplicate or invalid trial")
        proposals = t.get("proposal_trials", [t["trial"]])
        require(isinstance(proposals, list) and proposals
                and all(type(n) is int and 1 <= n <= study["attempted"] for n in proposals)
                and proposals == sorted(set(proposals)) and t["trial"] in proposals
                and not claimed.intersection(proposals), "invalid or overlapping proposal history")
        claimed.update(proposals)
        if "initial_source" in t:
            require(isinstance(t["initial_source"], str) and t["initial_source"].strip(), "invalid initial source")
        ids.add(t["id"])
        numbers.add(t["trial"])
        require(isinstance(t["params"], dict) and t["params"] and all(
            "." in k and (number(v) or type(v) in (bool, str)) for k, v in t["params"].items()), "invalid point")
        require(t["status"] in ("feasible", "ineligible", "pruned", "failed", "unverified"), "unknown status")
        require(isinstance(t["execution"], str) and isinstance(t["verification"], str), "invalid trial state")
        metrics = t["metrics"]
        require(isinstance(metrics, dict) and all(number(v) for v in metrics.values())
                and isinstance(t["producers"], dict) and set(t["producers"]) == set(metrics)
                and all(isinstance(v, str) and v for v in t["producers"].values()), "invalid metric evidence")
        if t["status"] == "feasible":
            require(eligible(t), "missing verification evidence")
            require(all(g["metric"] in metrics for g in goals) and meets(metrics, bounds),
                    "missing objective or violated bound")
    if any("proposal_trials" in t for t in trials):
        require(len(claimed) == study["attempted"], "incomplete proposal history")
    canonical(study)
    return study
