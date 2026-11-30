# PMGate Flux

Map local CSV or TSV inventory files to a validated profile. Flux separates accepted and quarantined rows, records lineage, and exports accepted rows as Quantix requests.

## Windows desktop

Build from the repository root with the .NET 10 SDK:

```powershell
dotnet publish desktop/DataBridge.Desktop.csproj -c Release --self-contained false
.\desktop\bin\Release\net10.0-windows\publish\DataBridge.Desktop.exe
```

Keep the published folder together. The target machine needs the .NET 10
Desktop Runtime and Python 3.11 or later. Set `DATABRIDGE_PYTHON` if you need
to select a specific Python executable.

Open `examples/profile.json`, select `examples/stock.csv` as the source, and map into a new job folder. Expect one accepted and one quarantined record. In **Export to Quantix**, select source record 1, allow export from the quarantined job, and choose a new handoff folder. Copy the exported request path and use it in Quantix's **Import request** dialog. The reorder point is 17 items.

## Command line

```powershell
python -B databridge.py map examples/stock.csv examples/profile.json sample-job
python -B databridge.py verify examples/stock.csv examples/profile.json sample-job
python -B databridge.py export-calcbench sample-job 1 sample-handoff --allow-quarantine
```

Exit code 1 indicates a completed job with quarantined rows. If a map or export is interrupted, inspect the destination and retry with a fresh folder.

## Tests

Run the tests that use synthetic inputs from a fresh checkout:

```powershell
python -B -m unittest test_smoke -v
```

The public repository includes synthetic examples. The optional archive
parity checks require separately supplied research fixtures.

## License

[MIT](LICENSE)
