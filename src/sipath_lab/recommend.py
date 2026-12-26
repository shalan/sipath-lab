"""Turn measured parameter sets into reviewable, bounded, parameter-only proposals."""
from __future__ import annotations

from fractions import Fraction
from collections import defaultdict
from copy import deepcopy

from .match import match
from .records import canonical, constraints, digest, eligible, number, objectives, outcome, require, score


def in_space(point, space):
    if point.keys() != space.keys():
        return False
    for name, axis in space.items():
        v = point[name]
        if isinstance(axis, list):
            if not any(type(x) is type(v) and v == x for x in axis):
                return False
        else:
            if not number(v) or not axis["low"] <= v <= axis["high"]:
                return False
            if "step" in axis:
                offset = Fraction(str(v)) - Fraction(str(axis["low"]))
                if offset % Fraction(str(axis["step"])):
                    return False
    return True


def policy(spec):
    require(isinstance(spec, dict) and "initial_trials" not in spec, "start with an unseeded target policy")
    require(type(spec.get("max_trials")) is int and spec["max_trials"] > 0, "invalid target trial budget")
    axes = spec.get("space")
    require(isinstance(axes, dict) and axes, "need a nonempty search space")
    for name, axis in axes.items():
        if isinstance(axis, list):
            require(axis and all(number(x) or type(x) in (str, bool) for x in axis), f"invalid choices for {name}")
        else:
            require(isinstance(axis, dict) and {"low", "high"} <= axis.keys() <= {"low", "high", "step"}
                    and all(number(v) for v in axis.values()) and axis["low"] < axis["high"]
                    and axis.get("step", 1) > 0, f"invalid range for {name}")
    return objectives(spec["objectives"]), constraints(spec.get("constraints", {}))


def recommend(studies, target, spec, *, limit=1, transfer=False, weights=None, shared=(), transfers=()):
    goals, bounds = policy(spec)
    require(type(limit) is int and 1 <= limit <= spec["max_trials"], "limit must fit max_trials")
    pool = {}
    blocked = set()
    rejected = []
    comparisons = []
    failures = defaultdict(list)
    exhausted = set()
    for study in studies:
        exhausted.update(t["id"] for t in study["trials"] if outcome(t) == "budget")
        p = study["profile"]
        similarity = match(p, target, transfer=transfer, weights=weights)
        comparisons.append(dict(study=study["study"], **similarity))
        if not similarity["compatible"]:
            continue
        if study["objectives"] != goals or study["constraints"] != bounds:
            rejected.append(dict(study=study["study"], reason="different objectives or bounds"))
            continue
        # Use ranks within each design. Raw slack is not comparable across clock targets.
        order = sorted((t for t in study["trials"] if eligible(t)), key=lambda t: (score(t, goals), t["id"]))
        ranks = {}
        for i, t in enumerate(order):
            ranks.setdefault(score(t, goals), i)
        for t in study["trials"]:
            params, source = t["params"], t["id"]
            if not in_space(params, spec["space"]):
                rejected.append(dict(source=source, reason="outside target space"))
                continue
            key = canonical(params)
            if not eligible(t):
                if outcome(t) in ("ineligible", "failed"):
                    failures[key].append(dict(source=source, outcome=t["status"]))
                    if similarity["kind"] == "exact":
                        blocked.add(key)
                rejected.append(dict(source=source, reason=outcome(t)))
                continue
            entry = pool.setdefault(key, dict(params=params, support=[]))
            rank = ranks[score(t, goals)]
            entry["support"].append(dict(source=source, study=study["study"], kind=similarity["kind"],
                                         rank=rank + 1, distance=similarity["distance"],
                                         fraction=rank / max(1, len(order) - 1)))
    for report in transfers:
        if report["inputs"] == target["inputs"] and report["policy"] == digest([goals, bounds]):
            for seed in report["seeds"]:
                # Older transfer reports called budget stops failures. Check the
                # original trial when its graph is present in the local index.
                if seed.get("trial") in exhausted:
                    continue
                if seed["outcome"] in ("regressed", "failed", "ineligible"):
                    blocked.add(canonical(seed["params"]))
                    rejected.append(dict(params=seed["params"], reason="recorded transfer " + seed["outcome"],
                                         report=report["id"]))
    if transfer:
        for hint in shared:
            if any(hint[k] != target[k] for k in ("technology", "tools")):
                rejected.append(dict(source=hint["id"], reason="shared technology or tools differ"))
                continue
            if hint["policy"] != digest([goals, bounds]):
                rejected.append(dict(source=hint["id"], reason="different shared objective policy"))
                continue
            if not in_space(hint["params"], spec["space"]):
                rejected.append(dict(source=hint["id"], reason="shared point outside target space"))
                continue
            key = canonical(hint["params"])
            pool.setdefault(key, dict(params=hint["params"], support=[], hint=hint["id"]))
    choices = []
    for key, entry in pool.items():
        if key in blocked:
            if failures[key]:
                rejected.append(dict(params=entry["params"], reason="previous failure on target"))
            continue
        support = entry["support"]
        support.sort(key=lambda s: (s["kind"] != "exact", s["distance"], s["rank"], s["source"]))
        if support:
            best = support[0]
            priority = 0 if best["kind"] == "exact" else 1
            source = best["source"]
            penalty = (sum(s["fraction"] + s["distance"] for s in support) + 2 * len(failures[key]))
            penalty /= len(support) + len(failures[key])
        else:
            priority, source, penalty = 2, entry["hint"], 2
        entry.update(source=source, failures=sorted(failures[key], key=lambda f: f["source"]),
                     kind=("exact", "transfer", "shared")[priority])
        choices.append(((priority, penalty, -len(support), key), entry))
    selected = [entry for _, entry in sorted(choices)[:limit]]
    points = [dict(params=item["params"], source=item["source"]) for item in selected]
    return dict(schema="sipath.recommendations/v1", target=target["inputs"], comparisons=comparisons, rejected=rejected,
                playbooks=selected, candidates=points)


def warm_spec(spec, result):
    require(result["candidates"], "no compatible candidates for this target")
    return dict(deepcopy(spec), initial_trials=deepcopy(result["candidates"]))


def proposals(result):
    require(result["candidates"], "no compatible candidates for this target")
    return dict(schema="sipath.proposals/v1", target=result["target"], candidates=deepcopy(result["candidates"]))
