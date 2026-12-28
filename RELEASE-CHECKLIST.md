# SpecterScope public release checklist

Verify every item below before tagging a release on `SpecterScope-releases` or promoting a package to the Sileo feed.

## 1. Public boundary and privacy checks

- [ ] Confirm zero private source or build files exist in `SpecterScope-releases` (no `.py`, `.swift`, `.sh`, `.pbxproj`, `engine/`, `ios/`, `handover/`, `packaging/`, `.github/`, or `.env`).
- [ ] Confirm zero OS usernames, local home paths, device UDIDs, private IPv4 addresses, credentials, or real face/document captures appear anywhere in docs, assets, or samples.
- [ ] Confirm PNG assets contain zero text/EXIF metadata chunks (`tEXt`, `iTXt`, `zTXt`, `eXIf`) and all SVGs parse cleanly as strict XML.
- [ ] Confirm sample HTML reports enforce zero-JS CSP (`default-src 'none'`) and contain zero `<script>` tags.
- [ ] Confirm sample AI digests contain zero base64 image blobs and redact document PII fields.

## 2. Schema and CLI verification

- [ ] Regenerate `samples/` from the scrubbed synthetic baseline fixture and confirm deterministic match:
  - `samples/sample_report.json` (`report v2.0.0`, 157 checks, 6 sections)
  - `samples/sample_digest.ai.json` (`ai_digest v2.0.0`, zero base64)
  - `samples/sample_brief.md`
  - `samples/sample_report.html`
  - `samples/sample_comparison.html` and `samples/sample_comparison.md`
- [ ] Verify CLI exit codes (`0`/`1`/`2`) across `check`, `compare`, `summarize`, `list-modes`, `list-checks`, `toggles`, and `validate`.
- [ ] Verify mode toggles (`doc_selfie`, `selfie_only`) default ON with atomic readback verification.

## 3. Release artifacts and checksums

- [ ] Attach `SpecterScope-<version>-unsigned.ipa` and `SHA256SUMS.txt` to the GitHub Release tag `v<version>`.
- [ ] Verify `shasum -a 256 -c SHA256SUMS.txt` passes on downloaded assets.
- [ ] Confirm `CHANGELOG.md` and `README.md` reflect the exact release version and schema versions.

## 4. Sileo feed verification (RootHide `arm64e`, once staged)

- [ ] Verify `com.specterscope.harness` appears in `https://spectercam-repo.vercel.app/Packages` with matching SHA-256 and valid `Release` checksums.
- [ ] Verify depiction (`depictions/com.specterscope.harness.json`) and icon (`icons/com.specterscope.harness.png`) load cleanly.
- [ ] Smoke-test install, Home Screen icon registration (`uicache`), capture export, and uninstall on an iOS 16+ RootHide test device.
