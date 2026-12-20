"""Opt-in local historical snapshots. Never a source of live telemetry."""

import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import time
from contextlib import closing

SCHEMA_VERSION = 1
APPLICATION_ID = 0x52445232  # "RDR2"
FORMAT_VERSION = 1
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_ROWS = 2000
MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000
MAX_DEPTH = 32
MAX_SAFE_INTEGER = 2**53 - 1
REDACTED = "[redacted]"
LOGGER = logging.getLogger("rdr2-mcp")
TOKEN_PATTERN = re.compile(r"(?i)\bbearer\s+[^\s,;]+|(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
SENSITIVE_PARTS = ("authorization", "token", "password", "passwd", "secret",
                   "credential", "apikey", "cookie", "sessionid")


def _unix_ms() -> int:
    return time.time_ns() // 1_000_000


def _known_secrets() -> tuple[str, ...]:
    return tuple(value for key, value in os.environ.items()
                 if key.startswith("RDR2_") and "TOKEN" in key and value)


def _redact_text(value: str, secrets: tuple[str, ...]) -> str:
    for secret in secrets:
        value = value.replace(secret, REDACTED)
    return TOKEN_PATTERN.sub(REDACTED, value)


def _redact(value, secrets, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("Snapshot nesting limit exceeded")
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("Snapshot object keys must be strings")
            normalized = re.sub(r"[^a-z0-9]", "", key.lower())
            safe_key = _redact_text(key, secrets)
            result[safe_key] = (REDACTED if any(part in normalized for part in SENSITIVE_PARTS)
                                or safe_key != key else _redact(item, secrets, depth + 1))
        return result
    if isinstance(value, list):
        return [_redact(item, secrets, depth + 1) for item in value]
    if isinstance(value, str):
        return _redact_text(value, secrets)
    if value is None or type(value) in (int, float, bool):
        return value
    raise ValueError("Snapshot must contain only JSON values")


def _sanitize(payload: dict) -> str:
    """Return size-limited, finite canonical JSON; sanitize before any SQL write."""
    if not isinstance(payload, dict):
        raise ValueError("Snapshot must be a JSON object")
    try:
        encoded = json.dumps(payload, allow_nan=False, ensure_ascii=True, separators=(",", ":"))
        if len(encoded) > MAX_PAYLOAD_BYTES:
            raise ValueError("Snapshot size limit exceeded")
        raw = json.dumps(_redact(payload, _known_secrets()), allow_nan=False, ensure_ascii=True,
                         separators=(",", ":"), sort_keys=True)
    except (RecursionError, OverflowError, TypeError, UnicodeError) as exc:
        raise ValueError("Invalid snapshot JSON") from exc
    if len(raw) > MAX_PAYLOAD_BYTES:
        raise ValueError("Redacted snapshot size limit exceeded")
    return raw


def sqlite_features() -> dict:
    """Probe optional SQLite features; no extension loading or runtime dependency."""
    result = {}
    with closing(sqlite3.connect(":memory:")) as conn:
        for name, statement in (
            ("fts5", "CREATE VIRTUAL TABLE temp.probe_fts USING fts5(text)"),
            ("rtree", "CREATE VIRTUAL TABLE temp.probe_rt USING rtree(id,x1,x2,y1,y2)"),
        ):
            try:
                conn.execute(statement)
            except sqlite3.OperationalError:
                result[name] = False
            else:
                result[name] = True
    return result


class SnapshotStore:
    """Bounded SQLite storage for historical telemetry and explicitly imported fixtures."""

    def __init__(self, path, *, max_rows=MAX_ROWS, max_age_ms=MAX_AGE_MS, clock_ms=_unix_ms):
        if type(max_rows) is not int or not 1 <= max_rows <= MAX_ROWS:
            raise ValueError("max_rows must be within the configured hard bound")
        if type(max_age_ms) is not int or not 1 <= max_age_ms <= MAX_AGE_MS:
            raise ValueError("max_age_ms must be within the configured hard bound")
        self.path = Path(path).resolve()
        self.max_rows = max_rows
        self.max_age_ms = max_age_ms
        self.clock_ms = clock_ms

    def _open(self, *, read_only=False):
        if not read_only:
            # Explicit parent directory; do not create an arbitrary directory tree.
            # On Windows the selected directory's inherited ACL applies.
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        mode = "ro" if read_only else "rw"
        conn = sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True,
                               timeout=0.1, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            if not read_only:
                conn.execute("PRAGMA secure_delete=ON")
                conn.execute("BEGIN IMMEDIATE")
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    # Refuse to initialize an unrelated unversioned SQLite database.
                    if (conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
                            or conn.execute("PRAGMA application_id").fetchone()[0] != 0):
                        raise ValueError("Existing database is not a snapshot store")
                    conn.execute("""CREATE TABLE snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        recorded_at_unix_ms INTEGER NOT NULL,
                        kind TEXT NOT NULL CHECK(kind IN ('telemetry','diagnostic')),
                        record_key TEXT NOT NULL UNIQUE,
                        payload_json TEXT NOT NULL
                    )""")
                    conn.execute("CREATE INDEX snapshots_recorded_at ON snapshots(recorded_at_unix_ms)")
                    conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    conn.execute("PRAGMA user_version=1")
                elif version != SCHEMA_VERSION:
                    raise ValueError("Unsupported snapshot database schema")
                self._verify_schema(conn)
                conn.commit()
            else:
                if conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                    raise ValueError("Unsupported snapshot database schema")
                self._verify_schema(conn)
        except BaseException:
            conn.close()
            raise
        return conn

    @staticmethod
    def _verify_schema(conn):
        row = conn.execute("SELECT type FROM sqlite_master WHERE name='snapshots'").fetchone()
        if (row is None or row[0] != "table"
                or conn.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID):
            raise ValueError("Not a snapshot store")

    def _prune(self, conn, now):
        conn.execute("DELETE FROM snapshots WHERE recorded_at_unix_ms <= ?", (now - self.max_age_ms,))
        conn.execute("""DELETE FROM snapshots WHERE id IN
                        (SELECT id FROM snapshots ORDER BY id DESC LIMIT -1 OFFSET ?)""",
                     (self.max_rows,))

    def prune(self):
        with closing(self._open()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._prune(conn, self.clock_ms())
            conn.commit()

    def _record(self, kind, key, payload, *, receipt=False):
        raw = _sanitize(payload)
        now = self.clock_ms()
        with closing(self._open()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            if receipt:
                old = conn.execute("""SELECT id, payload_json FROM snapshots
                    WHERE record_key = ? AND kind = ? AND recorded_at_unix_ms > ?""",
                    (key, kind, now - self.max_age_ms)).fetchone()
                if old is not None:
                    data = json.loads(old["payload_json"])
                    if not isinstance(data, dict) or any(data.get(k) != payload[k] for k in
                            ("producer_id", "sequence", "captured_at_unix_ms", "schema_version")):
                        raise ValueError("Stored sample metadata differs")
                    conn.commit()
                    return False, old["id"]
            self._prune(conn, now)
            cursor = conn.execute("""INSERT OR IGNORE INTO snapshots
                (recorded_at_unix_ms, kind, record_key, payload_json) VALUES (?, ?, ?, ?)""",
                                  (now, kind, key, raw))
            inserted = cursor.rowcount == 1
            row_id = cursor.lastrowid if inserted else None
            self._prune(conn, now)
            if receipt and (row_id is None or conn.execute(
                    "SELECT 1 FROM snapshots WHERE id = ?", (row_id,)).fetchone() is None):
                raise ValueError("No retained checkpoint")
            conn.commit()
        return (True, row_id) if receipt else inserted

    def record_telemetry(self, health: dict, telemetry: dict, *, receipt=False):
        """Record an accepted snapshot, after the bridge's current PID check."""
        producer = health.get("producer_id")
        sequence = health.get("sequence")
        captured_at = health.get("captured_at_unix_ms")
        schema = health.get("schema_version")
        if (health.get("state") != "connected" or not isinstance(producer, str)
                or re.fullmatch(r"[0-9]{1,10}-[0-9]{1,20}", producer) is None
                or type(sequence) is not int or not 0 < sequence <= MAX_SAFE_INTEGER
                or type(captured_at) is not int or not 0 < captured_at <= MAX_SAFE_INTEGER
                or type(schema) is not int or not 0 < schema <= MAX_SAFE_INTEGER
                or not isinstance(telemetry, dict)):
            return False
        payload = {"schema_version": schema, "producer_id": producer, "sequence": sequence,
                   "captured_at_unix_ms": captured_at, "telemetry": telemetry}
        return self._record("telemetry", f"telemetry:{producer}:{sequence}", payload, receipt=receipt)

    def record_fixture(self, fixture: dict) -> bool:
        """Import an explicitly selected diagnostic JSON object; never mark it live."""
        raw = _sanitize(fixture)
        digest = hashlib.sha256(raw.encode("ascii")).hexdigest()
        return self._record("diagnostic", f"diagnostic:{digest}", json.loads(raw))

    @staticmethod
    def _view(row):
        return {"format_version": FORMAT_VERSION, "historical": True,
                "id": row["id"], "kind": row["kind"],
                "recorded_at_unix_ms": row["recorded_at_unix_ms"],
                "payload": json.loads(row["payload_json"])}

    def records(self, kind=None):
        if kind not in (None, "telemetry", "diagnostic"):
            raise ValueError("Unknown snapshot kind")
        with closing(self._open(read_only=True)) as conn:
            rows = conn.execute("""SELECT * FROM snapshots WHERE recorded_at_unix_ms > ?
                AND (? IS NULL OR kind = ?) ORDER BY id DESC LIMIT ?""",
                (self.clock_ms() - self.max_age_ms, kind, kind, self.max_rows)).fetchall()
            return [self._view(row) for row in reversed(rows)]

    def replay(self, snapshot_id: int):
        with closing(self._open(read_only=True)) as conn:
            row = conn.execute("""SELECT * FROM snapshots WHERE id = ?
                AND recorded_at_unix_ms > ?""",
                (snapshot_id, self.clock_ms() - self.max_age_ms)).fetchone()
            if row is None:
                raise ValueError("Snapshot unavailable or expired")
            return self._view(row)

    def diff(self, before_id: int, after_id: int):
        before, after = self.replay(before_id), self.replay(after_id)
        if before["kind"] != after["kind"]:
            raise ValueError("Cannot compare unlike snapshot kinds")
        changes = []

        def walk(left, right, path):
            if isinstance(left, dict) and isinstance(right, dict):
                for key in sorted(left.keys() | right.keys()):
                    pointer = path + "/" + key.replace("~", "~0").replace("/", "~1")
                    if key not in left:
                        changes.append({"op": "add", "path": pointer, "after": right[key]})
                    elif key not in right:
                        changes.append({"op": "remove", "path": pointer, "before": left[key]})
                    else:
                        walk(left[key], right[key], pointer)
            elif json.dumps(left, sort_keys=True) != json.dumps(right, sort_keys=True):
                changes.append({"op": "replace", "path": path, "before": left, "after": right})

        walk(before["payload"], after["payload"], "")
        return {"format_version": FORMAT_VERSION, "historical": True, "before_id": before_id,
                "after_id": after_id, "changes": changes}


class SnapshotRecorder:
    """Best-effort live hook, disabled by default; no DB failure can affect telemetry."""

    def __init__(self, store=None):
        self.store = store
        self._last = None
        self._warned = False
        self._retry_after = 0.0

    @classmethod
    def from_env(cls):
        if os.environ.get("RDR2_RECORD_SNAPSHOTS") != "1":
            return cls()
        path = os.environ.get("RDR2_SNAPSHOT_DB")
        if not path or not Path(path).is_absolute():
            LOGGER.warning("Snapshot recording disabled: configure an absolute database path")
            return cls()
        try:
            return cls(SnapshotStore(path))
        except (OSError, ValueError, RuntimeError):
            LOGGER.warning("Snapshot recording disabled: invalid local database path")
            return cls()

    def capture_checkpoint(self, health, telemetry):
        if self.store is None:
            return {"state": "checkpoint_unavailable"}
        age = health.get("age_ms")
        if health.get("state") != "connected" or type(age) is not int or not 0 <= age < 2000:
            return {"state": "fresh_story_snapshot_required"}
        try:
            saved = self.store.record_telemetry(health, telemetry, receipt=True)
        except (OSError, ValueError, sqlite3.Error, OverflowError, RecursionError):
            return {"state": "checkpoint_unavailable"}
        if not saved:
            return {"state": "checkpoint_unavailable"}
        inserted, snapshot_id = saved
        self._last = (health.get("producer_id"), health.get("sequence"))
        return {"state": "checkpoint_recorded" if inserted else "checkpoint_already_recorded",
                "snapshot_id": snapshot_id, "historical": True}

    def observe(self, health, telemetry):
        if self.store is None or time.monotonic() < self._retry_after:
            return
        key = (health.get("producer_id"), health.get("sequence"))
        if key == self._last:
            return
        try:
            if self.store.record_telemetry(health, telemetry):
                self._last = key
            self._warned = False
        except (OSError, ValueError, sqlite3.Error, OverflowError):
            self._retry_after = time.monotonic() + 30
            if not self._warned:
                # Never log the payload, token or configured path.
                LOGGER.warning("Snapshot recording failed; live telemetry remains available")
                self._warned = True
