# SpecterScope Comparison Summary

- **Assessment:** `UNCHANGED` (schema `v2.0.0`)
- **Before:** `sample_capture` (`sample-session-0001`) — `FAILED`, risk `100/100`
- **After:** `sample_capture` (`sample-session-0001`) — `FAILED`, risk `100/100` (`+0`)
- **Transitions:** `0` regressions · `0` improvements · `0` coverage drops · `0` total changes

## Per-Section Deltas

| Section | Before | After | Pass Delta | Warn Delta | Fail Delta | Skip Delta |
|---|---|---|---:|---:|---:|---:|
| `APP` (App & Environment) | `FAIL` | `FAIL` | +0 | +0 | +0 | +0 |
| `CAM` (Camera & Streams) | `FAIL` | `FAIL` | +0 | +0 | +0 | +0 |
| `DOC` (Document Capture) | `PASS` | `PASS` | +0 | +0 | +0 | +0 |
| `FACE` (Face & Motion) | `FAIL` | `FAIL` | +0 | +0 | +0 | +0 |
| `INFO` (Informational) | `PASS` | `PASS` | +0 | +0 | +0 | +0 |
| `NFC` (NFC Chip) | `SKIP` | `SKIP` | +0 | +0 | +0 | +0 |

## Regressions (0)

None.

## Improvements (0)

None.

## Machine-Readable Comparison Digest

```json
{
  "assessment": "UNCHANGED",
  "counts_delta": {
    "evaluated": 0,
    "failed": 0,
    "no_data": 0,
    "passed": 0,
    "warned": 0
  },
  "coverage_drop_codes": [],
  "harness": "SpecterScope",
  "improvement_codes": [],
  "regression_codes": [],
  "report_type": "comparison_digest",
  "risk_delta": 0,
  "schema_version": "2.0.0",
  "telemetry_deltas": {
    "drop_rate_pct": {
      "after": 0.0,
      "before": 0.0,
      "delta": 0.0
    },
    "imu_total_samples": {
      "after": 15,
      "before": 15,
      "delta": 0
    },
    "median_analysis_fps": {
      "after": 21.09,
      "before": 21.09,
      "delta": 0.0
    },
    "median_luma_mean": {
      "after": 110.36,
      "before": 110.36,
      "delta": 0.0
    },
    "median_sharpness_p75": {
      "after": 55.0,
      "before": 55.0,
      "delta": 0.0
    },
    "total_drops": {
      "after": 0,
      "before": 0,
      "delta": 0
    },
    "total_frames": {
      "after": 1371,
      "before": 1371,
      "delta": 0
    }
  },
  "verdict_shift": "FAILED -> FAILED"
}
```
