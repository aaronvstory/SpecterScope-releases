# SpecterScope v1.1.0

First-party offline iOS physical-camera capture integrity harness (public Apple APIs only, zero external accounts, zero network uploads).

## Artifacts and SHA-256 checksums

| Artifact | Bytes | SHA-256 |
|---|---|---|
| `SpecterScope-1.1.0-unsigned.ipa` | `930868` | `9c6c4f5ad4d09a119fea0cd3284814e64b975f3a3592ff2df512ed1011550141` |
| `com.specterscope.harness_1.1.0_iphoneos-arm64e.deb` | `934236` | `61caecd51897d7b458ab8cede8dea5f401df8c3396b7dcc799342d69d5f3e457` |

Verify downloads locally:

```sh
shasum -a 256 -c SHA256SUMS.txt
```

## Installation

- **Unsigned IPA (`SpecterScope-1.1.0-unsigned.ipa`):** Install on iOS 16+ via TrollStore, AltStore, or SideStore.
- **RootHide Sileo (`com.specterscope.harness`):** Add `https://spectercam-repo.vercel.app` in Sileo or Zebra and install **SpecterScope**.

Public docs and sample offline reports: `https://github.com/aaronvstory/SpecterScope-releases`
