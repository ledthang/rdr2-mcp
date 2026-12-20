"""Compare two explicitly selected historical telemetry records, offline."""
import argparse
import json
from pathlib import Path


_MAX_RECORD = 256 * 1024


def _int(value, minimum=0, maximum=2**53-1):
    return value if type(value) is int and minimum <= value <= maximum else None


def _snapshot(row):
    if (not isinstance(row, dict) or type(row.get("format_version")) is not int
            or row["format_version"] != 1 or row.get("historical") is not True
            or row.get("kind") != "telemetry"):
        raise ValueError("not a historical telemetry record")
    envelope = row.get("payload")
    if not isinstance(envelope, dict) or type(envelope.get("schema_version")) is not int or envelope["schema_version"] != 2:
        raise ValueError("unsupported telemetry envelope")
    producer = envelope.get("producer_id")
    sequence = _int(envelope.get("sequence"), 1)
    captured = _int(envelope.get("captured_at_unix_ms"), 1)
    telemetry = envelope.get("telemetry")
    if (not isinstance(producer, str) or not 1 <= len(producer) <= 128 or sequence is None
            or captured is None or not isinstance(telemetry, dict)):
        raise ValueError("invalid telemetry envelope")
    player = telemetry.get("player")
    return producer, sequence, captured, player if isinstance(player, dict) else {}


def summarize(before, after, *, include_warnings=False):
    older, newer = _snapshot(before), _snapshot(after)
    if older[0] != newer[0] or older[1] >= newer[1] or older[2] > newer[2]:
        raise ValueError("records are not ordered samples from the same producer")
    old_player, new_player = older[3], newer[3]

    def delta(field, maximum):
        previous = _int(old_player.get(field), 0, maximum)
        current = _int(new_player.get(field), 0, maximum)
        return {"before": previous, "after": current,
                "delta": None if previous is None or current is None else current - previous}

    fields = {"cash_cents": delta("cash_cents", 2**31-1),
              "bounty_raw": delta("bounty_raw", 2**31-1)}
    for name in ("health_core", "stamina_core", "dead_eye_core"):
        fields[name] = delta(name, 100)
    warnings = []
    if include_warnings:
        for name in ("health_core", "stamina_core", "dead_eye_core"):
            current = fields[name]["after"]
            # These legacy values may use zero on an unsupported read; don't
            # emit a critical warning based on that ambiguous sentinel.
            if current is not None and 0 < current <= 25:
                warnings.append({"kind": "low_observed_core", "field": name, "value": current})
        change = fields["bounty_raw"]["delta"]
        if change is not None and change > 0:
            warnings.append({"kind": "bounty_raw_increased", "delta_raw": change})
    return {"historical": True, "elapsed_ms": newer[2] - older[2],
            "sequence_span": [older[1], newer[1]], "net_changes": fields,
            "warnings_requested": include_warnings, "warnings": warnings,
            "cargo_state": "unavailable"}


def _read_record(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(_MAX_RECORD + 1)
    if len(raw) > _MAX_RECORD:
        raise ValueError("record exceeds bound")
    return json.loads(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--warnings", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = summarize(_read_record(args.before), _read_record(args.after),
                           include_warnings=args.warnings)
    except (OSError, ValueError, RecursionError):
        parser.exit(1, "Unable to summarize: use two ordered telemetry replay records from the same producer.\n")
    print(json.dumps(result, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
