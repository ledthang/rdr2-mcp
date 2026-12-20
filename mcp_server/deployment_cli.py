"""Read-only package verification and historical capture observations."""
import argparse
import hashlib
import hmac
import json
import re
import stat
from pathlib import Path
from statistics import median
import sys
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

ARCHIVE = "rdr2-mcp-windows-x64.zip"
ASI = "RDR2_MCP_Bridge.asi"
SERVER = "mcp_server/server.py"
REQUIRED = {ASI, SERVER, "mcp_server/requirements.txt", "README.md", "LICENSE", "docs/RUNBOOK.md",
            "docs/RDR2-HASHDATABASE-LICENSE.txt"}
MAX_PACKAGE = 64 * 1024 * 1024
MAX_ROWS = 2000
MAX_LINE = 128 * 1024
MAX_EXPORT = 32 * 1024 * 1024
MAX_SAFE_INTEGER = 2**53 - 1
MANIFEST = re.compile(rb"([a-fA-F0-9]{64})  rdr2-mcp-windows-x64\.zip\r?\n?")
MEMBER = re.compile(r"mcp_server/[a-zA-Z0-9_]+\.py")
PRODUCER = re.compile(r"[0-9]{1,10}-[0-9]{1,20}")


class DiagnosticError(ValueError):
    """Expected, path-free validation error."""


def bounded_digest(stream, limit, *, expected_size=None):
    total = 0
    digest = hashlib.sha256()
    while chunk := stream.read(min(65536, limit - total + 1)):
        total += len(chunk)
        if total > limit:
            raise DiagnosticError("File exceeds the accepted byte limit.")
        digest.update(chunk)
    if expected_size is not None and total != expected_size:
        raise DiagnosticError("Archive entry size does not match its declared size.")
    return digest.hexdigest()


def package_report(archive, checksum, *, installed_asi=None, installed_server=None):
    """Match the expected CI artifact manifest; never extract or execute files."""
    with Path(checksum).open("rb") as source:
        match = MANIFEST.fullmatch(source.read(256))
    if not match:
        raise DiagnosticError("Expected the inner package SHA256SUMS.txt from CI.")
    expected = match[1].decode("ascii").lower()
    with Path(archive).open("rb") as source:
        actual = bounded_digest(source, MAX_PACKAGE)
        if not hmac.compare_digest(actual, expected):
            raise DiagnosticError("The inner ZIP does not match the supplied SHA256SUMS.txt.")
        source.seek(0)
        with ZipFile(source) as bundle:
            entries = bundle.infolist()
            if not 0 < len(entries) <= 128:
                raise DiagnosticError("Unexpected package entry count.")
            names = set()
            total = 0
            digests = {}
            for entry in entries:
                name = entry.filename
                key = name.casefold()
                if (key in names or entry.is_dir() or entry.flag_bits & 1 or
                        stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)
                        or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or not (name in REQUIRED or MEMBER.fullmatch(name)
                                or name in ("mcp_server/locations.json", "mcp_server/data/satchels.v1.json",
                                            "mcp_server/data/horses.v1.json"))):
                    raise DiagnosticError("Unexpected, duplicate, or unsafe package entry.")
                names.add(key)
                total += entry.file_size
                if total > MAX_PACKAGE:
                    raise DiagnosticError("Package entries exceed the accepted byte limit.")
                with bundle.open(entry) as member:
                    digests[name] = bounded_digest(member, entry.file_size, expected_size=entry.file_size)
            if not REQUIRED.issubset(digests):
                raise DiagnosticError("Required Windows package files are missing.")
    compared = {}
    for name, path in ((ASI, installed_asi), (SERVER, installed_server)):
        if path is None:
            continue
        with Path(path).open("rb") as installed:
            compared[name] = hmac.compare_digest(bounded_digest(installed, MAX_PACKAGE), digests[name])
    return {"archive": ARCHIVE, "checksum_matches_supplied_manifest": True,
            "archive_sha256": actual, "verified_members": len(digests),
            "installed_matches": compared,
            "scope": "Checks supplied manifest consistency and selected files, not publisher authenticity or running code."}


def _good_number(value):
    return type(value) is int and 0 < value <= MAX_SAFE_INTEGER


def capture_report(export):
    """Measure sample ages/observed intervals; no claim about FPS, RTT or dropped frames."""
    count, total, invalid, clock_inversions, nonmonotonic = 0, 0, 0, 0, 0
    ages, intervals, producers = [], [], {}
    with Path(export).open("rb") as source:
        while raw := source.readline(MAX_LINE + 1):
            total += len(raw)
            count += 1
            if len(raw) > MAX_LINE or total > MAX_EXPORT or count > MAX_ROWS:
                raise DiagnosticError("Historical export exceeds the accepted bounds.")
            try:
                row = json.loads(raw)
            except (ValueError, RecursionError):
                invalid += 1
                continue
            if (not isinstance(row, dict) or row.get("historical") is not True or type(row.get("format_version")) is not int
                    or row["format_version"] != 1):
                invalid += 1
                continue
            if row.get("kind") == "diagnostic":
                continue
            payload = row.get("payload")
            if row.get("kind") != "telemetry" or not isinstance(payload, dict):
                invalid += 1
                continue
            producer = payload.get("producer_id")
            sequence, captured = payload.get("sequence"), payload.get("captured_at_unix_ms")
            recorded = row.get("recorded_at_unix_ms")
            if (not isinstance(producer, str) or not PRODUCER.fullmatch(producer)
                    or not all(_good_number(x) for x in (sequence, captured, recorded))):
                invalid += 1
                continue
            prior = producers.get(producer)
            if prior is not None:
                old_sequence, old_captured = prior
                if sequence <= old_sequence or captured < old_captured:
                    nonmonotonic += 1
                    continue
                intervals.append(captured - old_captured)
            producers[producer] = (sequence, captured)
            if recorded >= captured:
                ages.append(recorded - captured)
            else:
                clock_inversions += 1
    def stats(values):
        return {"count": len(values), "median_ms": median(values) if values else None,
                "max_ms": max(values) if values else None}
    return {"historical": True, "producers": len(producers), "invalid_rows": invalid,
            "nonmonotonic_rows": nonmonotonic, "clock_inversions": clock_inversions,
            "sample_age_at_record": stats(ages), "observed_capture_interval": stats(intervals),
            "scope": "On-demand records only; these are observed intervals and ages, not FPS, RTT, or frame-loss measurements."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-package")
    verify.add_argument("archive")
    verify.add_argument("checksum")
    verify.add_argument("--installed-asi")
    verify.add_argument("--installed-server")
    performance = commands.add_parser("capture-metrics")
    performance.add_argument("jsonl")
    args = parser.parse_args(argv)
    try:
        result = (package_report(args.archive, args.checksum, installed_asi=args.installed_asi,
                                 installed_server=args.installed_server)
                  if args.command == "verify-package" else capture_report(args.jsonl))
    except DiagnosticError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, RuntimeError, BadZipFile, NotImplementedError, ValueError):
        print("Unable to read the selected package or historical export.", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, allow_nan=False))
    return 1 if not all(result.get("installed_matches", {}).values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
