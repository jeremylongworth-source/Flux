# PMGate Flux mapping methodology

## 1. Purpose

Flux prepares structured inventory data for downstream
business calculations through explicit field mapping,
normalization, validation and reproducible transformation.

The current implementation is an inventory-specific mapping
engine rather than a general-purpose ETL platform.

## 2. Mapping contract

| Parameter | Value |
|---|---|
| Format version | 0.2.0 |
| Engine | databridge-inventory-1 |
| Source formats | CSV and TSV |
| Encoding | UTF-8 |
| Composite key | item_id and warehouse |
| Duplicate policy | quarantine_all |

The historical duplicate policy identifier is retained.
In the desktop interface, affected records are described
as excluded records.

The profile must explicitly account for every source column
as either mapped or ignored. All supported target fields
must have a mapping, including optional target fields.

Source headers must match the profile's declared headers,
including their order.

## 3. Supported inventory fields

| Field | Type | Required |
|---|---|---|
| item_id | Identifier | Yes |
| warehouse | Identifier | Yes |
| demand | Nonnegative decimal | Yes |
| demand_time | min, h, day, week | Yes |
| lead | Nonnegative decimal | Yes |
| lead_time | min, h, day, week | Yes |
| safety_stock | Nonnegative decimal | Yes |
| demand_unit | item, case | Yes |
| stock_unit | item, case | Yes |
| demand_basis | representative, uncertain | Yes |
| rounding | none, ceiling | Yes |
| last_count | Date | No |
| note | Text | No |

Demand and stock units must match. Flux does not convert
between items and cases.

## 4. Normalization

### Identifiers

Identifiers contain one to 40 characters. The first
character must be an ASCII letter or digit. Subsequent
characters may also include underscores, periods and hyphens.

Leading zeros are preserved.

### Decimals

Supported decimal separators are a period and a comma.

Grouping may be disabled or configured using a space,
period or comma, distinct from the decimal separator.
When present, grouping must follow three-digit groups.

Inputs support up to 12 integer digits and nine
fractional digits. Negative values and scientific
notation are not supported.

Normalized decimal strings use a period as the decimal
separator and omit unnecessary leading and trailing zeros.

### Dates

Supported input formats are YYYY-MM-DD and DD/MM/YYYY.
Valid dates are normalized to YYYY-MM-DD.

### Optional values

Optional fields distinguish between blank values,
the configured null marker and supplied values.

Text values have a maximum length of 4096 characters.

### Whitespace

Each mapping specifies whether leading and trailing
spaces and tabs are removed before conversion.

## 5. Validation and excluded records

Rows that fail field validation are excluded from
accepted output.

Examples include:

- Missing required values.
- Unsupported enumeration values.
- Invalid identifiers or decimal grouping.
- Invalid date values.
- Incompatible demand and stock units.
- Incorrect row width.
- Duplicate item and warehouse combinations.

All rows sharing an identified duplicate composite key
are excluded, rather than arbitrarily selecting one.

Excluded records retain source locations, row identifiers
and diagnostic codes. Their normalized data field is null.

The original source remains the reference for correcting
excluded input records.

Malformed input, incompatible headers and exceeded
processing limits can reject the entire operation.

## 6. Output artifacts

| File | Purpose |
|---|---|
| accepted.jsonl | Accepted normalized inventory records |
| quarantine.jsonl | Excluded record references and diagnostic codes |
| issues.jsonl | Field-level validation diagnostics |
| job-manifest.json | Job metadata and output digests |

The existing filenames and machine-readable classifications
are retained for compatibility.

The manifest records source and profile SHA-256 digests,
target contract identity, record counts and output digests.

Source record locations include a one-based record number
and physical starting and ending line numbers.

Row identifiers are derived from the source digest and
source record number.

The source and mapping profile must be retained separately
when reproducible verification is required.

## 7. Deterministic verification

Flux reprocesses the supplied source and mapping profile,
then compares the reproduced artifacts with the saved job.

The source digest covers original source bytes.
The profile digest covers its deterministic JSON representation.

JSON artifacts use sorted keys, compact serialization,
UTF-8 encoding and a terminating newline.

Verification does not modify the saved mapping artifacts.

A successful mixed-quality verification can still contain
excluded records. It does not imply that every source
record was accepted.

SHA-256 digests and deterministic replay establish consistency
under the implemented transformation. They do not establish
author identity, source authenticity or factual input accuracy.

## 8. Quantix interoperability

Flux exports accepted inventory records using:

- Request schema: 0.2.0.
- Method: inventory.reorder-point.simple.
- Method version: 1.0.0-draft.

The export produces request.json and lineage.json.

The lineage identifies the source, profile, target contract,
selected record, field mapping and request digest.

Before export, Flux checks supported job metadata, output
digests and consistency between completion status and
accepted and excluded output counts.

Jobs containing excluded records require explicit partial
export confirmation. Excluded records cannot themselves
be selected as accepted calculation inputs.

Export validation is not a substitute for replay against
the original source and mapping profile.

The included example produces a 17-item reorder point:

    5 items/day * 3 days + 2 items = 17 items

Neither the mapping job nor exported request authorizes
operational execution.

## 9. Processing limits and exit codes

The command-line mapping workflow accepts source files
and profile files up to 1 MiB each.

Source processing is limited to 10,000 records.
Export reads individual job outputs up to 16 MiB each.

For mapping, preview and verification:

| Exit code | Meaning |
|---|---|
| 0 | Completed with no excluded records |
| 1 | Completed with excluded records |
| 2 | Operation rejected or unsuccessful |

A successful export returns zero.

The mapping and export operations require fresh output
directories. After interrupted publication, inspect the
incomplete destination and retry using a fresh directory.

## 10. Compatibility and scope

The mapping format, engine identifier, artifact filenames
and Quantix request contract are retained.

The standalone synthetic regression suite validates current
mapping behavior and selected compatibility requirements.

Full archive-backed parity has not been established during
this branding sprint.

Operators remain responsible for source accuracy,
mapping suitability, inventory assumptions and downstream
business decisions.
