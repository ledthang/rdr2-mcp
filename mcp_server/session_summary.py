"""Compare two explicitly selected historical telemetry records, offline."""
import argparse
import json
from pathlib import Path
import re


_MAX_RECORD = 256 * 1024
_HASH = re.compile(r"0x[0-9A-Fa-f]{8}")
_SLOTS = (5, 6, 7)
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,47}")
_PRODUCER = re.compile(r"[0-9]{1,10}-[0-9]{1,20}")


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
    return producer, sequence, captured, player if isinstance(player, dict) else {}, _cargo(telemetry)


def _cargo(telemetry):
    horse = telemetry.get("horse")
    if not isinstance(horse, dict) or horse.get("active") is not True:
        return None
    cargo = horse.get("cargo", telemetry.get("horse_cargo"))
    if (not isinstance(cargo, dict) or cargo.get("state") != "partial"
            or cargo.get("coverage") != "attachments_only"):
        return None
    slots = cargo.get("slots")
    if not isinstance(slots, list) or len(slots) > len(_SLOTS):
        return None
    seen = set()
    observed = {}
    for slot in slots:
        if not isinstance(slot, dict):
            return None
        number = slot.get("slot")
        if type(number) is not int or number not in _SLOTS or number in seen:
            return None
        seen.add(number)
        if slot.get("state") != "observed":
            continue
        model, carry = slot.get("model_hash"), slot.get("carry_config_hash")
        if (not isinstance(model, str) or not _HASH.fullmatch(model) or int(model, 16) == 0
                or not isinstance(carry, str) or not _HASH.fullmatch(carry)):
            continue
        quality = slot.get("skinning_quality")
        observed[number] = {"model_hash": model.lower(), "carry_config_hash": carry.lower(),
                            "skinning_quality": quality if quality in ("low", "medium", "high") else None}
    return observed


def _compare_cargo(before, after):
    if before is None and after is None:
        return "unavailable", []
    changes = []
    for slot in _SLOTS:
        prior = before.get(slot) if before else None
        current = after.get(slot) if after else None
        if prior == current:
            continue
        if prior is not None and current is not None:
            state = "observation_changed"
        elif prior is not None:
            state = "not_observed_after"
        else:
            state = "new_observation"
        changes.append({"slot": slot, "state": state, "before": prior, "after": current})
    return "partial", changes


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
    cargo_state, cargo_changes = _compare_cargo(older[4], newer[4])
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
        for slot in cargo_changes:
            if slot["state"] == "not_observed_after":
                warnings.append({"kind": "cargo_observation_missing", "slot": slot["slot"],
                                 "note": "Not observed in the newer sample; does not establish item loss."})
    def label(row):
        meta = row.get("checkpoint")
        value = meta.get("label") if isinstance(meta, dict) else None
        return value if isinstance(value, str) and _LABEL.fullmatch(value) else None

    return {"historical": True, "elapsed_ms": newer[2] - older[2],
            "checkpoint_labels": {"before": label(before), "after": label(after)},
            "sequence_span": [older[1], newer[1]], "net_changes": fields,
            "warnings_requested": include_warnings, "warnings": warnings,
            "cargo_state": cargo_state, "cargo_observation_changes": cargo_changes,
            "cargo_coverage": ("Absent data does not imply empty slots or item loss; "
                               "the selected horse may differ between samples.")}


def build_checkpoint(row, label):
    """Portable summary-only copy of one explicitly selected recorded sample."""
    if not isinstance(label, str) or not _LABEL.fullmatch(label):
        raise ValueError("invalid checkpoint label")
    producer, sequence, captured, player, cargo = _snapshot(row)
    if not _PRODUCER.fullmatch(producer):
        raise ValueError("invalid checkpoint producer")
    summary = {}
    for field, maximum in (("cash_cents", 2**31-1), ("bounty_raw", 2**31-1),
                           ("health_core", 100), ("stamina_core", 100), ("dead_eye_core", 100)):
        value = _int(player.get(field), 0, maximum)
        if value is not None:
            summary[field] = value
    telemetry = {"player": summary}
    if cargo is not None:
        telemetry["horse"] = {"active": True, "cargo": {"state": "partial",
            "coverage": "attachments_only",
            "slots": [{"slot": slot, "state": "observed", **item} for slot, item in sorted(cargo.items())]}}
    return {"format_version": 1, "historical": True, "kind": "telemetry",
            "checkpoint": {"format_version": 1, "label": label, "coverage": "summary_only"},
            "payload": {"schema_version": 2, "producer_id": producer, "sequence": sequence,
                        "captured_at_unix_ms": captured, "telemetry": telemetry}}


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
