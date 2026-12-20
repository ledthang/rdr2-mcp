"""Local, offline CLI for recording administration, export, replay and diff."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

if __package__:
    from .snapshot_store import MAX_PAYLOAD_BYTES, SnapshotStore, sqlite_features
    from .session_summary import build_checkpoint
else:
    from snapshot_store import MAX_PAYLOAD_BYTES, SnapshotStore, sqlite_features
    from session_summary import build_checkpoint


def _fixture(path):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_PAYLOAD_BYTES + 1)
    if len(raw) > MAX_PAYLOAD_BYTES:
        raise ValueError("Fixture too large")
    return json.loads(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="Explicit local snapshot database")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("features")
    commands.add_parser("prune")
    export = commands.add_parser("export")
    export.add_argument("--format", choices=("json", "jsonl"), default="json")
    export.add_argument("--kind", choices=("telemetry", "diagnostic"))
    replay = commands.add_parser("replay")
    replay.add_argument("id", type=int)
    checkpoint = commands.add_parser("checkpoint", help="Export a labeled summary-only historical checkpoint to stdout")
    checkpoint.add_argument("id", type=int)
    checkpoint.add_argument("--label", required=True)
    diff = commands.add_parser("diff")
    diff.add_argument("before", type=int)
    diff.add_argument("after", type=int)
    fixture = commands.add_parser("import-fixture")
    fixture.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    if args.command == "features":
        print(json.dumps(sqlite_features(), indent=2))
        return 0
    if args.db is None:
        parser.error("--db is required")
    try:
        store = SnapshotStore(args.db)
        if args.command == "export":
            rows = store.records(args.kind)
            if args.format == "jsonl":
                for row in rows:
                    print(json.dumps(row, allow_nan=False))
            else:
                print(json.dumps(rows, indent=2, allow_nan=False))
        elif args.command == "replay":
            print(json.dumps(store.replay(args.id), indent=2, allow_nan=False))
        elif args.command == "checkpoint":
            print(json.dumps(build_checkpoint(store.replay(args.id), args.label),
                             indent=2, allow_nan=False))
        elif args.command == "diff":
            print(json.dumps(store.diff(args.before, args.after), indent=2, allow_nan=False))
        elif args.command == "import-fixture":
            print(json.dumps({"inserted": store.record_fixture(_fixture(args.file))}))
        elif args.command == "prune":
            store.prune()
    except (OSError, ValueError, sqlite3.Error, OverflowError, RecursionError):
        # Do not surface fixture data, private paths or SQL error details.
        print("Snapshot command failed; check the database, fixture, or snapshot ID.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
