# PMGate Flux

![PMGate Flux. Transform data. Preserve trust.](assets/branding/flux/promotion/flux-readme-1280x320.png)

Transform data. Preserve trust.

PMGate Flux is an open-source desktop application for structured
data preparation, explicit mapping, record validation and
traceable transformation workflows.

**Windows | Python 3.11+ | .NET 10 | MIT License**

## Application overview

Flux helps inventory analysts, operations professionals and
business users prepare structured inventory data for consistent
downstream calculations.

Define how source columns map to target fields, validate the
mapping profile, review accepted and excluded records, and
preserve reproducible transformation artifacts.

![Flux displaying a validated inventory mapping profile.](assets/branding/flux/screenshots/01-mapping-profile.png)

## Core capabilities

- Import CSV and TSV inventory data.
- Define explicit source-to-target field mappings.
- Validate mapping profiles before processing.
- Normalize supported decimal, date and identifier values.
- Preserve leading-zero inventory identifiers.
- Separate accepted records from excluded records.
- Identify missing values and duplicate inventory keys.
- Record source record numbers and physical line locations.
- Record mapping profile digests, output digests and job metadata.
- Verify saved mapping jobs through deterministic replay.
- Export accepted inventory records as Quantix calculation requests.

## Application workflow

1. **Import:** Select a CSV or TSV source file.
2. **Configure:** Open, edit and validate a mapping profile.
3. **Transform:** Preview the results and create a mapping job.
4. **Review:** Examine accepted records, excluded records and
   validation issues, then verify the saved job.
5. **Export:** Select an accepted inventory record and create
   a calculation request for Quantix.

## Supported data

The current mapping engine implements a structured inventory
data contract.

| Data category | Supported functionality |
|---|---|
| Source formats | CSV and TSV |
| Mapping | Explicit source column assignments |
| Identifiers | Inventory item and warehouse identifiers |
| Numeric values | Demand, lead time and safety stock |
| Units | Supported inventory and time units |
| Optional values | Last count date and notes |
| Validation | Required values, duplicate keys and supported field constraints |
| Output | JSON Lines records and JSON job metadata |
| Integration | Quantix inventory reorder-point requests |

Flux is not currently a general-purpose ETL platform or a
replacement for an inventory management system.

## Data quality and traceability

Flux preserves a distinction between accepted records and
records that do not meet the configured validation requirements.

Each generated mapping job includes:

| Artifact | Purpose |
|---|---|
| accepted.jsonl | Accepted, normalized records |
| quarantine.jsonl | Excluded record references and issue codes |
| issues.jsonl | Field-level validation diagnostics |
| job-manifest.json | Job metadata, record counts and output digests |

Existing machine-readable filenames and property names are
retained for compatibility with historical mapping jobs.

![Flux displaying a completed inventory mapping job.](assets/branding/flux/screenshots/02-mapping-results.png)

## PMGate ecosystem integration

Flux operates independently and supports structured calculation
request handoffs to [PMGate Quantix](https://github.com/jeremylongworth-source/Quantix).

Flux prepares and validates inventory inputs. Quantix performs
the calculation using a versioned method and produces a
reproducible calculation record.

The included synthetic example uses:

- Demand: 5 items per day.
- Lead time: 3 days.
- Safety stock: 2 items.
- Expected reorder point: 17 items.

Flux exports the calculation request and associated lineage.
If a mapping job contains excluded records, the operator must
explicitly confirm partial export of accepted records.

![Flux displaying a successful Quantix request export.](assets/branding/flux/screenshots/05-quantix-export.png)

Neither application authorizes purchase orders or other
operational execution.

## Application screenshots

- [Validated mapping profile](assets/branding/flux/screenshots/01-mapping-profile.png)
- [Mapping job results](assets/branding/flux/screenshots/02-mapping-results.png)
- [Accepted inventory records](assets/branding/flux/screenshots/03-accepted-records.png)
- [Data validation issues](assets/branding/flux/screenshots/04-validation-issues.png)
- [Quantix request export](assets/branding/flux/screenshots/05-quantix-export.png)
- [Verified mapping job](assets/branding/flux/screenshots/06-verified-job.png)

See the [screenshot collection](assets/branding/flux/screenshots/README.md)
for provenance information.

## Verification and compatibility

See the [mapping methodology](docs/mapping-methodology.md)
for supported fields, normalization rules, processing limits,
artifact definitions and Quantix compatibility.

Flux supports deterministic verification of saved mapping jobs
against the original source and mapping profile.

Export validation reconciles job metadata with the generated
output record counts before applying partial export requirements.

Successful verification establishes reproducibility under the
supported mapping implementation. It does not independently
establish factual source accuracy, source authenticity or
authorization to execute downstream business decisions.

The existing mapping format, engine identifier and Quantix
request contract remain supported.

## Run from a Windows ZIP

If you received a Windows ZIP, choose **Extract All** and keep the files
together. Open the extracted folder and launch **DataBridge.Desktop.exe**.
Follow `Start here.txt` for setup. The app uses Python 3.11 or later.
ZIPs that omit the .NET runtime require the .NET 10 Desktop Runtime.

## Build from source

Use the .NET 10 SDK to build. The folder produced by these commands uses
the .NET 10 Desktop Runtime and Python 3.11 or later.

Run these commands from the repository root.

```powershell
dotnet publish desktop/DataBridge.Desktop.csproj -c Release --self-contained false
.\desktop\bin\Release\net10.0-windows\publish\DataBridge.Desktop.exe
```

Keep the files in the published folder together.

## Help and examples

Press **F1** to open Help. **Load example** opens the bundled sample.
Use **Check setup** to check Python or **Choose Python…** to select an
installed interpreter. Press **F6** to focus the latest status message.

[Setup and troubleshooting](https://github.com/jeremylongworth-source/Flux/wiki/Getting-Started) ·
[Common use cases](https://github.com/jeremylongworth-source/Flux/wiki/Common-Use-Cases) ·
[Keyboard and accessibility](https://github.com/jeremylongworth-source/Flux/wiki/Keyboard-and-Accessibility)

## Try the included example

1. In **Help (F1)**, choose **Load example** to open [the mapping profile](examples/profile.json) and [the inventory CSV](examples/stock.csv).
2. In **Review job**, choose **Map to new job** with a fresh destination. Expect **one accepted and one excluded row**. Use **Show issues** to see why the second row was excluded.
3. In **Export to Quantix**, enter source record **1** and a new handoff folder. Because the sample job contains an excluded row, select **Allow export of accepted records when other rows are excluded**.
4. Choose **Export request**, then **Copy exported request path**. In Quantix, choose **Import copied request**. Expect a **17-item reorder point**.

Use **Open handoff folder** in Flux to find the request and its lineage.
[Quantix source repository](https://github.com/jeremylongworth-source/Quantix)

## Run from the command line

```powershell
python -B databridge.py map examples/stock.csv examples/profile.json sample-job
python -B databridge.py verify examples/stock.csv examples/profile.json sample-job
python -B databridge.py export-calcbench sample-job 1 sample-handoff --allow-quarantine
```

For this sample, `map` and `verify` return exit code `1` because the job contains an excluded row. After an interrupted map or export, inspect the destination and retry with a fresh folder.

## Run the tests

```powershell
$env:DATABRIDGE_SMOKE_CALCBENCH = "path-to-Quantix/calcbench.py"
python -B -m unittest test_smoke test_flux_integrity -v
```

Set DATABRIDGE_SMOKE_CALCBENCH to the actual path of the
Quantix calculation engine before running the suite.

The standalone suite uses included examples and synthetic data
to validate mapping, record consistency, deterministic replay,
destination handling and Quantix interoperability.

Archive-backed test fixtures are maintained separately.

## License

[MIT](LICENSE)

## Project and community

PMGate Flux is part of the [PMGate ecosystem](https://pmgate.ai/). The documented desktop workflow targets Windows; other platform support is not claimed here. See the installation and testing instructions above for prerequisites and verification.

- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [Code of conduct](CODE_OF_CONDUCT.md)
- [Changelog](CHANGELOG.md)
- [Report an issue](https://github.com/jeremylongworth-source/Flux/issues)

## Support development

If PMGate Flux is useful to you, consider [sponsoring development on GitHub](https://github.com/sponsors/jeremylongworth-source).
