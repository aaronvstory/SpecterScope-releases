# Changelog

All notable public releases and contract changes for SpecterScope are documented here.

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
