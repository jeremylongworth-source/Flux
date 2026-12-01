# PMGate Flux

Map CSV or TSV inventory data with a validated profile. Flux separates accepted and quarantined rows, records how each row was mapped, and exports accepted records as Quantix requests.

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

## Project and community

PMGate Flux is part of the [PMGate ecosystem](https://pmgate.ai/). The documented desktop workflow targets Windows; other platform support is not claimed here. See the installation and testing instructions above for prerequisites and verification.

- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [Code of conduct](CODE_OF_CONDUCT.md)
- [Changelog](CHANGELOG.md)
- [Report an issue](https://github.com/jeremylongworth-source/Flux/issues)

## Support development

If PMGate Flux is useful to you, consider [sponsoring development on GitHub](https://github.com/sponsors/jeremylongworth-source).
