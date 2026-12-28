# SpecterScope public release checklist

Verify every item below before tagging a release on `SpecterScope-releases` or promoting a package to the Sileo feed.

## 1. Public repository boundary and privacy checks

- [ ] Confirm only the exact two allowlisted public verifier paths exist outside docs, assets, and scrubbed samples:
  - `.github/workflows/verify-release.yml` (read-only `contents: read`, zero repository secrets or private-source PATs; explicitly no `build-from-private-source.yml`).
  - `scripts/verify_ios_packages.py` (standalone stdlib package and public-repo verifier).
- [ ] Confirm zero private source, build, or config files exist anywhere else in `SpecterScope-releases` (no other `.github/` workflows, no other `.py`, no `.swift`, `.sh`, `.pbxproj`, `engine/`, `ios/`, `handover/`, `packaging/`, `.env`, or symlinks).
- [ ] Confirm zero OS usernames, local home paths, device UDIDs, private IPv4 addresses, credentials, or real face/document captures appear anywhere in docs, assets, or samples.
- [ ] Confirm PNG assets contain zero text/EXIF metadata chunks (`tEXt`, `iTXt`, `zTXt`, `eXIf`), all SVGs parse cleanly as strict XML, and all relative Markdown links resolve to existing files inside the repo.
- [ ] Confirm sample HTML reports enforce zero-JS CSP (`default-src 'none'`) and contain zero `<script>` tags, and sample AI digests contain zero base64 image blobs and redact document PII fields.
- [ ] Run the public hygiene gate and confirm exit `0`:
  ```bash
  python3 scripts/verify_ios_packages.py --check-public-repo .
  ```

## 2. Schema and CLI verification

- [ ] Regenerate `samples/` from the scrubbed synthetic baseline fixture and confirm deterministic match:
  - `samples/sample_report.json` (`report v2.0.0`, 157 checks, 6 sections)
  - `samples/sample_digest.ai.json` (`ai_digest v2.0.0`, zero base64)
  - `samples/sample_brief.md`
  - `samples/sample_report.html`
  - `samples/sample_comparison.html` and `samples/sample_comparison.md`
- [ ] Verify CLI exit codes (`0`/`1`/`2`) across `check`, `compare`, `summarize`, `list-modes`, `list-checks`, `toggles`, and `validate`.
- [ ] Verify mode toggles (`doc_selfie`, `selfie_only`) default ON with atomic readback verification.

## 3. Release artifacts, signing policy, and checksums

- [ ] **Unsigned IPA (required on every GitHub Release):** attach `SpecterScope-<version>-unsigned.ipa` (`Payload/SpecterScope.app/SpecterScope`, `CFBundleExecutable=SpecterScope`, `CFBundleName=SpecterScope`, `UIRequiresFullScreen=true`, opaque metadata-free RGB icon PNGs, strictly unsigned with no `_CodeSignature`, no `LC_CODE_SIGNATURE`, and no legacy `CaptureIntegrity.app`) and `SHA256SUMS.txt` on strict semver tag `v<version>`.
- [ ] **RootHide `.deb` release policy (never unsigned):** `com.specterscope.harness_<version>_iphoneos-arm64e.deb` MUST be ad-hoc signed (`flags=0x2(adhoc)` + `LC_CODE_SIGNATURE` with XML+DER entitlements and verified `_CodeSignature/CodeResources`); unsigned `.deb` packages are rejected and never released. The `.deb` must use the jbroot-relative `./Applications/SpecterScope.app/SpecterScope` layout on the RootHide/jailbroken prefix (no `./var/jb` prefix and no legacy `CaptureIntegrity.app` inside the `.deb`), `root/root` tar ownership, `Depends: firmware (>= 16.0)`, `SileoDepiction` pointing to the `.json` depiction (no JSON `Depiction:` field), and executable `postinst`/`prerm`/`postrm` `uicache` scripts targeting `/Applications/SpecterScope.app` and `/var/jb/Applications/SpecterScope.app` (with bundle-ID fallback in `postrm`) without touching legacy bundles or invoking `rm`. Attach the `.deb` on GitHub Releases only when bundled alongside the unsigned `.ipa` (otherwise publish IPA-only on GitHub Releases and verify with `--ipa-only`) and distribute `.deb` packages via the SpecterCam Sileo feed once staged.
- [ ] Run full offline package verification and checksum validation:
  ```bash
  shasum -a 256 -c SHA256SUMS.txt
  python3 scripts/verify_ios_packages.py --dist ./release-assets --version <version>
  # Add --ipa-only when verifying an IPA-only GitHub Release (forbids .deb in dist and SHA256SUMS.txt)
  ```
- [ ] Confirm `CHANGELOG.md` and `README.md` reflect the exact release version and schema versions.

## 4. Sileo feed verification (RootHide `arm64e`, once staged)

- [ ] Verify `com.specterscope.harness` appears in `https://spectercam-repo.vercel.app/Packages` with matching SHA-256 and valid `Release` checksums.
- [ ] Verify depiction (`depictions/com.specterscope.harness.json`) and icon (`icons/com.specterscope.harness.png`) load cleanly.
- [ ] Smoke-test Sileo install, Home Screen icon registration (`uicache` on `/Applications/SpecterScope.app` and `/var/jb/Applications/SpecterScope.app`), capture export (`Documents/CaptureIntegrity`), and uninstall on an iOS 16+ RootHide test device.
