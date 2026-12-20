import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import warnings
from zipfile import ZipFile

from scripts.package_windows import package

from mcp_server.deployment_cli import ARCHIVE, ASI, REQUIRED, DiagnosticError, capture_report, package_report


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.archive = self.root / ARCHIVE
        self.checksum = self.root / "SHA256SUMS.txt"

    def package(self, *extra):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with ZipFile(self.archive, "w") as bundle:
                for path in sorted(REQUIRED) + list(extra):
                    bundle.writestr(path, path)
        value = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.checksum.write_text(f"{value}  {ARCHIVE}\n", encoding="ascii")

    def test_checks_package_and_selected_installed_bytes(self):
        self.package()
        installed = self.root / ASI
        installed.write_text(ASI)
        report = package_report(self.archive, self.checksum, installed_asi=installed)
        self.assertEqual(report["verified_members"], len(REQUIRED))
        self.assertTrue(report["installed_matches"][ASI])
        installed.write_text("different")
        report = package_report(self.archive, self.checksum, installed_asi=installed)
        self.assertFalse(report["installed_matches"][ASI])
        self.assertNotIn(str(self.root), json.dumps(report))

    def test_real_packager_output_and_attribution(self):
        source = Path(__file__).resolve().parents[1]
        dummy_asi = self.root / ASI
        dummy_asi.write_bytes(b"not executable; verification fixture")
        archive = package(source, dummy_asi, self.root / "real-package")
        report = package_report(archive, archive.parent / "SHA256SUMS.txt",
                                installed_asi=dummy_asi,
                                installed_server=source / "mcp_server" / "server.py")
        self.assertEqual(report["installed_matches"], {ASI: True, "mcp_server/server.py": True})
        with ZipFile(archive) as bundle:
            name = "docs/RDR2-HASHDATABASE-LICENSE.txt"
            self.assertEqual(bundle.read(name), (source / name).read_bytes())
            dataset = "mcp_server/data/horses.v1.json"
            self.assertEqual(bundle.read(dataset), (source / dataset).read_bytes())

    def test_rejects_hash_mismatch_duplicate_and_path_escape(self):
        self.package()
        with self.archive.open("ab") as stream:
            stream.write(b"unexpected")
        with self.assertRaisesRegex(DiagnosticError, "does not match"):
            package_report(self.archive, self.checksum)
        for name in ("../escape", "mcp_server/Server.py", "mcp_server/history.sqlite3"):
            with self.subTest(name=name):
                self.package(name)
                with self.assertRaisesRegex(DiagnosticError, "unsafe"):
                    package_report(self.archive, self.checksum)

    def test_capture_metrics_on_demand_groups_and_bad_clock(self):
        def row(producer, sequence, captured, recorded):
            return {"format_version": 1, "historical": True, "kind": "telemetry",
                    "recorded_at_unix_ms": recorded, "payload": {
                        "producer_id": producer, "sequence": sequence, "captured_at_unix_ms": captured}}
        data = [
            row("1-11", 1, 1000, 1030),
            row("1-11", 3, 1250, 1300),
            row("2-21", 1, 1450, 1449),
            row("1-11", 2, 1490, 1590),
            row("2-21", 2, 1500, 1550),
            {"kind": "ignored"},
            {"format_version": 1, "historical": True, "kind": "diagnostic"},
        ]
        export = self.root / "capture.jsonl"
        export.write_text("\n".join(map(json.dumps, data)))
        metric = capture_report(export)
        self.assertEqual(metric["producers"], 2)
        self.assertEqual(metric["clock_inversions"], 1)
        self.assertEqual(metric["nonmonotonic_rows"], 1)
        self.assertEqual(metric["invalid_rows"], 1)
        self.assertEqual(metric["sample_age_at_record"], {"count": 3, "median_ms": 50, "max_ms": 50})
        self.assertEqual(metric["observed_capture_interval"], {"count": 2, "median_ms": 150, "max_ms": 250})
        export.write_bytes(b"x" * (128 * 1024 + 1))
        with self.assertRaisesRegex(DiagnosticError, "bounds"):
            capture_report(export)
