# Contributing to PMGate Flux

Use [GitHub issues](https://github.com/jeremylongworth-source/Flux/issues) for bug reports and feature proposals. Keep changes focused and include the problem, approach, expected behavior and verification evidence.

## Development and testing

Follow the build and environment instructions in [README.md](README.md). Use the documented test prerequisites and run:

```powershell
$env:DATABRIDGE_SMOKE_CALCBENCH = "path-to-Quantix/calcbench.py"
python -B -m unittest test_smoke test_flux_integrity -v
```

Verify accepted and excluded row counts, mapping lineage, malformed input handling and the Quantix handoff. Add regression tests where appropriate. Do not use confidential production data in tests or examples. Document user-facing changes and any compatibility implications.

Set DATABRIDGE_SMOKE_CALCBENCH to the actual path of the
Quantix engine. The standalone regression suite uses synthetic
fixtures and does not require the original research archive.

## Mapping changes

Review the [mapping methodology](docs/mapping-methodology.md).

Changes to mapping behavior should document:

- Input and target field contracts.
- Normalization and validation rules.
- Accepted and excluded record handling.
- Source lineage and deterministic replay.
- Job format and historical compatibility.
- Quantix request compatibility.
- Relevant regression tests.

Do not silently rename existing machine-readable fields,
diagnostic codes or artifact filenames.

Verify affected desktop workflows, keyboard interactions
and readable status messages.

## Review

Contributions are subject to maintainer review and the existing [MIT license](LICENSE). Do not include secrets, personal information, proprietary inputs or third-party material you lack permission to distribute. For vulnerabilities, follow [SECURITY.md](SECURITY.md). See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for participation expectations.
