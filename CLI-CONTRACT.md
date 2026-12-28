# SpecterScope agent CLI and JSON contract

Machine-readable specification for automating SpecterScope offline from coding agents, QA scripts, and local pipelines.

## Invocation and guarantees

```bash
python3 -m integrity <subcommand> [options]
```

- **Offline and deterministic:** Zero network calls, zero randomness, UTF-8 LF output.
- **Atomic writes:** Report and toggle files write atomically (`fsync` + rename). Output paths must be distinct and cannot overwrite an input file (exit `2`).
- **Schema versions:** Capture JSON `v1.1.0` (backward-compatible with `v1.0.0`); report, AI digest, comparison, and aggregate JSON `v2.0.0`.

## Exit code contract

| Subcommand | Exit `0` | Exit `1` | Exit `2` |
|---|---|---|---|
| `check <capture.json>` | `PASSED` or `NEEDS_REVIEW` | `FAILED` | Invalid input, output collision, or `ERROR` verdict |
| `compare <before> <after>` | `UNCHANGED` or `IMPROVED` | `REGRESSED` or `MIXED` | Invalid input or output collision |
| `summarize <inputs...>` | Valid batch, 0 `FAILED`/`ERROR` sessions | Valid batch with >= 1 `FAILED` session | Missing path, empty batch, parse errors, or `ERROR` verdict |
| `list-modes [--json]` | Always | n/a | Invalid CLI arguments |
| `list-checks [--family FAM] [--json]` | Always | n/a | Invalid CLI arguments |
| `toggles [--file P] [--set M=on\|off] [--reset] [--json]` | All modes `readback_verified: true` | n/a | Unknown mode, corrupt store, or unverified readback |
| `validate <capture.json>` | Valid capture (`v1.0` or `v1.1`) | n/a | Invalid JSON or schema error |

## Core workflows and JSON shapes

### 1. Single-session check (`check`)

```bash
python3 -m integrity check capture.json \
  --json out/report.json \
  --out out/report.html \
  --ai-json out/report.ai.json \
  --md out/report.md
```

Optional inline regression check: pass `--compare-to baseline.json` with `--diff-json`, `--diff-out`, and `--diff-md`.
Optional scoping/tuning flags: `--thresholds <file>`, `--archive <file>`, `--toggles <file>`, `--toggle MODE=on|off`, `--suite <name>`, `--modes m1,m2`.

Compact `--ai-json` payload (see full scrubbed example in [samples/sample_digest.ai.json](samples/sample_digest.ai.json)):

```json
{
  "schema_version": "2.0.0",
  "report_type": "ai_digest",
  "harness": "SpecterScope",
  "triage_priority": "P0_BLOCKER",
  "session_id": "sample-session-0001",
  "flow": "DOCS_SELFIE",
  "doc_type": "DRIVER_LICENSE",
  "suite": "doc_selfie",
  "verdict": "FAILED",
  "result_code": "SV-FAIL-020",
  "risk": 100,
  "assurance": "partial",
  "totals": {
    "applicable": 157,
    "evaluated": 91,
    "passed": 78,
    "warned": 0,
    "failed": 10,
    "errored": 0,
    "skipped": 66
  },
  "sections": {
    "APP": { "status": "fail", "pass": 12, "warn": 0, "fail": 1, "error": 0, "skip": 14, "total": 27, "evidence_count": 0 },
    "CAM": { "status": "fail", "pass": 30, "warn": 0, "fail": 8, "error": 0, "skip": 11, "total": 49, "evidence_count": 24 }
  },
  "top_findings": [
    {
      "code": "SV-CAM-201",
      "family": "CAM",
      "class": "critical",
      "status": "fail",
      "shadow": false,
      "score": 100,
      "title": "Camera streams",
      "detail": "id_front clusters=2 leak=['still'] maxMAD=28.9",
      "rule": "cluster streams by 64x64 luma (MAD <= 4); fail if >1 cluster or leak streams.",
      "inputs": "steps[].streams, divergence",
      "hint": "Do not use other camera apps during the check.",
      "evidence_ids": ["ev-id_front-still", "ev-id_front-preview"],
      "metrics": {}
    }
  ],
  "actionable_count": 10,
  "telemetry": {
    "step_count": 3,
    "stream_count": 18,
    "total_frames": 1371,
    "total_drops": 0,
    "drop_rate_pct": 0.0,
    "median_analysis_fps": 21.09,
    "fps_source": "analysis",
    "median_sharpness_p75": 55.0,
    "imu_total_samples": 15
  },
  "evidence_manifest": [
    {
      "evidence_id": "ev-id_front-still",
      "kind": "stream",
      "step": "id_front",
      "stream_id": "still",
      "resolution": "4080x3072",
      "sha8": "423fcc8a",
      "has_thumbnail": false
    }
  ]
}
```

Triage priority mapping: `FAILED` -> `P0_BLOCKER`, `ERROR` -> `P0_ERROR`, `NEEDS_REVIEW` -> `P1_REVIEW`, `PASSED` -> `P2_CLEAN`.

Full `--json` payload (see [samples/sample_report.json](samples/sample_report.json)) includes `harness`, `suite`, `summary`, `sections` (ordered list of all 6 families), `findings`, `shadows`, `checks` (157 rows), `mode_toggles`, `custom_modes`, `telemetry`, `evidence`, `capture`, and `ai_digest`.

### 2. Before/after comparison (`compare`)

```bash
python3 -m integrity compare baseline.json candidate.json \
  --json out/diff.json \
  --out out/diff.html \
  --md out/diff.md
```

Accepts raw captures or generated report JSONs. Any transition from an evaluated status (`pass`, `warn`, `fail`, `error`) to `skip`/`disabled` is tracked in `coverage_drops` and marks the comparison `REGRESSED` (exit `1`). See [samples/sample_comparison.md](samples/sample_comparison.md).

`ai_digest` inside comparison JSON:

```json
{
  "schema_version": "2.0.0",
  "report_type": "comparison_digest",
  "harness": "SpecterScope",
  "assessment": "UNCHANGED",
  "verdict_shift": "FAILED -> FAILED",
  "risk_delta": 0,
  "counts_delta": { "evaluated": 0, "failed": 0, "no_data": 0, "passed": 0, "warned": 0 },
  "regression_codes": [],
  "improvement_codes": [],
  "coverage_drop_codes": [],
  "telemetry_deltas": {
    "median_analysis_fps": { "before": 21.09, "after": 21.09, "delta": 0.0 }
  }
}
```

### 3. Batch aggregation (`summarize`)

```bash
python3 -m integrity summarize sessions/ \
  --json out/summary.json \
  --out out/summary.html \
  --md out/summary.md
```

Recursively scans captures and reports, skips non-session sidecars (`manifest.json`, `toggles.json`, digests, comparisons, prior summaries), and deduplicates by `(session_id, flow)`.

`ai_digest` inside aggregate JSON:

```json
{
  "schema_version": "2.0.0",
  "report_type": "aggregate_digest",
  "harness": "SpecterScope",
  "session_count": 1,
  "error_count": 0,
  "verdict_counts": { "FAILED": 1 },
  "risk_stats": { "min": 100, "median": 100.0, "max": 100 },
  "telemetry_medians": { "analysis_fps": 21.09, "drop_rate_pct": 0.0, "sharpness_p75": 55.0 },
  "top_failing_checks": [
    { "code": "SV-APP-107", "title": "Screen input", "count": 1 }
  ]
}
```

### 4. Modes and persistent toggles (`list-modes`, `toggles`)

```bash
python3 -m integrity list-modes --json
python3 -m integrity toggles --json
python3 -m integrity toggles --set selfie_only=off --json
python3 -m integrity toggles --reset --json
```

`toggles --json` output:

```json
{
  "doc_selfie": {
    "mode_id": "doc_selfie",
    "title": "Document & Selfie",
    "enabled": true,
    "persisted_enabled": true,
    "readback_verified": true,
    "source": "default"
  },
  "selfie_only": {
    "mode_id": "selfie_only",
    "title": "Selfie Only",
    "enabled": true,
    "persisted_enabled": true,
    "readback_verified": true,
    "source": "default"
  }
}
```

Toggle guarantees:
- Built-in modes (`doc_selfie`, `selfie_only`) default **ON**.
- Reading defaults or evaluating incomplete/stale captures never rewrites saved toggle files.
- Writes persist atomically, re-read from disk, and report `readback_verified: true` only on exact match.
- Corrupt toggle stores surface `source: "corrupt"` and `readback_verified: false` (exit `2`) without silently overwriting until `--reset`.

## Redaction and security guarantees

- `--ai-json` and `--md` never embed base64 image payloads (`luma64_b64`, `jpeg_b64`, `crop_b64`).
- Document-sensitive checks (`SV-DOC-411`, `SV-DOC-412`, `SV-DOC-413`, `SV-DOC-417`, `SV-DOC-421`) automatically redact dates of birth, AAMVA fields (`DAQ`, `DCS`, `DAC`), raw barcode text, and raw metric dicts in AI exports.
- HTML reports enforce `Content-Security-Policy: default-src 'none'; img-src data:; style-src 'unsafe-inline'` with zero `<script>` tags.
