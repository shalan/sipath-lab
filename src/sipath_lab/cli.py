"""JSON in, JSON out. No plugin discovery or tool execution in the indexer."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

from . import benchmark, exchange, history, recommend
from .match import characterize
from .records import outcome, read


def parser():
    cli = argparse.ArgumentParser(prog="sipath-lab", description=__doc__)
    cli.add_argument("--db", default="lab.sqlite3", help="local SQLite file")
    sub = cli.add_subparsers(dest="command", required=True)
    load = sub.add_parser("index", help="index trusted local SiPath exports")
    load.add_argument("files", nargs="+")
    listing = sub.add_parser("list", help="list studies and outcomes")
    listing.add_argument("--design")
    listing.add_argument("--pdk")
    show = sub.add_parser("inspect", help="show a local study with trial provenance")
    show.add_argument("study")
    share = sub.add_parser("share", help="export numeric or boolean suggestions from chosen studies")
    share.add_argument("studies", nargs="+", help="explicit local study identifiers")
    ingest = sub.add_parser("import-shared", help="import sanitized suggestions as advisory only")
    ingest.add_argument("file")
    compare = sub.add_parser("compare", help="compare cold and seeded campaigns on a held-out target")
    compare.add_argument("cold")
    compare.add_argument("seeded")
    compare.add_argument("--source", required=True)
    compare.add_argument("--record", action="store_true", help="remember target-specific transfer outcomes")
    compare.add_argument("--evidence", help="link a local evaluation by SHA-256 only")
    sub.add_parser("transfers", help="list saved transfer reports")
    suggest = sub.add_parser("recommend", help="rank eligible strategies and explain rejections")
    suggest.add_argument("profile")
    suggest.add_argument("spec", help="unseeded target search specification in JSON")
    suggest.add_argument("--limit", type=int, default=1)
    suggest.add_argument("--transfer", action="store_true", help="also consider other designs")
    suggest.add_argument("--include-shared", action="store_true", help="consider advisory points after local evidence")
    suggest.add_argument("--weights", help="JSON file with feature weights")
    suggest.add_argument("--emit", choices=("explanation", "warm-spec", "proposals"), default="explanation")
    return cli


def execute(args):
    if args.command == "compare":
        result = benchmark.compare(read(args.cold), read(args.seeded), read(args.source))
        if args.evidence:
            result["evidence_sha256"] = hashlib.sha256(Path(args.evidence).read_bytes()).hexdigest()
        if args.record:
            with history.database(args.db) as db:
                result["id"] = history.record(db, result)
        return result
    with history.database(args.db) as db:
        if args.command == "transfers":
            return list(history.transfers(db))
        if args.command == "index":
            return history.index(db, (read(f) for f in args.files))
        if args.command == "list":
            return [dict(study=s["study"], design=s["profile"]["design"], pdk=s["profile"]["pdk"],
                         outcomes=Counter(outcome(t) for t in s["trials"]))
                    for s in history.studies(db, args.design, args.pdk)]
        if args.command == "inspect":
            return history.inspect(db, args.study)
        if args.command == "share":
            return exchange.share(history.inspect(db, k) for k in args.studies)
        if args.command == "import-shared":
            return exchange.ingest(db, read(args.file))
        if args.command == "recommend":
            if args.include_shared and not args.transfer:
                raise ValueError("--include-shared requires --transfer")
            target = characterize(read(args.profile))
            spec = read(args.spec)
            result = recommend.recommend(history.studies(db), target, spec, transfer=args.transfer,
                                         shared=exchange.shared(db) if args.include_shared else (),
                                         transfers=history.transfers(db),
                                         weights=read(args.weights) if args.weights else None, limit=args.limit)
            if args.emit == "warm-spec":
                return recommend.warm_spec(spec, result)
            if args.emit == "proposals":
                return recommend.proposals(result)
            return result
        raise ValueError("unknown command")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        print(json.dumps(execute(args), indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError, RecursionError, sqlite3.Error) as exc:
        print(f"sipath-lab: {exc}", file=sys.stderr)
        return 2
    return 0
