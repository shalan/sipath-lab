"""Exchange only a narrow set of numeric or boolean tuning suggestions."""
import json

from .records import canonical, digest, eligible, identifier, number, outcome, require, score, validate

SCHEMA = "sipath.strategies/v1"
NUMERIC = {"place.density", "place.seed", "place.max_util", "cts.distance_between_buffers",
           "cts.sink_clustering_size", "cts.sink_clustering_levels", "route_digital.iters"}
BOOLEAN = {"place.timing_driven", "place.routability_driven", "place.improve_placement",
           "cts.lift_clock_gates", "route_digital.repair_after_grt"}


def safe(point):
    return isinstance(point, dict) and bool(point) and all(
        (key in NUMERIC and number(value)) or (key in BOOLEAN and type(value) is bool)
        for key, value in point.items())


def share(studies):
    """At most one winning point per study. Never drop just part of a point."""
    result = {}
    for study in studies:
        validate(study)
        p = study["profile"]
        order = sorted((t for t in study["trials"] if eligible(t)),
                       key=lambda t: (score(t, study["objectives"]), t["trial"]))
        if not order:
            continue
        point = order[0]["params"]
        if not safe(point) or any(outcome(t) in ("failed", "ineligible") and t["params"] == point
                                  for t in study["trials"]):
            continue
        suggestion = dict(technology=p["technology"], tools=p["tools"], params=point,
                          policy=digest([study["objectives"], study["constraints"]]))
        result[digest(suggestion)] = suggestion
    return dict(schema=SCHEMA, suggestions=[result[k] for k in sorted(result)])


def check(s):
    require(isinstance(s, dict) and set(s) == {"technology", "tools", "policy", "params"}
            and safe(s["params"]), "unsupported shared fields or values")
    for field in ("technology", "tools"):
        identifier(s[field], field, 16)
    identifier(s["policy"], "policy")
    return digest(s)


def ingest(db, doc):
    require(isinstance(doc, dict) and set(doc) == {"schema", "suggestions"} and doc["schema"] == SCHEMA
            and isinstance(doc["suggestions"], list), f"expected {SCHEMA}")
    rows = [(check(s), canonical(s)) for s in doc["suggestions"]]
    count = db.executemany("INSERT OR IGNORE INTO shared VALUES(?,?)", rows).rowcount
    return dict(suggestions_added=count, duplicates=len(rows) - count)


def shared(db):
    for key, raw in db.execute("SELECT id,suggestion FROM shared ORDER BY id"):
        doc = json.loads(raw)
        require(check(doc) == key, "changed shared suggestion")
        yield dict(doc, id=key)
