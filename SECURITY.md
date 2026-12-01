# Security policy

## Supported versions

No formal security support window or backport commitment is published. Report reproducible issues against the current default branch and include the affected version or commit. Do not infer security support from the presence of a downloadable build.

## Reporting vulnerabilities

Use the repository's [Security tab](https://github.com/jeremylongworth-source/Flux/security) and private vulnerability reporting if available. If private reporting is unavailable, open a minimal public issue requesting a private reporting channel, with no vulnerability details, credentials or sensitive data. Await maintainer guidance before sharing sensitive material. No response-time guarantee is established.

## Product-specific risks

Treat inventory CSV/TSV files, mapping profiles, excluded-record artifacts and exported requests as untrusted input. Use synthetic data when reporting parsing, record validation, exclusion or lineage defects.

Use only systems and data you are authorized to test. A security report should include a sanitized reproduction, impact and affected version once a private channel is established.
