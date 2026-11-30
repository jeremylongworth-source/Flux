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
from zipfile import ZipFile

import databridge


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = Path(databridge.__file__)
        with ZipFile(self.app.with_name("PMGateAI_APP006_DataBridge_GapClosure_v0_2.zip")) as archive:
            self.profile = self.root / "profile.json"
            self.profile.write_bytes(archive.read("examples/profile.json"))
            self.source = self.root / "source.csv"
            self.original = archive.read("fixtures/source.csv")
            self.expected_request = archive.read("examples/calcbench-request.json")
            self.source.write_bytes(self.original)
            self.expected = {name: archive.read(f"fixtures/{name}") for name in
                             ("accepted.jsonl", "quarantine.jsonl", "issues.jsonl")}

    def args(self, output):
        return [str(self.app), "map", str(self.source), str(self.profile), str(output)]

    def run_mapping(self, output, code=1):
        result = subprocess.run([sys.executable, "-B", *self.args(output)], capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_csv_replays_research_fixture_and_preserves_existing_job(self):
        output = self.root / "first"
        replay = self.root / "replay"
        manifest = self.run_mapping(output)
        self.assertEqual(manifest, self.run_mapping(replay))
        self.assertEqual((manifest["accepted_rows"], manifest["quarantined_rows"]), (3, 7))
        self.run_mapping(output, code=2)
        self.assertEqual(self.source.read_bytes(), self.original)
        for name, expected in self.expected.items():
            self.assertEqual((output / name).read_bytes(), expected)
            self.assertEqual((replay / name).read_bytes(), expected)
            self.assertEqual(manifest["outputs"][name], hashlib.sha256(expected).hexdigest())
        self.assertEqual((output / "job-manifest.json").read_bytes(),
                         (replay / "job-manifest.json").read_bytes())

    def test_preview_and_verify_replay_without_writing(self):
        def run(operation, *args):
            return subprocess.run(
                [sys.executable, "-B", str(self.app), operation, str(self.source),
                 str(self.profile), *map(str, args)], cwd=self.root, capture_output=True,
            )

        before = set(self.root.iterdir())
        preview = run("preview")
        self.assertEqual(preview.returncode, 1, preview.stdout + preview.stderr)
        self.assertEqual(set(self.root.iterdir()), before)
        job = self.root / "job"
        self.run_mapping(job)
        verified = run("verify", job)
        self.assertEqual(verified.returncode, 1, verified.stdout + verified.stderr)
        self.assertEqual(verified.stdout, preview.stdout)
        self.assertEqual(json.loads(verified.stdout), json.loads((job / "job-manifest.json").read_bytes()))
        output = job / "issues.jsonl"
        output.write_bytes(output.read_bytes() + b"\n")
        tampered = run("verify", job)
        self.assertEqual(tampered.returncode, 2)
        self.assertEqual(json.loads(tampered.stdout), {"error": "REPLAY_MISMATCH:issues.jsonl"})
        self.source.write_bytes(b'"unterminated')
        invalid = run("preview")
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(json.loads(invalid.stdout), {"error": "MALFORMED_CSV"})

    def test_tsv_preserves_issue_and_row_lineage(self):
        fields = csv.reader(io.StringIO(self.original.decode(), newline=""))
        content = io.StringIO(newline="")
        csv.writer(content, delimiter="\t").writerows(fields)
        self.source = self.root / "source.tsv"
        self.source.write_bytes(content.getvalue().encode())
        profile = json.loads(self.profile.read_bytes())
        profile["delimiter"] = "\t"
        self.profile.write_text(json.dumps(profile), encoding="utf-8")
        output = self.root / "tsv"
        manifest = self.run_mapping(output)
        self.assertEqual(manifest["source_sha256"], hashlib.sha256(self.source.read_bytes()).hexdigest())
        for name, expected in self.expected.items():
            actual = (output / name).read_bytes()
            expected_rows = [json.loads(line) for line in expected.splitlines()]
            actual_rows = [json.loads(line) for line in actual.splitlines()]
            for expected_row, actual_row in zip(expected_rows, actual_rows):
                if "row_id" in expected_row:
                    self.assertNotEqual(expected_row.pop("row_id"), actual_row.pop("row_id"))
            self.assertEqual(actual_rows, expected_rows)

    def test_interrupted_publication_retries_in_a_fresh_directory(self):
        interrupted = self.root / "interrupted"
        with patch.object(sys, "argv", self.args(interrupted)), patch.object(
            Path, "rename", side_effect=OSError("simulated publication failure")
        ), patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(databridge.main(), 2)
        self.assertFalse((interrupted / "job-manifest.json").exists())
        self.assertTrue((interrupted / ".job-manifest.pending").is_file())
        self.run_mapping(interrupted, code=2)
        self.run_mapping(self.root / "retry")

    def test_calcbench_export_checks_job_and_exports_only_accepted_rows(self):
        job = self.root / "job"
        self.run_mapping(job)
        with self.assertRaisesRegex(ValueError, "QUARANTINE_REQUIRES_OPT_IN"):
            databridge.export_calcbench(job, 1, False)
        with self.assertRaisesRegex(ValueError, "ACCEPTED_RECORD_NOT_FOUND"):
            quarantined_record = json.loads(self.expected["quarantine.jsonl"].splitlines()[0])["source"]["record"]
            databridge.export_calcbench(job, quarantined_record, True)
        request, lineage = databridge.export_calcbench(job, 1, True)
        self.assertEqual(request, self.expected_request)
        self.assertEqual(json.loads(lineage)["request_sha256"], hashlib.sha256(request).hexdigest())
        (job / "issues.jsonl").write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "OUTPUT_DIGEST_MISMATCH"):
            databridge.export_calcbench(job, 1, True)
        manifest_path = job / "job-manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["format_version"] = "99.0.0"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "INCOMPATIBLE_JOB"):
            databridge.export_calcbench(job, 1, True)
        with self.assertRaises(FileNotFoundError):
            databridge.export_calcbench(self.root / "missing", 1, True)


if __name__ == "__main__":
    unittest.main()
