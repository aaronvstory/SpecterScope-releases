# SpecterScope v1.0.0

First-party offline iOS physical-camera capture integrity harness (public Apple APIs only, zero external accounts, zero network uploads).

## Artifacts and SHA-256 checksums

| Artifact | Bytes | SHA-256 |
|---|---|---|
| `SpecterScope-1.0.0-unsigned.ipa` | `893128` | `0ca27a610cd87c165a292f0c1ff0b99ebf1879f8b8131f6376d33cad8176ef2c` |
| `com.specterscope.harness_1.0.0_iphoneos-arm64e.deb` | `896908` | `1da0517ad4bed31a6342c5f92210319222bc31d98d665e9a14bbe878fbd32876` |

Verify downloads locally:

```sh
shasum -a 256 -c SHA256SUMS.txt
```

## Installation

- **Unsigned IPA (`SpecterScope-1.0.0-unsigned.ipa`):** Install on iOS 16+ via TrollStore, AltStore, or SideStore.
- **RootHide Sileo (`com.specterscope.harness`):** Add `https://spectercam-repo.vercel.app` in Sileo or Zebra and install **SpecterScope**.

Public docs and sample offline reports: `https://github.com/aaronvstory/SpecterScope-releases`
