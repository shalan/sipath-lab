"""Compare two verified experiments on the same held-out design."""
from collections import Counter

from .match import match
from .records import canonical, digest, eligible, outcome as observation, require, score, validate


def summary(study):
    rows = study["trials"]
    qualified = [r for r in rows if eligible(r)]
    best = min(qualified, key=lambda r: (score(r, study["objectives"]), r["trial"]), default=None)
    return dict(attempted=study["attempted"], outcomes=dict(Counter(observation(r) for r in rows)),
                first_feasible=min((r["trial"] for r in qualified), default=None), best=best)


def compare(cold, seeded, source):
    for s in (cold, seeded, source):
        validate(s)
    require(len({s["study"] for s in (cold, seeded, source)}) == 3, "expected three distinct studies")
    ids = [t["id"] for s in (cold, seeded, source) for t in s["trials"]]
    require(len(ids) == len(set(ids)), "reused trial graphs")
    for k in ("budget", "attempted", "search"):
        require(cold[k] == seeded[k], f"unequal {k}")
    for key in ("design", "inputs", "tools", "technology", "constraints", "pdk"):
        require(cold["profile"][key] == seeded["profile"][key], f"target {key} differs")
    for key in ("objectives", "constraints"):
        require(cold[key] == seeded[key] == source[key], f"inconsistent {key}")
    context = match(source["profile"], cold["profile"], transfer=True)
    require(context.get("kind") == "transfer", "need a compatible, separate source design")
    require(all("initial_source" not in t for t in cold["trials"]), "cold study contains seeds")
    points = {t["id"]: canonical(t["params"]) for t in source["trials"] if eligible(t)}
    starts = [t for t in seeded["trials"] if "initial_source" in t]
    origins = [t.get("proposal_trials", [t["trial"]])[0] for t in starts]
    require(starts and sorted(origins) == list(range(1, len(starts) + 1)) and
            all(points.get(t["initial_source"]) == canonical(t["params"]) for t in starts),
            "seeds must start the study and match verified source points")
    for s in (cold, seeded):
        covered = sum(len(t.get("proposal_trials", [t["trial"]])) for t in s["trials"])
        require(covered == s["attempted"], "need evidence for every target attempt")
    a, b = summary(cold), summary(seeded)
    result = dict(schema="sipath.transfer/v1", source=source["profile"]["design"], target=cold["profile"]["design"],
                  studies={k: s["study"] for k, s in (("source", source), ("cold", cold), ("seeded", seeded))},
                  inputs=cold["profile"]["inputs"], policy=digest([cold["objectives"], cold["constraints"]]),
                  budget=cold["budget"], cold=a, seeded=b, winner=None, delta={}, seeds=[])
    for t in starts:
        outcome = "unknown"
        if observation(t) in ("budget", "failed", "ineligible"):
            outcome = observation(t)
        elif eligible(t) and a["best"]:
            left, right = score(a["best"], cold["objectives"]), score(t, cold["objectives"])
            outcome = "regressed" if right > left else "improved" if right < left else "tied"
        result["seeds"].append(dict(outcome=outcome, source=t["initial_source"], trial=t["id"], params=t["params"]))
    if a["best"] and b["best"]:
        goals = cold["objectives"]
        left, right = a["best"]["metrics"], b["best"]["metrics"]
        result.update(winner="seeded" if score(b["best"], goals) < score(a["best"], goals) else "cold",
                      delta={k: right[k] - left[k] for k in sorted(left.keys() & right.keys())})
    else:
        result["reason"] = "both studies need a verified, feasible trial for a QoR comparison"
    return result
