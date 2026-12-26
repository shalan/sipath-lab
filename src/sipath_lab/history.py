"""One transaction per batch. Measurements and exchanged suggestions never mix."""
from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3

from .records import canonical, digest, require, validate


@contextmanager
def database(path):
    db = sqlite3.connect(path, timeout=10)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        require(version in (0, 1), "unsupported history database version")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS study(
            id TEXT PRIMARY KEY, design TEXT NOT NULL, pdk TEXT NOT NULL, document TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS observations(
            graph TEXT PRIMARY KEY, study TEXT NOT NULL REFERENCES study(id), outcome TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_design ON study(design,pdk);
        CREATE TABLE IF NOT EXISTS shared(id TEXT PRIMARY KEY, suggestion TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS transfer(id TEXT PRIMARY KEY, report TEXT NOT NULL);
        PRAGMA user_version=1;
        """)
        with db:
            yield db
    finally:
        db.close()


def index(db, documents):
    added = trials = duplicates = 0
    for doc in documents:
        validate(doc)
        raw = canonical(doc)
        previous = db.execute("SELECT document FROM study WHERE id=?", (doc["study"],)).fetchone()
        if previous:
            require(previous[0] == raw, "study identifier already bound to different evidence")
            duplicates += 1
            continue
        p = doc["profile"]
        db.execute("INSERT INTO study VALUES(?,?,?,?)", (doc["study"], p["design"], p["pdk"], raw))
        for t in doc["trials"]:
            require(not db.execute("SELECT 1 FROM observations WHERE graph=?", (t["id"],)).fetchone(),
                    "trial graph already indexed in another study")
            db.execute("INSERT INTO observations VALUES(?,?,?)", (t["id"], doc["study"], t["status"]))
            trials += 1
        added += 1
    return dict(studies_added=added, trials_added=trials, duplicate_studies=duplicates)


def studies(db, design=None, pdk=None):
    rows = db.execute("""SELECT document FROM study
        WHERE (? IS NULL OR design=?) AND (? IS NULL OR pdk=?) ORDER BY id""", (design, design, pdk, pdk))
    for (raw,) in rows:
        yield validate(json.loads(raw))


def inspect(db, study):
    row = db.execute("SELECT document FROM study WHERE id=?", (study,)).fetchone()
    require(row, "study not found")
    return validate(json.loads(row[0]))


def record(db, result):
    key = digest(result)
    db.execute("INSERT OR IGNORE INTO transfer VALUES(?,?)", (key, canonical(result)))
    return key


def transfers(db):
    for key, raw in db.execute("SELECT id,report FROM transfer ORDER BY id"):
        result = json.loads(raw)
        require(key == digest(result) and result["schema"] == "sipath.transfer/v1", "changed transfer report")
        yield dict(result, id=key)
