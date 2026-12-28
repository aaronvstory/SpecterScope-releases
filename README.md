# SpecterScope

First-party iOS physical-camera capture integrity harness, offline verification engine, and agent-friendly reporting CLI. Uses public Apple frameworks only with zero external accounts or network uploads.

<p align="center">
  <img src="assets/specterscope-icon-1024.png" alt="SpecterScope golden viewfinder and ghost mascot icon" width="128" />
</p>

## What SpecterScope does

- **Guided on-device capture (iOS 16+):** Records multi-stream camera outputs (`preview`, `analysis`, `still`, optional `still_raw` DNG), CoreMotion IMU telemetry, exposure/EXIF metadata, and optional rear cross-check frames via public Apple APIs (`AVFoundation`, `CoreMotion`, `Vision`, `ImageIO`, `CryptoKit`, `DeviceCheck`).
- **157 deterministic offline checks:** Evaluates captured sessions across 6 sections (`APP`, `CAM`, `DOC`, `FACE`, `INFO`, `NFC`) with zero network calls.
- **Self-contained offline reports:** Produces zero-JS strict-CSP HTML reports with per-section breakdowns, clickable `#ev-*` evidence links, full JSON `v2.0.0` payloads, deterministic before/after comparisons, and multi-session batch dashboards.
- **Agent-native CLI and AI exports:** Emits compact, zero-base64, PII-redacted `--ai-json` digests and `--md` briefs with predictable exit codes (`0` passed, `1` failed/regressed, `2` invalid input or parse error).
- **Extensible mode registry:** Ships with `doc_selfie` and `selfie_only` baseline modes behind atomic, readback-verified persistent toggles (default ON). Additional QA modes plug in cleanly via the mode registry.

## Offline report preview

Rendered directly from the scrubbed synthetic baseline fixture (`samples/sample_report.html`):

![SpecterScope offline HTML report preview](assets/report-preview.png)

## Documentation and scrubbed samples

- [CLI-CONTRACT.md](CLI-CONTRACT.md): Agent-facing CLI commands, exit code matrix, JSON `v2.0.0` schema examples, toggle readback rules, and redaction guarantees.
- [CHANGELOG.md](CHANGELOG.md): Release notes and schema history.
- [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md): Release verification and artifact validation checklist.

All files under `samples/` are generated from a scrubbed synthetic fixture (zero real faces, zero device IDs, zero credentials):

- [samples/sample_report.html](samples/sample_report.html): Self-contained zero-JS HTML report (`report v2.0.0`).
- [samples/sample_digest.ai.json](samples/sample_digest.ai.json): Compact, PII-redacted JSON digest for automated triage and coding agents.
- [samples/sample_brief.md](samples/sample_brief.md): Concise Markdown summary with section counts and prioritized findings.
- [samples/sample_comparison.html](samples/sample_comparison.html) and [samples/sample_comparison.md](samples/sample_comparison.md): Deterministic before/after comparison views.
- [samples/sample_report.json](samples/sample_report.json): Full machine-readable `v2.0.0` report payload.

## Installation

### Jailbroken iOS 16+ via Sileo (RootHide `arm64e`, once staged)

Package ID: `com.specterscope.harness` (Section: `Utilities`). Available on the SpecterCam Sileo feed once staged alongside the repository index:

1. Open Sileo on your iPhone and add the repository `https://spectercam-repo.vercel.app` (or tap **Add to Sileo** on the repo landing page).
2. Refresh sources, search for **SpecterScope** (`com.specterscope.harness`), and tap **Get** -> **Confirm**.
3. The package registers `/var/jb/Applications/CaptureIntegrity.app` automatically via `uicache`. No userspace reboot is required (SpecterScope is a pure public-API app with no tweak injection).
4. Open **SpecterScope**, allow Camera and Motion access when prompted, confirm modes under **Registered modes** default ON with verified readback, and start a capture.
5. Remove cleanly from Sileo at any time (post-remove unregisters the app icon via `uicache`).

### Unsigned IPA (iOS 16+ via TrollStore, AltStore, or SideStore)

Release artifacts publish under [GitHub Releases](https://github.com/aaronvstory/SpecterScope-releases/releases):

1. Download `SpecterScope-<version>-unsigned.ipa` and `SHA256SUMS.txt`.
2. Verify the download checksum:
   ```bash
   shasum -a 256 -c SHA256SUMS.txt
   ```
3. Install the unsigned `.ipa` using TrollStore (permanent local install on supported iOS versions), AltStore, or SideStore.

### Offline Python verification CLI

Requires `numpy` and `Pillow` (plus `pytest` for tests). Direct CLI runs (`python3 -m integrity ...`) work on Python 3.9+ (including macOS system Python 3.9.6); editable/wheel installs via `pyproject.toml` target Python 3.11+.

## Quick CLI examples

See [CLI-CONTRACT.md](CLI-CONTRACT.md) for full schemas, flags, and JSON payloads:

```bash
# 1. Evaluate a capture and write HTML, JSON, compact AI digest, and Markdown brief
python3 -m integrity check capture.json \
  --json out/report.json \
  --out out/report.html \
  --ai-json out/report.ai.json \
  --md out/report.md

# 2. Compare two runs deterministically (exit 1 on REGRESSED or MIXED)
python3 -m integrity compare baseline.json candidate.json \
  --json out/diff.json \
  --out out/diff.html \
  --md out/diff.md

# 3. Aggregate a directory of captures or reports offline (auto-deduplicated)
python3 -m integrity summarize sessions/ \
  --json out/summary.json \
  --out out/summary.html \
  --md out/summary.md

# 4. Inspect registered modes, checks, and persistent toggles (default ON, readback verified)
python3 -m integrity list-modes --json
python3 -m integrity list-checks --family CAM --json
python3 -m integrity toggles --json
```

## Privacy and scope

- This repository distributes documentation, scrubbed sample outputs, visual assets, and signed-off release packages only. Source code stays in a separate private repository.
- All camera, IMU, touch, and evaluation data stays strictly on-device or in local offline directories.
- No telemetry, no cloud accounts, and no network APIs (`URLSession`, `NWConnection`, and `WKWebView` are disallowed and verified by static audit).
- AI exports (`--ai-json` and `--md`) automatically strip base64 image payloads and redact document PII fields (dates of birth, AAMVA names/IDs, raw barcode strings).
