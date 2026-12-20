"""Explicit offline persistence for portable personal bookmarks."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import sqlite3


APP_ID = 0x5244424D  # RDBM, separate from telemetry history.
VERSION = 1
MAX_BOOKMARKS = 256
MAX_DOCUMENT = 4096
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}")
COLUMNS = ("id", "label", "x", "y", "z", "captured_at_unix_ms")
DDL = ("CREATE TABLE bookmarks (id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL, "
       "x REAL NOT NULL, y REAL NOT NULL, z REAL NOT NULL, captured_at_unix_ms INTEGER NOT NULL)")


def read_record(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_DOCUMENT + 1)
    if len(raw) > MAX_DOCUMENT:
        raise ValueError("bookmark document too large")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("incorrect bookmark document")
    if data.get("state") == "portable_bookmark" and data.get("saved") is False:
        data = data.get("bookmark")
    if (not isinstance(data, dict)
            or set(data) != {"format_version", "label", "coordinates", "captured_at_unix_ms"}
            or type(data["format_version"]) is not int or data["format_version"] != VERSION):
        raise ValueError("incorrect bookmark fields")
    label, coords, stamp = data["label"], data["coordinates"], data["captured_at_unix_ms"]
    if (not isinstance(label, str) or not LABEL.fullmatch(label)
            or type(stamp) is not int or not 1 <= stamp <= 2**53 - 1
            or not isinstance(coords, dict) or set(coords) != {"x", "y", "z"}
            or not all(type(v) in (int, float) and -100000 <= v <= 100000 and math.isfinite(v)
                       for v in coords.values())):
        raise ValueError("incorrect bookmark values")
    return label, coords["x"], coords["y"], coords["z"], stamp


def _validate(conn):
    if (conn.execute("PRAGMA application_id").fetchone()[0] != APP_ID
            or conn.execute("PRAGMA user_version").fetchone()[0] != VERSION):
        raise ValueError("not a supported bookmark database")
    objects = conn.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY name").fetchmany(3)
    if objects != [("table", "bookmarks", DDL),
                   ("table", "sqlite_sequence", "CREATE TABLE sqlite_sequence(name,seq)")]:
        raise ValueError("unexpected bookmark database schema")


def _run(db, command, record=None, bookmark_id=None):
    if not db.is_absolute() or db.is_symlink():
        raise ValueError("use an absolute non-symlink database path")
    created = False
    if command == "add":
        try:
            descriptor = os.open(db, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
            created = True
    mode = "ro" if command == "list" else "rw"
    con = sqlite3.connect(db.as_uri() + "?mode=" + mode, uri=True, timeout=2)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        with con:
            if mode == "rw":
                con.execute("BEGIN IMMEDIATE")
            if created:
                con.execute(f"PRAGMA application_id={APP_ID}")
                con.execute(f"PRAGMA user_version={VERSION}")
                con.execute(DDL)
            _validate(con)
            if command == "add":
                if con.execute("SELECT count(*) FROM bookmarks").fetchone()[0] >= MAX_BOOKMARKS:
                    raise ValueError("bookmark database is full")
                cur = con.execute("INSERT INTO bookmarks (label,x,y,z,captured_at_unix_ms) VALUES (?,?,?,?,?)", record)
                return {"stored": True, "id": cur.lastrowid}
            if command == "delete":
                cur = con.execute("DELETE FROM bookmarks WHERE id=?", (bookmark_id,))
                return {"deleted": cur.rowcount == 1}
            rows = con.execute("SELECT id,label,x,y,z,captured_at_unix_ms FROM bookmarks ORDER BY id LIMIT ?",
                               (MAX_BOOKMARKS + 1,)).fetchall()
            if len(rows) > MAX_BOOKMARKS:
                raise ValueError("bookmark database exceeds configured limit")
            return {"historical": True, "bookmarks": [dict(zip(COLUMNS, row)) for row in rows]}
    finally:
        con.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="absolute path to a dedicated private bookmark DB")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("bookmark", type=Path)
    commands.add_parser("list")
    delete = commands.add_parser("delete")
    delete.add_argument("id", type=int)
    delete.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "delete" and (not args.confirm or not 1 <= args.id <= 2**53 - 1):
            raise ValueError("delete requires a positive ID and confirmation")
        record = read_record(args.bookmark) if args.command == "add" else None
        result = _run(args.db, args.command, record=record, bookmark_id=getattr(args, "id", None))
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, sqlite3.Error, RecursionError, OverflowError):
        parser.exit(1, "Bookmark command failed. Check the portable record, absolute dedicated database path, space or confirmation.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
