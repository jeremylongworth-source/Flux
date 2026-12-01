"""Replay a local inventory CSV or TSV mapping into a new job directory."""

import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import sys

TARGET = "1b210ca5243d05616c1ded869bc7a6fb9f6f251e63f5698a4d861c1ae765efb0"
TIMES = ["min", "h", "day", "week"]
UNITS = ["item", "case"]
FIELDS = {
    "item_id": "token", "warehouse": "token", "demand": "decimal", "demand_time": TIMES,
    "lead": "decimal", "lead_time": TIMES, "safety_stock": "decimal",
    "demand_unit": UNITS, "stock_unit": UNITS, "demand_basis": ["representative", "uncertain"],
    "rounding": ["none", "ceiling"], "last_count": "date", "note": "text",
}
KEY = ["item_id", "warehouse"]


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_PROFILE_FIELD")
        result[key] = value
    return result


def validate(profile):
    names = ("format_version profile_id profile_version delimiter encoding duplicate_policy "
             "decimal_separator group_separator date_format headers ignored key mappings "
             "null_marker target_contract_sha256")
    if not isinstance(profile, dict) or set(profile) != set(names.split()):
        raise ValueError("INVALID_PROFILE")
    if (profile["format_version"] != "0.2.0" or profile["delimiter"] not in (",", "\t")
            or profile["encoding"] != "utf-8" or profile["duplicate_policy"] != "quarantine_all"
            or profile["decimal_separator"] not in (".", ",")
            or profile["group_separator"] not in ("", " ", ".", ",")
            or profile["group_separator"] == profile["decimal_separator"]
            or profile["date_format"] not in ("%Y-%m-%d", "%d/%m/%Y")
            or profile["target_contract_sha256"] != TARGET or profile["key"] != KEY):
        raise ValueError("UNSUPPORTED_PROFILE")
    for key in ("null_marker", "profile_id", "profile_version"):
        if not isinstance(profile[key], str) or not profile[key].strip():
            raise ValueError("INVALID_PROFILE")
    for key in ("headers", "ignored"):
        if not isinstance(profile[key], list) or not all(isinstance(x, str) and x.strip() for x in profile[key]):
            raise ValueError("INVALID_PROFILE")
    if not isinstance(profile["mappings"], list):
        raise ValueError("INVALID_MAPPING")
    sources = list(profile["ignored"])
    targets = []
    for mapping in profile["mappings"]:
        if not isinstance(mapping, dict) or set(mapping) != {"source", "target", "kind", "allowed", "required", "trim"}:
            raise ValueError("INVALID_MAPPING")
        target = mapping["target"]
        if not isinstance(target, str) or target not in FIELDS or not isinstance(mapping["source"], str):
            raise ValueError("INVALID_MAPPING")
        kind = FIELDS[target]
        expected = ("enum", kind) if isinstance(kind, list) else (kind, [])
        if ((mapping["kind"], mapping["allowed"]) != expected
                or mapping["required"] is not (target not in ("last_count", "note"))
                or type(mapping["trim"]) is not bool):
            raise ValueError("TARGET_SEMANTICS")
        targets.append(target)
        sources.append(mapping["source"])
    headers = profile["headers"]
    if (len(headers) != len(set(headers)) or len(sources) != len(set(sources))
            or set(sources) != set(headers) or sorted(targets) != sorted(FIELDS)):
        raise ValueError("COLUMN_ACCOUNTING")


def decimal(value, profile):
    whole, separator, fraction = value.partition(profile["decimal_separator"])
    group = profile["group_separator"]
    if group and group in whole:
        if not re.fullmatch(r"[0-9]{1,3}(?:" + re.escape(group) + r"[0-9]{3})+", whole):
            raise ValueError("INVALID_GROUPING")
        whole = whole.replace(group, "")
    if not re.fullmatch("[0-9]{1,12}", whole) or (separator and not re.fullmatch("[0-9]{1,9}", fraction)):
        raise ValueError("INVALID_DECIMAL")
    fraction = fraction.rstrip("0")
    return (whole.lstrip("0") or "0") + ("." + fraction if fraction else "")


def convert(value, mapping, profile):
    if mapping["trim"]:
        value = value.strip(" \t")
    if value in ("", profile["null_marker"]):
        if mapping["required"]:
            raise ValueError("REQUIRED_VALUE")
        return {"state": "null_marker" if value else "blank"}
    kind = mapping["kind"]
    if kind == "decimal":
        return decimal(value, profile)
    if kind == "enum":
        if value not in mapping["allowed"]:
            raise ValueError("INVALID_ENUM")
        return value
    if kind == "token":
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", value):
            raise ValueError("INVALID_IDENTIFIER")
        return value
    if kind == "date":
        fmt = profile["date_format"]
        pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}" if fmt == "%Y-%m-%d" else r"[0-9]{2}/[0-9]{2}/[0-9]{4}"
        if not re.fullmatch(pattern, value):
            raise ValueError("DATE_FORMAT")
        try:
            value = datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            raise ValueError("INVALID_DATE") from None
    if len(value) > 4096:
        raise ValueError("FIELD_LIMIT")
    return {"state": "value", "value": value}


def check_quotes(text, delimiter):
    state = "start"
    for char in text:
        if state == "quoted":
            if char == '"':
                state = "after"
        elif char in (delimiter, "\r", "\n"):
            state = "start"
        elif char == '"' and state in ("after", "start"):
            state = "quoted"
        elif char == '"' or state == "after":
            raise ValueError("MALFORMED_CSV")
        else:
            state = "plain"
    if state == "quoted":
        raise ValueError("MALFORMED_CSV")


def transform(source, profile):
    validate(profile)
    text = source.decode("utf-8")
    if "\x00" in text:
        raise ValueError("NUL_BYTE")
    delimiter = profile["delimiter"]
    check_quotes(text, delimiter)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    headers = next(reader, None)
    if headers != profile["headers"]:
        raise ValueError("HEADER_DRIFT")
    last, source_hash = reader.line_num, sha(source)
    pending = []
    issues = []
    for ordinal, cells in enumerate(reader, 1):
        if ordinal > 10000:
            raise ValueError("ROW_LIMIT")
        loc = {"record": ordinal, "line_start": last + 1, "line_end": reader.line_num}
        last = reader.line_num
        data, problems = {}, []
        if len(cells) != len(headers):
            problems.append(("ROW_WIDTH", ""))
        else:
            values = dict(zip(headers, cells))
            for mapping in profile["mappings"]:
                target = mapping["target"]
                try:
                    data[target] = convert(values[mapping["source"]], mapping, profile)
                except ValueError as error:
                    problems.append((str(error), target))
            if {"demand_unit", "stock_unit"} <= data.keys() and data["demand_unit"] != data["stock_unit"]:
                problems.append(("INVENTORY_UNIT_MISMATCH", "stock_unit"))
        key = tuple(data[k] for k in KEY) if all(k in data for k in KEY) else None
        pending.append((loc, data, problems, key))
    counts = Counter(key for _, _, _, key in pending if key is not None)
    accepted, quarantined = [], []
    for loc, data, problems, key in pending:
        if counts[key] > 1:
            problems.append(("DUPLICATE_KEY", ",".join(KEY)))
        row = {"source": loc, "row_id": sha(encoded([source_hash, loc["record"]])),
               "status": "quarantined" if problems else "accepted",
               "data": None if problems else data, "issue_codes": [code for code, _ in problems]}
        (quarantined if problems else accepted).append(row)
        issues.extend({"code": code, "field": field, "source": loc, "severity": "error"}
                      for code, field in problems)
    issues.sort(key=lambda item: (item["source"]["record"], item["field"], item["code"]))
    files = {name + ".jsonl": b"".join(map(encoded, rows)) for name, rows in
             (("accepted", accepted), ("quarantine", quarantined), ("issues", issues))}
    manifest = {"format_version": "0.2.0", "engine": "databridge-inventory-1",
                "source_sha256": source_hash, "profile_sha256": sha(encoded(profile)),
                "target_sha256": TARGET, "source_rows": len(pending),
                "accepted_rows": len(accepted), "quarantined_rows": len(quarantined),
                "status": "complete_with_quarantine" if quarantined else "complete",
                "outputs": {name: sha(data) for name, data in files.items()},
                "execution_allowed": False}
    return manifest, files


def read_bounded(path, limit=1048576):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("BYTE_LIMIT")
    return data


def export_calcbench(job, record, allow_quarantine):
    manifest_bytes = read_bounded(job / "job-manifest.json")
    manifest = json.loads(manifest_bytes, object_pairs_hook=unique)
    status = manifest["status"]
    if (manifest["format_version"] != "0.2.0" or manifest["engine"] != "databridge-inventory-1"
            or manifest["target_sha256"] != TARGET or manifest["execution_allowed"] is not False
            or status not in ("complete", "complete_with_quarantine")
            or not isinstance(manifest["outputs"], dict)
            or set(manifest["outputs"]) != {"accepted.jsonl", "quarantine.jsonl", "issues.jsonl"}):
        raise ValueError("INCOMPATIBLE_JOB")
    outputs = {}
    for name, digest in manifest["outputs"].items():
        outputs[name] = read_bounded(job / name, 16 * 1048576)
        if sha(outputs[name]) != digest:
            raise ValueError(f"OUTPUT_DIGEST_MISMATCH:{name}")

    accepted_count = sum(
        bool(line) for line in outputs["accepted.jsonl"].split(b"\n")
    )
    excluded_count = sum(
        bool(line) for line in outputs["quarantine.jsonl"].split(b"\n")
    )

    expected_counts = {
        "accepted_rows": accepted_count,
        "quarantined_rows": excluded_count,
        "source_rows": accepted_count + excluded_count
    }

    for field, expected in expected_counts.items():
        actual = manifest.get(field)
        if type(actual) is not int or actual != expected:
            raise ValueError("INCONSISTENT_JOB_METADATA")

    expected_status = (
        "complete_with_quarantine" if excluded_count else "complete"
    )

    if status != expected_status:
        raise ValueError("INCONSISTENT_JOB_METADATA")

    if excluded_count and not allow_quarantine:
        raise ValueError("QUARANTINE_REQUIRES_OPT_IN")
    for line in outputs["accepted.jsonl"].split(b"\n"):
        if not line:
            continue
        row = json.loads(line, object_pairs_hook=unique)
        if row["source"]["record"] == record:
            break
    else:
        raise ValueError("ACCEPTED_RECORD_NOT_FOUND")
    source_digest = manifest["source_sha256"]
    if (row["status"] != "accepted" or row["issue_codes"]
            or row["row_id"] != sha(encoded([source_digest, record]))):
        raise ValueError("INCOMPATIBLE_ROW")
    data = row["data"]
    mapping = {key: [key] for key in FIELDS if key not in {*KEY, "last_count", "note"}}
    inputs = {}
    for key in (*mapping, *KEY):
        value, kind = data[key], FIELDS[key]
        if not isinstance(value, str) or (
            value not in kind if isinstance(kind, list) else
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}" if kind == "token" else
                             r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,9})?", value)
        ):
            raise ValueError(f"INVALID_HANDOFF_FIELD:{key}")
        if key in mapping:
            inputs[key] = value
    if inputs["demand_unit"] != inputs["stock_unit"]:
        raise ValueError("INVENTORY_UNIT_MISMATCH")
    inputs["item_scope"] = "/".join(data[key] for key in KEY)
    if len(inputs["item_scope"]) > 80:
        raise ValueError("INVALID_HANDOFF_FIELD:item_scope")
    mapping["item_scope"] = KEY
    request = encoded({"schema_version": "0.2.0", "method": "inventory.reorder-point.simple",
                       "method_version": "1.0.0-draft", "inputs": inputs})
    lineage = encoded({"request_sha256": sha(request), "job_manifest_sha256": sha(manifest_bytes),
                       "row_id": row["row_id"], "source_location": row["source"],
                       "source_sha256": source_digest, "profile_sha256": manifest["profile_sha256"],
                       "target_contract_sha256": TARGET, "field_mapping": mapping,
                       "execution_allowed": False})
    return request, lineage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect-profile", help="Validate and describe a mapping profile")
    inspect.add_argument("profile", type=Path)
    for command in ("map", "preview", "verify"):
        operation = commands.add_parser(command)
        operation.add_argument("source", type=Path)
        operation.add_argument("profile", type=Path)
        if command == "preview":
            operation.add_argument("--sample", action="store_true",
                                   help="Include up to ten records per output")
        if command != "preview":
            operation.add_argument("output", type=Path, metavar="JOB")
    export = commands.add_parser("export-calcbench")
    export.add_argument("job", type=Path)
    export.add_argument("record", type=int)
    export.add_argument("output", type=Path)
    export.add_argument("--allow-quarantine", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "export-calcbench":
            request, lineage = export_calcbench(args.job, args.record, args.allow_quarantine)
            args.output.mkdir()
            (args.output / "lineage.json").write_bytes(lineage)
            pending = args.output / ".request.pending"
            pending.write_bytes(request)
            pending.rename(args.output / "request.json")
            return 0
        profile = json.loads(read_bounded(args.profile).decode("utf-8"), object_pairs_hook=unique)
        if args.command == "inspect-profile":
            validate(profile)
            report = {"status": "valid", "profile_sha256": sha(encoded(profile)), "profile": profile}
            print(encoded(report).decode("utf-8"), end="")
            return 0
        manifest, files = transform(read_bounded(args.source), profile)
        manifest_bytes = encoded(manifest)
        if args.command == "verify":
            for name, expected in {"job-manifest.json": manifest_bytes, **files}.items():
                with (args.output / name).open("rb") as stream:
                    if stream.read(len(expected) + 1) != expected:
                        raise ValueError(f"REPLAY_MISMATCH:{name}")
        elif args.command == "map":
            args.output.mkdir()
            for name, data in files.items():
                (args.output / name).write_bytes(data)
            pending_manifest = args.output / ".job-manifest.pending"
            pending_manifest.write_bytes(manifest_bytes)
            pending_manifest.rename(args.output / "job-manifest.json")
    except (OSError, ValueError, csv.Error, RecursionError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    if args.command == "preview" and args.sample:
        manifest_bytes = encoded({**manifest, "sample": {
            name: [json.loads(line) for line in data.split(b"\n", 10)[:10] if line]
            for name, data in files.items()
        }})
    print(manifest_bytes.decode("utf-8"), end="")
    return 1 if manifest["quarantined_rows"] else 0


if __name__ == "__main__":
    sys.exit(main())
