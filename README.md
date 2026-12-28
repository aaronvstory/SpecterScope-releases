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

Release packages are built in the private source repository on macOS Xcode runners (never on public runners) and published here under [GitHub Releases](https://github.com/aaronvstory/SpecterScope-releases/releases).

### Jailbroken iOS 16+ via Sileo (RootHide `arm64e`, once staged)

Package ID: `com.specterscope.harness` (Section: `Utilities`, `Depends: firmware (>= 16.0)`). Distributed as an ad-hoc signed RootHide `.deb` (`com.specterscope.harness_<version>_iphoneos-arm64e.deb`) using the jbroot-relative `./Applications/SpecterScope.app` layout (`CFBundleExecutable=SpecterScope`, `CFBundleIdentifier=com.specterscope.harness`) on the RootHide/jailbroken prefix (unsigned `.deb` packages are rejected by release verification):

1. Open Sileo on your iPhone and add the repository `https://spectercam-repo.vercel.app` (or tap **Add to Sileo** on the repo landing page).
2. Refresh sources, search for **SpecterScope** (`com.specterscope.harness`), and tap **Get** -> **Confirm**.
3. The package unpacks `./Applications/SpecterScope.app` onto the RootHide/jailbroken prefix and registers `/Applications/SpecterScope.app` and `/var/jb/Applications/SpecterScope.app` via `uicache` hooks (`postinst`/`prerm`/`postrm`). No userspace reboot is required because SpecterScope uses public Apple APIs only with zero tweak injection.
4. Open **SpecterScope**, allow Camera and Motion access when prompted, confirm modes under **Registered modes** default ON with verified readback, and start a capture. Exported captures and local HTML reports live in `Documents/CaptureIntegrity` (accessible in the iOS Files app under **On My iPhone -> SpecterScope** or via Share/AirDrop).
5. Remove cleanly from Sileo at any time (`prerm`/`postrm` unregister the app icon via `uicache`).

### Unsigned IPA (iOS 16+ via TrollStore, AltStore, or SideStore)

Every GitHub Release attaches `SpecterScope-<version>-unsigned.ipa` (`Payload/SpecterScope.app`, `CFBundleExecutable=SpecterScope`, `CFBundleIdentifier=com.specterscope.harness`, strictly unsigned with no `_CodeSignature` or `LC_CODE_SIGNATURE`) and `SHA256SUMS.txt`, and may optionally include the ad-hoc signed RootHide `com.specterscope.harness_<version>_iphoneos-arm64e.deb`:

1. Download `SpecterScope-<version>-unsigned.ipa` and `SHA256SUMS.txt`.
2. Verify checksums and run the full offline structural, Mach-O, plist, layout, and PII audit before installing:
   ```bash
   shasum -a 256 -c SHA256SUMS.txt
   python3 scripts/verify_ios_packages.py --dist ./release-assets --version <version> --ipa-only
   ```
   (Omit `--ipa-only` when verifying a release directory that includes both the unsigned `.ipa` and the ad-hoc signed RootHide `.deb`.)
3. Install the unsigned `.ipa` using TrollStore (permanent local install on supported iOS versions), AltStore, SideStore, Sideloadly, or re-sign with your own Apple Developer certificate.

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

### Exit code contract

| Command | Exit `0` | Exit `1` | Exit `2` |
|---|---|---|---|
| `check` | `PASSED` or `NEEDS_REVIEW` | `FAILED` | Invalid input, output collision, or evaluation error |
| `compare` | `UNCHANGED` or `IMPROVED` | `REGRESSED` or `MIXED` | Invalid input or output collision |
| `summarize` | Valid batch with zero `FAILED`/`ERROR` sessions | Valid batch containing `FAILED` sessions | Missing path, empty batch, parse errors, or `ERROR` verdict |
| `toggles` | Readback verified | n/a | Unknown mode, corrupt store, or unverified readback |

## Privacy and public repository boundary

- This repository distributes documentation, scrubbed sample outputs, visual assets, and signed-off release packages only. Private Swift/Python source, packaging scripts, Xcode build logs, and PATs remain strictly inside the private source repository.
- Only two public verification paths are allowlisted here: `.github/workflows/verify-release.yml` (read-only `contents: read`, zero secrets) and `scripts/verify_ios_packages.py` (standalone stdlib verifier). Workflows such as `build-from-private-source.yml` and all other `.github/` or source/build files are rejected by repository hygiene checks.
- All camera, IMU, touch, and evaluation data stays strictly on-device or in local offline directories.
- No telemetry, no cloud accounts, and no network APIs (`URLSession`, `NWConnection`, and `WKWebView` are disallowed and verified by static audit).
- AI exports (`--ai-json` and `--md`) automatically strip base64 image payloads and redact document PII fields (dates of birth, AAMVA names/IDs, raw barcode strings).
