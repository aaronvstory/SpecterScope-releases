# Changelog

All notable public releases and contract changes for SpecterScope are documented here.

## v1.1.0

- Unsigned iOS IPA: `SpecterScope-1.1.0-unsigned.ipa` (SHA-256 `9c6c4f5ad4d09a119fea0cd3284814e64b975f3a3592ff2df512ed1011550141`).
- RootHide Sileo package: `com.specterscope.harness_1.1.0_iphoneos-arm64e.deb` (SHA-256 `61caecd51897d7b458ab8cede8dea5f401df8c3396b7dcc799342d69d5f3e457`, included in GitHub Release and Sileo feed).
- Verified package identity `com.specterscope.harness`, architecture `iphoneos-arm64e`, Mach-O slices `arm64`, signing expectation `unsigned`.

## v1.0.0

- Unsigned iOS IPA: `SpecterScope-1.0.0-unsigned.ipa` (SHA-256 `0ca27a610cd87c165a292f0c1ff0b99ebf1879f8b8131f6376d33cad8176ef2c`).
- RootHide Sileo package: `com.specterscope.harness_1.0.0_iphoneos-arm64e.deb` (SHA-256 `1da0517ad4bed31a6342c5f92210319222bc31d98d665e9a14bbe878fbd32876`, included in GitHub Release and Sileo feed).
- Verified package identity `com.specterscope.harness`, architecture `iphoneos-arm64e`, Mach-O slices `arm64`, signing expectation `unsigned`.

## [Unreleased] - 1.0.0 release candidate

### Added
- **SpecterScope iOS app (iOS 16+):**
  - Guided physical-camera capture using public Apple APIs only (`AVFoundation`, `CoreMotion`, `Vision`, `ImageIO`, `CryptoKit`, `DeviceCheck`, `SwiftUI`, `UIKit`, `Network`).
  - Multi-stream capture (`preview`, `analysis`, `still`, optional `still_raw` DNG, optional exposure probe and rear cross-check) with zero network access or external accounts.
  - Registered mode toggles (`doc_selfie`, `selfie_only`) defaulting ON with atomic readback verification.
  - Structured session bundle export (`capture.json`, `report_local.html`, `manifest.json`, `evidence/*.jpg`).
- **Offline verification CLI (`report v2.0.0`, `capture v1.1.0`):**
  - 157 deterministic baseline checks across 6 sections (`APP`, `CAM`, `DOC`, `FACE`, `INFO`, `NFC`).
  - Zero-JS strict-CSP HTML reports with clickable `#ev-*` evidence links and physical-camera telemetry.
  - Redacted, zero-base64 `--ai-json` digests and `--md` briefs for automated triage.
  - Deterministic `compare` (before/after regression and coverage-drop diffs) and `summarize` (deduplicated batch aggregation) commands.
  - `list-modes`, `list-checks`, `toggles`, and `validate` commands with predictable exit codes (`0`, `1`, `2`).
- **Public documentation and scrubbed samples:**
  - Scrubbed synthetic report, AI digest, Markdown brief, and comparison outputs under `samples/`.
  - Complete agent CLI contract ([CLI-CONTRACT.md](CLI-CONTRACT.md)), Sileo and unsigned IPA install steps ([README.md](README.md)), and release checklist ([RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md)).

### Fixed
- Fixed duplicate root attributes in `assets/specterscope-logo.svg` so the vector asset parses cleanly in strict XML/SVG renderers.
