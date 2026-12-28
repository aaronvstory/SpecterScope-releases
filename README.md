# SpecterScope

First-party iOS camera capture integrity harness, offline verification engine, and agent-friendly reporting CLI. Uses public Apple frameworks only with zero external accounts or network uploads.

<p align="center">
  <img src="assets/specterscope-icon-1024.png" alt="SpecterScope golden viewfinder and ghost mascot icon" width="128" />
</p>

## What SpecterScope does

- **Guided on-device capture (iOS 16+):** Records multi-stream camera outputs (`preview`, `analysis`, `still`, optional `still_raw`), CoreMotion IMU telemetry, exposure/EXIF metadata, and optional rear cross-check frames via public Apple APIs (`AVFoundation`, `CoreMotion`, `Vision`, `ImageIO`, `CryptoKit`, `DeviceCheck`).
- **157 deterministic offline checks:** Evaluates captured sessions across 6 sections (`APP`, `CAM`, `DOC`, `FACE`, `INFO`, `NFC`) with no external network calls.
- **Self-contained offline reports:** Produces zero-JS strict-CSP HTML reports with per-section breakdowns, clickable `#ev-*` evidence links, full JSON v2.0 payloads, deterministic before/after comparisons, and multi-session batch dashboards.
- **Agent-native CLI and AI exports:** Emits compact, zero-base64, PII-redacted `--ai-json` digests and `--md` briefs with predictable exit codes (`0` passed, `1` failed/regressed, `2` invalid input or parse error).
- **Extensible mode registry:** Ships with `doc_selfie` and `selfie_only` baseline modes behind atomic, readback-verified persistent toggles (default ON). Additional capture or QA modes plug in cleanly via `ModeRegistry` / `CaptureModeRegistry`.

## Offline report preview

Rendered directly from the scrubbed synthetic baseline fixture (`samples/sample_report.html`):

![SpecterScope offline HTML report preview](assets/report-preview.png)

## Scrubbed sample outputs

All files under `samples/` are generated from the scrubbed synthetic fixture (zero real faces, zero device IDs, zero credentials):

- [samples/sample_report.html](samples/sample_report.html): Self-contained zero-JS HTML report (`report v2.0.0`).
- [samples/sample_digest.ai.json](samples/sample_digest.ai.json): Compact, PII-redacted JSON digest for automated triage and coding agents.
- [samples/sample_brief.md](samples/sample_brief.md): Concise Markdown summary with section counts and prioritized findings.
- [samples/sample_comparison.html](samples/sample_comparison.html) and [samples/sample_comparison.md](samples/sample_comparison.md): Deterministic before/after comparison views.
- [samples/sample_report.json](samples/sample_report.json): Full machine-readable v2.0.0 report payload.

## Agentic CLI contract

Run SpecterScope from any local checkout or automation pipeline with deterministic exit codes:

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

# 4. Inspect registered modes, checks, and persistent toggles
python3 -m integrity list-modes --json
python3 -m integrity list-checks --family CAM --json
python3 -m integrity toggles --json
```

### Exit code contract

| Command | Exit `0` | Exit `1` | Exit `2` |
|---|---|---|---|
| `check` | `PASSED` or `NEEDS_REVIEW` | `FAILED` | Invalid input, output collision, or evaluation error |
| `compare` | `UNCHANGED` or `IMPROVED` | `REGRESSED` or `MIXED` | Invalid input or output collision |
| `summarize` | Valid batch with zero `FAILED`/`ERROR` sessions | Valid batch containing `FAILED` sessions | Missing path, empty batch, parse errors, or `ERROR` verdict |
| `toggles` | Readback verified | — | Unknown mode, corrupt store, or unverified readback |

## Installation

### iOS app

Release packages are built in the private source repository on macOS Xcode runners (never on public runners) and published here under [GitHub Releases](https://github.com/aaronvstory/SpecterScope-releases/releases):

- **Unsigned IPA (`SpecterScope-<version>-unsigned.ipa`):** Install via TrollStore (permanent local install on supported iOS versions), AltStore, SideStore, Sideloadly, or re-sign with your own Apple Developer certificate on iOS 16+.
- **Jailbroken RootHide (`.deb`):** `com.specterscope.harness_<version>_iphoneos-arm64e.deb` (RootHide jbroot-relative `./Applications/CaptureIntegrity.app` layout, ad-hoc signed with `uicache` hooks), distributed via the SpecterCam Sileo feed (`https://spectercam-repo.vercel.app`) once staged alongside the repository package index. No userspace reboot is required because SpecterScope uses public Apple APIs only with zero tweak injection.
- **Exported reports on-device:** Saved captures and local HTML reports live in `Documents/CaptureIntegrity` and are accessible directly in the iOS Files app ("On My iPhone -> SpecterScope") or via AirDrop/Share.

### Verifying release artifacts

Every release includes `SHA256SUMS.txt`. Verify downloaded packages locally before installing:

```bash
# Quick checksum check
shasum -a 256 -c SHA256SUMS.txt

# Full offline structural, Mach-O, plist, layout, and PII audit
python3 scripts/verify_ios_packages.py --dist ./release-assets --version 1.0.0
# Add --ipa-only when verifying an IPA-only GitHub Release
```

### Offline Python engine

Requires Python 3.9+, `numpy`, and `Pillow` (plus `pytest` for running the test suite).

## Public repository boundary

- Private Swift/Python source, packaging scripts, Xcode build logs, and repository PATs remain strictly inside the private source repository and never enter `SpecterScope-releases`.
- Only two automation/verification paths are allowlisted here: `.github/workflows/verify-release.yml` (read-only `contents: read`, zero secrets) and `scripts/verify_ios_packages.py` (standalone stdlib verifier). Any other `.github/` workflow or source/build file is rejected by repository hygiene checks and release publication gates.

## Privacy and scope

- All camera, IMU, touch, and evaluation data stays strictly on-device or in local offline directories.
- No telemetry, no cloud accounts, and no network APIs (`URLSession`, `NWConnection`, `WKWebView` are banned and verified by static audit).
- AI exports (`--ai-json` and `--md`) automatically strip base64 image payloads and redact document PII fields (dates of birth, AAMVA names/IDs, raw barcode strings).
