"""Archive-independent PMGate Flux regression tests using synthetic inventory data.

Run from the repository root: python -B -m unittest test_smoke test_flux_integrity -v
The existing archive-backed suite is intentionally not selected by that command.
"""
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import databridge

ROOT = Path(__file__).resolve().parent
OUTPUTS = ("accepted.jsonl", "quarantine.jsonl", "issues.jsonl")
FILES = (*OUTPUTS, "job-manifest.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


class FluxIntegrityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "stock.csv"
        self.profile = self.root / "profile.json"
        self.spec = json.loads((ROOT / "examples/profile.json").read_bytes())
        self.profile.write_bytes(databridge.encoded(self.spec))
        self.valid = dict(item_id="0007", warehouse="TEST", demand="5",
                          demand_time="day", lead="3", lead_time="day",
                          safety_stock="2", demand_unit="item", stock_unit="item",
                          demand_basis="representative", rounding="ceiling")
        self.invalid = dict(self.valid, item_id="0008", safety_stock="")
        self.write_rows([self.valid, self.invalid])
        self.job = self.root / "job"

    def write_rows(self, rows, delimiter=","):
        with self.source.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=self.spec["headers"],
                                    delimiter=delimiter)
            writer.writeheader()
            writer.writerows(rows)

    def run_cli(self, expected, *args):
        run = subprocess.run([sys.executable, "-B", str(ROOT / "databridge.py"),
                              *map(str, args)], capture_output=True, timeout=20)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return json.loads(run.stdout) if run.stdout else None

    def map_job(self, expected=1):
        return self.run_cli(expected, "map", self.source, self.profile, self.job)

    def replay(self, expected=1):
        return self.run_cli(expected, "verify", self.source, self.profile, self.job)

    def export(self, expected, record, destination, override=False):
        args = ["export-calcbench", self.job, record, destination]
        if override:
            args.append("--allow-quarantine")
        return self.run_cli(expected, *args)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.job.iterdir()}

    def rows(self, name):
        return [json.loads(line) for line in (self.job / name).read_bytes().splitlines()]

    def test_csv_deterministic_replay_and_source_preservation(self):
        source, profile = self.source.read_bytes(), self.profile.read_bytes()
        preview = self.run_cli(1, "preview", self.source, self.profile)
        self.assertFalse(self.job.exists())
        manifest = self.map_job()
        self.assertEqual(manifest, preview)
        self.assertEqual(manifest, self.replay())
        self.assertEqual((manifest["source_rows"], manifest["accepted_rows"],
                          manifest["quarantined_rows"]), (2, 1, 1))
        self.assertIs(manifest["execution_allowed"], False)
        self.assertEqual(manifest["source_sha256"], digest(source))
        self.assertEqual(manifest["profile_sha256"], digest(databridge.encoded(self.spec)))
        self.assertEqual(set(self.snapshot()), set(FILES))
        for name in OUTPUTS:
            self.assertEqual(digest((self.job / name).read_bytes()), manifest["outputs"][name])
        second = self.root / "second"
        self.assertEqual(self.run_cli(1, "map", self.source, self.profile, second), manifest)
        self.assertEqual(self.snapshot(), {p.name: p.read_bytes() for p in second.iterdir()})
        self.assertEqual(self.source.read_bytes(), source)
        self.assertEqual(self.profile.read_bytes(), profile)

    def test_tsv_multiline_lineage(self):
        self.spec["delimiter"] = "\t"
        self.profile.write_bytes(databridge.encoded(self.spec))
        self.write_rows([dict(self.valid, note="line one\nline two"), self.invalid], "\t")
        self.map_job()
        self.replay()
        accepted = self.rows("accepted.jsonl")[0]
        rejected = self.rows("quarantine.jsonl")[0]
        self.assertEqual(accepted["source"], {"record": 1, "line_start": 2, "line_end": 3})
        self.assertEqual(rejected["source"], {"record": 2, "line_start": 4, "line_end": 4})
        self.assertEqual(accepted["data"]["note"], {"state": "value", "value": "line one\nline two"})

    def check_tampered_output(self, name):
        self.map_job()
        path = self.job / name
        path.write_bytes(path.read_bytes() + b"\n")
        before = self.snapshot()
        self.assertEqual(self.replay(2), {"error": "REPLAY_MISMATCH:" + name})
        destination = self.root / "handoff"
        self.assertEqual(self.export(2, 1, destination, True),
                         {"error": "OUTPUT_DIGEST_MISMATCH:" + name})
        self.assertFalse(destination.exists())
        self.assertEqual(self.snapshot(), before)

    def test_modified_accepted_output(self):
        self.check_tampered_output("accepted.jsonl")

    def test_modified_quarantine_output(self):
        self.check_tampered_output("quarantine.jsonl")

    def test_modified_diagnostics_output(self):
        self.check_tampered_output("issues.jsonl")

    def test_modified_manifest_replay(self):
        manifest = self.map_job()
        manifest["execution_allowed"] = True
        (self.job / "job-manifest.json").write_bytes(databridge.encoded(manifest))
        before = self.snapshot()
        self.assertEqual(self.replay(2), {"error": "REPLAY_MISMATCH:job-manifest.json"})
        destination = self.root / "handoff"
        self.assertEqual(self.export(2, 1, destination, True), {"error": "INCOMPATIBLE_JOB"})
        self.assertFalse(destination.exists())
        self.assertEqual(self.snapshot(), before)

    def test_modified_source_replay(self):
        self.map_job()
        before = self.snapshot()
        self.write_rows([dict(self.valid, demand="6"), self.invalid])
        self.assertEqual(self.replay(2), {"error": "REPLAY_MISMATCH:job-manifest.json"})
        self.assertEqual(self.snapshot(), before)

    def test_modified_profile_replay(self):
        self.map_job()
        before = self.snapshot()
        self.spec["profile_version"] = "2"
        self.profile.write_bytes(databridge.encoded(self.spec))
        self.assertEqual(self.replay(2), {"error": "REPLAY_MISMATCH:job-manifest.json"})
        self.assertEqual(self.snapshot(), before)

    def test_duplicate_composite_keys_quarantine_all(self):
        self.write_rows([self.valid, dict(self.valid, demand="6"),
                         dict(self.valid, warehouse="OTHER")])
        manifest = self.map_job()
        self.assertEqual((manifest["accepted_rows"], manifest["quarantined_rows"]), (1, 2))
        self.assertEqual(self.rows("accepted.jsonl")[0]["data"]["warehouse"], "OTHER")
        self.assertEqual([r["source"]["record"] for r in self.rows("quarantine.jsonl")], [1, 2])
        for r in self.rows("quarantine.jsonl"):
            self.assertIsNone(r["data"])
            self.assertIn("DUPLICATE_KEY", r["issue_codes"])
        self.replay()

    def test_malformed_csv_rejected_without_output(self):
        self.source.write_bytes(b'"unterminated')
        self.assertEqual(self.run_cli(2, "map", self.source, self.profile, self.job),
                         {"error": "MALFORMED_CSV"})
        self.assertFalse(self.job.exists())

    def test_existing_destination_not_overwritten(self):
        self.map_job()
        before = self.snapshot()
        self.run_cli(2, "map", self.source, self.profile, self.job)
        self.assertEqual(self.snapshot(), before)
        destination = self.root / "handoff"
        self.export(0, 1, destination, True)
        original = {p.name: p.read_bytes() for p in destination.iterdir()}
        self.export(2, 1, destination, True)
        self.assertEqual({p.name: p.read_bytes() for p in destination.iterdir()}, original)

    def test_quarantined_record_export_rejected(self):
        self.map_job()
        destination = self.root / "handoff"
        self.assertEqual(self.export(2, 2, destination, True),
                         {"error": "ACCEPTED_RECORD_NOT_FOUND"})
        self.assertFalse(destination.exists())

    def test_inconsistent_job_metadata_rejected(self):
        manifest = self.map_job()
        path = self.job / "job-manifest.json"

        cases = (
            {"status": "complete"},
            {"accepted_rows": 2},
            {"quarantined_rows": 0},
            {"source_rows": 3},
            {"accepted_rows": True},
        )

        for changes in cases:
            for confirmation in (False, True):
                with self.subTest(
                    changes=changes, confirmation=confirmation
                ):
                    changed = dict(manifest, **changes)
                    path.write_bytes(databridge.encoded(changed))

                    destination = self.root / "inconsistent-handoff"
                    before = self.snapshot()

                    self.assertEqual(
                        self.export(2, 1, destination, confirmation),
                        {"error": "INCONSISTENT_JOB_METADATA"}
                    )
                    self.assertFalse(destination.exists())
                    self.assertEqual(self.snapshot(), before)

        path.write_bytes(databridge.encoded(manifest))
        self.replay()

    def test_complete_job_exports_without_confirmation(self):
        self.write_rows([self.valid])
        manifest = self.map_job(0)

        self.assertEqual(manifest["status"], "complete")
        self.assertEqual(manifest["quarantined_rows"], 0)

        destination = self.root / "complete-handoff"
        self.export(0, 1, destination)

        self.assertTrue((destination / "request.json").is_file())
        self.assertTrue((destination / "lineage.json").is_file())

    def test_mixed_job_requires_explicit_override(self):
        self.map_job()
        destination = self.root / "handoff"
        self.assertEqual(self.export(2, 1, destination),
                         {"error": "QUARANTINE_REQUIRES_OPT_IN"})
        self.assertFalse(destination.exists())
        self.export(0, 1, destination, True)
        self.assertEqual({p.name for p in destination.iterdir()}, {"request.json", "lineage.json"})

    def test_identifier_and_localized_value_preservation(self):
        self.spec.update(decimal_separator=",", group_separator=" ", date_format="%d/%m/%Y")
        self.profile.write_bytes(databridge.encoded(self.spec))
        self.write_rows([dict(self.valid, item_id=" 0007 ", demand=" 1 234,500 ",
                              last_count="01/12/2026", note="NULL")])
        self.map_job(0)
        data = self.rows("accepted.jsonl")[0]["data"]
        self.assertEqual(data["item_id"], "0007")
        self.assertEqual(data["demand"], "1234.5")
        self.assertEqual(data["last_count"], {"state": "value", "value": "2026-12-01"})
        self.assertEqual(data["note"], {"state": "null_marker"})
        self.replay(0)

    def test_interrupted_manifest_publication_safe_retry(self):
        argv = [str(ROOT / "databridge.py"), "map", str(self.source),
                str(self.profile), str(self.job)]
        captured = io.StringIO()
        with patch.object(sys, "argv", argv), patch("sys.stdout", captured), \
                patch.object(Path, "rename", side_effect=OSError("synthetic publication failure")):
            self.assertEqual(databridge.main(), 2)
        self.assertEqual(json.loads(captured.getvalue()), {"error": "synthetic publication failure"})
        self.assertTrue((self.job / ".job-manifest.pending").is_file())
        self.assertFalse((self.job / "job-manifest.json").exists())
        before = self.snapshot()
        self.replay(2)
        self.run_cli(2, "map", self.source, self.profile, self.job)
        self.assertEqual(self.snapshot(), before)
        fresh = self.root / "fresh"
        self.run_cli(1, "map", self.source, self.profile, fresh)
        self.run_cli(1, "verify", self.source, self.profile, fresh)

    def test_handoff_request_and_lineage_integrity(self):
        manifest = self.map_job()
        destination = self.root / "handoff"
        self.export(0, 1, destination, True)
        request_bytes = (destination / "request.json").read_bytes()
        request = json.loads(request_bytes)
        lineage = json.loads((destination / "lineage.json").read_bytes())
        self.assertEqual(request, {"schema_version": "0.2.0",
                                   "method": "inventory.reorder-point.simple",
                                   "method_version": "1.0.0-draft",
                                   "inputs": {"item_scope": "0007/TEST", "demand": "5",
                                              "demand_time": "day", "lead": "3", "lead_time": "day",
                                              "safety_stock": "2", "demand_unit": "item",
                                              "stock_unit": "item", "demand_basis": "representative",
                                              "rounding": "ceiling"}})
        self.assertEqual(lineage["request_sha256"], digest(request_bytes))
        self.assertEqual(lineage["job_manifest_sha256"], digest((self.job / "job-manifest.json").read_bytes()))
        self.assertEqual(lineage["source_sha256"], manifest["source_sha256"])
        self.assertEqual(lineage["profile_sha256"], manifest["profile_sha256"])
        self.assertEqual(lineage["target_contract_sha256"], manifest["target_sha256"])
        row = self.rows("accepted.jsonl")[0]
        self.assertEqual(lineage["source_location"], row["source"])
        self.assertEqual(lineage["row_id"], row["row_id"])
        self.assertEqual(row["row_id"], digest(databridge.encoded([manifest["source_sha256"], 1])))
        self.assertEqual(lineage["field_mapping"]["item_scope"], ["item_id", "warehouse"])
        self.assertIs(lineage["execution_allowed"], False)


if __name__ == "__main__":
    unittest.main()
