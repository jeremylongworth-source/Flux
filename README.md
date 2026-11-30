# PMGate Flux

Map CSV or TSV inventory data with a validated profile. Flux separates accepted and quarantined rows, records how each row was mapped, and exports accepted records as Quantix requests.

## Build and launch on Windows

Use the .NET 10 SDK to build. To run the desktop app, install the .NET 10
Desktop Runtime and Python 3.11 or later. Set `DATABRIDGE_PYTHON` to the full path
of the Python executable if it is outside your PATH.

From the repository root, run:

```powershell
dotnet publish desktop/DataBridge.Desktop.csproj -c Release --self-contained false
.\desktop\bin\Release\net10.0-windows\publish\DataBridge.Desktop.exe
```

Keep the files in the published folder together.

Use **Help (F1)** for an offline quick start. Select **Load example** to open
the bundled files. Use **Check setup** to diagnose Python or **Choose Python…**
to select an installed interpreter. The
[Flux wiki](https://github.com/jeremylongworth-source/Flux/wiki) covers
additional workflows and command-line examples.

## Try the included example

1. Choose **Open profile** and select [the sample profile](examples/profile.json). Set the source to [the inventory CSV](examples/stock.csv).
2. In **Review job**, choose **Map to new job** with a fresh destination. Expect **one accepted and one quarantined row**. Use **Show issues** to see why the second row was quarantined.
3. In **Export to Quantix**, enter source record **1** and a new handoff folder. Because the sample job contains a quarantined row, select **Allow export from a job with quarantined rows**.
4. Choose **Export request**, then **Copy exported request path**. In Quantix, choose **Import copied request**. Expect a **17-item reorder point**.

Use **Open handoff folder** in Flux to find the request and its lineage.
[Quantix source repository](https://github.com/jeremylongworth-source/Quantix)

## Run from the command line

```powershell
python -B databridge.py map examples/stock.csv examples/profile.json sample-job
python -B databridge.py verify examples/stock.csv examples/profile.json sample-job
python -B databridge.py export-calcbench sample-job 1 sample-handoff --allow-quarantine
```

For this sample, `map` and `verify` return exit code `1` because the job contains a quarantined row. After an interrupted map or export, inspect the destination and retry with a fresh folder.

## Run the tests

```powershell
python -B -m unittest test_smoke -v
```

The commands above use the included source or synthetic data. Archive-backed test fixtures are maintained separately.

## License

[MIT](LICENSE)
