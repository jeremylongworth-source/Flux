# PMGate Flux application screenshots

Authentic owner-supplied Windows desktop captures from the Traceable Pathways branding sprint, dated December 1, 2026. The bundled synthetic inventory example contains two source records: one accepted and one excluded because safety stock is missing.

The screenshots show the actual application, not interface mockups. The supplied WebP images were converted to PNG without resizing or changing decoded pixels. Machine-readable report properties retain their historical names for compatibility.

| Screenshot | Demonstrated workflow |
|---|---|
| [Validated inventory mapping profile](01-mapping-profile.png) | Profile validation status and populated mapping grid. |
| [Mapping job summary](02-mapping-results.png) | Saved job manifest with source, accepted and excluded counts and output digests. |
| [Accepted inventory record](03-accepted-records.png) | Item 0007, warehouse TEST, demand 5, lead 3 days, safety stock 2 and source record 1. |
| [Data validation issue](04-validation-issues.png) | REQUIRED_VALUE diagnostic for safety_stock, source record 2, line 3. |
| [Successful Quantix export](05-quantix-export.png) | Source record 1 exported with partial export confirmation and successful request and lineage status. |
| [Verified mapping job](06-verified-job.png) | Successful replay status: one accepted and one excluded record. |

See [manifest.json](manifest.json) for image dimensions, provenance and SHA-256 digests. [SHA256SUMS](SHA256SUMS) covers the six PNG files, this README and the manifest; its paths are relative to this directory.

Local development paths and job timestamps remain visible as captured. Review them before public redistribution. These captures document a local development build, not a tagged release or an independent audit.
