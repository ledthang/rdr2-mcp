"""Validate and track the lifecycle of authenticated local snapshot envelopes."""

import copy
import re
import time

VERSION = 2
POLL_INTERVAL = 0.25
STALE_SECONDS = 2.0
MAX_FUTURE_MS = 1000
MAX_SAFE_INTEGER = 2**53 - 1


class TelemetryReader:
    def __init__(self, fetch, *, monotonic=time.monotonic, unix_ms=None):
        self._fetch = fetch
        self._monotonic = monotonic
        self._unix_ms = unix_ms or (lambda: time.time_ns() // 1_000_000)
        self._next_poll = 0.0
        self._snapshot = None
        self._last_seen = None
        self._first_seen_at = 0.0
        self._state = "disconnected"
        self._reconnected = False

    def disconnected(self):
        self._next_poll = 0.0
        self._invalidate("disconnected")
        return self._view()

    def _invalidate(self, state):
        self._snapshot = None
        self._state = state
        self._reconnected = False

    def _accept(self, box, now):
        if box is None:
            self._invalidate("disconnected")
            return
        if not isinstance(box, dict):
            self._invalidate("invalid")
            return
        if type(box.get("schema_version")) is not int or box["schema_version"] != VERSION:
            self._invalidate("incompatible")
            return
        producer, seq, captured = (box.get(key) for key in
                                   ("producer_id", "sequence", "captured_at_unix_ms"))
        data = box.get("telemetry")
        if (not isinstance(producer, str) or not re.fullmatch(r"[0-9]{1,10}-[0-9]{1,20}", producer)
                or type(seq) is not int or not 0 <= seq <= MAX_SAFE_INTEGER
                or type(captured) is not int or not 0 <= captured <= MAX_SAFE_INTEGER):
            self._invalidate("invalid")
            return
        if seq == 0 and captured == 0 and data is None:
            self._invalidate("starting")
            return
        if seq == 0 or captured == 0 or (data is not None and not isinstance(data, dict)):
            self._invalidate("invalid")
            return
        age_ms = self._unix_ms() - captured
        if age_ms < -MAX_FUTURE_MS:
            self._invalidate("invalid")
            return
        if age_ms >= STALE_SECONDS * 1000:
            self._invalidate("stale")
            return
        last = self._last_seen
        same_producer = last is not None and last[0] == producer
        if same_producer and (seq < last[1] or (seq == last[1] and captured != last[2])):
            self._invalidate("invalid")
            return
        if data is None:
            self._last_seen = (producer, seq, captured)
            self._invalidate("unverified_mode")
            return
        same_snapshot = same_producer and seq == last[1]
        if same_snapshot:
            if self._state != "connected" or now - self._first_seen_at >= STALE_SECONDS:
                self._invalidate("stale")
            # The same sequence must not replace previously accepted payload.
            return
        self._reconnected = last is not None and (not same_producer or self._state != "connected")
        self._last_seen = (producer, seq, captured)
        self._first_seen_at = now
        self._snapshot = copy.deepcopy(box)
        self._state = "connected"

    def _view(self):
        health = {"state": self._state, "schema_version": VERSION,
                  "reconnected": self._reconnected}
        if self._snapshot is None:
            return health, None
        version = self._snapshot.get("asi_api_version")
        if isinstance(version, str) and re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}", version):
            health["asi_api_version"] = version
        captured = self._snapshot["captured_at_unix_ms"]
        health.update(
            producer_id=self._snapshot["producer_id"],
            sequence=self._snapshot["sequence"], captured_at_unix_ms=captured,
            age_ms=max(0, self._unix_ms() - captured),
        )
        return health, copy.deepcopy(self._snapshot["telemetry"])

    def read(self):
        now = self._monotonic()
        if now >= self._next_poll:
            box = self._fetch()
            now = self._monotonic()
            self._next_poll = now + POLL_INTERVAL
            self._accept(box, now)
        if self._snapshot is not None:
            age_ms = self._unix_ms() - self._snapshot["captured_at_unix_ms"]
            if age_ms < -MAX_FUTURE_MS:
                self._invalidate("invalid")
            elif age_ms >= STALE_SECONDS * 1000 or now - self._first_seen_at >= STALE_SECONDS:
                self._invalidate("stale")
        return self._view()
