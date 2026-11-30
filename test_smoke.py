"""Exercise the CLI with a small, generated inventory input."""

import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import databridge


class SmokeTests(unittest.TestCase):
    def test_map_verify_and_export_without_archive(self):
        fields = list(databridge.FIELDS)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            profile = root / "profile.json"
            profile.write_bytes(databridge.encoded({
                "format_version": "0.2.0", "profile_id": "local-smoke", "profile_version": "1",
                "delimiter": ",", "encoding": "utf-8", "duplicate_policy": "quarantine_all",
                "decimal_separator": ".", "group_separator": "", "date_format": "%Y-%m-%d",
                "headers": fields, "ignored": [], "key": databridge.KEY, "null_marker": "NULL",
                "target_contract_sha256": databridge.TARGET,
                "mappings": [
                    {"source": name, "target": name, "kind": "enum" if isinstance(kind, list) else kind,
                     "allowed": kind if isinstance(kind, list) else [],
                     "required": name not in ("last_count", "note"), "trim": True}
                    for name, kind in databridge.FIELDS.items()
                ],
            }))
            source = root / "stock.csv"
            row = dict(item_id="0007", warehouse="TEST", demand="5", demand_time="day",
                       lead="3", lead_time="day", safety_stock="2", demand_unit="item",
                       stock_unit="item", demand_basis="representative", rounding="ceiling")
            with source.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerow(row)
                writer.writerow(dict(row, item_id="0008", safety_stock=""))
            original = source.read_bytes()
            job, handoff = root / "job", root / "handoff"
            command = [sys.executable, "-B", databridge.__file__]

            def run(expected, *arguments):
                result = subprocess.run([*command, *map(str, arguments)], capture_output=True, timeout=15)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                return result.stdout

            inspected = json.loads(run(0, "inspect-profile", profile))
            self.assertEqual(inspected["status"], "valid")
            self.assertEqual(inspected["profile"], json.loads(profile.read_bytes()))
            invalid_profile = root / "invalid-profile.json"
            invalid_profile.write_bytes(databridge.encoded({**inspected["profile"], "delimiter": "|"}))
            self.assertEqual(json.loads(run(2, "inspect-profile", invalid_profile)),
                             {"error": "UNSUPPORTED_PROFILE"})
            preview = run(1, "preview", source, profile)
            self.assertFalse(job.exists())
            self.assertEqual(run(1, "map", source, profile, job), preview)
            self.assertEqual(run(1, "verify", source, profile, job), preview)
            manifest = json.loads(preview)
            sampled = json.loads(run(1, "preview", source, profile, "--sample"))
            samples = sampled.pop("sample")
            self.assertEqual(sampled, manifest)
            self.assertEqual(len(samples["accepted.jsonl"]), 1)
            self.assertEqual(len(samples["quarantine.jsonl"]), 1)
            self.assertEqual(inspected["profile_sha256"], manifest["profile_sha256"])
            self.assertEqual((manifest["accepted_rows"], manifest["quarantined_rows"]), (1, 1))
            issue = json.loads((job / "issues.jsonl").read_bytes())
            self.assertEqual(samples["issues.jsonl"], [issue])
            self.assertEqual((issue["field"], issue["source"]["record"]), ("safety_stock", 2))
            run(2, "export-calcbench", job, 1, handoff)
            self.assertFalse(handoff.exists())
            run(0, "export-calcbench", job, 1, handoff, "--allow-quarantine")
            request_bytes = (handoff / "request.json").read_bytes()
            request = json.loads(request_bytes)
            self.assertEqual(request["method"], "inventory.reorder-point.simple")
            self.assertEqual(request["inputs"]["item_scope"], "0007/TEST")
            self.assertEqual(request["inputs"]["demand"], "5")
            lineage = json.loads((handoff / "lineage.json").read_bytes())
            self.assertEqual(lineage["request_sha256"], hashlib.sha256(request_bytes).hexdigest())
            self.assertEqual(source.read_bytes(), original)
            calcbench = os.environ.get("DATABRIDGE_SMOKE_CALCBENCH")
            if calcbench:
                result = subprocess.run(
                    [sys.executable, "-B", calcbench, "calculate", str(handoff / "request.json")],
                    capture_output=True, timeout=15,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                record = json.loads(result.stdout)
                self.assertEqual(record["request"], request)
                calculation = record["calculation"]
                self.assertEqual(calculation["status"], "success")
                self.assertEqual(calculation["results"]["operating"],
                                 {"exact": {"n": "17", "d": "1"}, "display_decimal": "17", "unit": "item"})
                saved = handoff / "calculation.json"
                saved.write_bytes(result.stdout)
                verified = subprocess.run(
                    [sys.executable, "-B", calcbench, "verify", str(saved)],
                    capture_output=True, timeout=15,
                )
                self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
                self.assertEqual(json.loads(verified.stdout), {
                    "status": "matched", "calculation_status": "success",
                    "record_sha256": record["record_sha256"],
                })
                self.assertEqual(saved.read_bytes(), result.stdout)
                print("Synthetic DataBridge to CalcBench record replay matched (17 items).")
