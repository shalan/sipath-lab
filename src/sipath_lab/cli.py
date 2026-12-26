"""JSON in, JSON out. No plugin discovery or tool execution in the indexer."""
import argparse
from collections import Counter
import json
import sqlite3
import sys

from . import history
from .records import read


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
    return cli


def execute(args):
    with history.database(args.db) as db:
        if args.command == "index":
            return history.index(db, (read(f) for f in args.files))
        if args.command == "list":
            return [dict(study=s["study"], design=s["profile"]["design"], pdk=s["profile"]["pdk"],
                         outcomes=Counter(t["status"] for t in s["trials"]))
                    for s in history.studies(db, args.design, args.pdk)]
        if args.command == "inspect":
            return history.inspect(db, args.study)
        raise ValueError("unknown command")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        print(json.dumps(execute(args), indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError, sqlite3.Error) as exc:
        print(f"sipath-lab: {exc}", file=sys.stderr)
        return 2
    return 0
