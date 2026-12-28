# SpecterScope Camera QA Report

- **Verdict:** `FAILED` (P0_BLOCKER, risk `100/100`, assurance `partial`)
- **Session:** `sample-session-0001` | **Flow:** `DOCS_SELFIE` | **Suite:** `doc_selfie`
- **Schema:** report `v2.0.0` / capture `v1.0.0`
- **Checks:** `78` pass · `0` warn · `10` fail · `3` shadow · `0` error · `66` skip (`91/157` evaluated)

## Section Counts

| Section | Status | Pass | Warn | Fail | Error | Skip | Total | Evidence |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `APP` (App & Environment) | `FAIL` | 12 | 0 | 1 | 0 | 14 | 27 | 0 |
| `CAM` (Camera & Streams) | `FAIL` | 30 | 0 | 8 | 0 | 11 | 49 | 24 |
| `DOC` (Document Capture) | `PASS` | 18 | 0 | 0 | 0 | 13 | 31 | 15 |
| `FACE` (Face & Motion) | `FAIL` | 17 | 0 | 4 | 0 | 21 | 42 | 7 |
| `INFO` (Informational) | `PASS` | 1 | 0 | 0 | 0 | 2 | 3 | 0 |
| `NFC` (NFC Chip) | `SKIP` | 0 | 0 | 0 | 0 | 5 | 5 | 0 |

## Prioritized Findings (10)

- **`SV-APP-107` [FAIL · score 100] Screen input** (APP)
  - Observed: device_class=1 (non-physical/synthetic input)
  - Rule: touch events physical: device_class == 0, direct source, device_ids [-1], plausible pressure/radius.
  - Evidence: `ev-id_front-still`, `ev-id_back-still`, `ev-selfie-still`
- **`SV-CAM-201` [FAIL · score 100] Camera streams** (CAM)
  - Observed: id_front clusters=2 leak=['still'] maxMAD=28.9; id_back clusters=2 leak=['still'] maxMAD=36.0; selfie clusters=2 leak=['still'] maxMAD=33.6
  - Rule: cluster streams by 64x64 luma (MAD <= 4); fail if >1 cluster or leak streams.
  - Evidence: `ev-id_front-still`, `ev-id_front-preview`, `ev-id_front-analysis`, `ev-id_front-still_raw`
- **`SV-CAM-213` [FAIL · score 100] Capture time** (CAM)
  - Observed: id_front dt=2026:01:01 00:00:00 diff=30823011.0s; id_back dt=2026:01:01 00:00:00 diff=30823057.2s; selfie dt=2026:01:01 00:00:00 diff=30823094.5s
  - Rule: EXIF datetime within 5 s of captured_at_ms.
  - Evidence: `ev-id_front-exif`, `ev-id_back-exif`, `ev-selfie-exif`, `ev-id_front-still`
- **`SV-CAM-223` [FAIL · score 100] Image geometry** (CAM)
  - Observed: id_front still 4080x3072 != src 3072x4080; id_front still_container.original=false (4080x3072); id_back still 4080x3072 != src 3072x4080; id_back still_container.original=false (4080x3072); selfie still 3440x2448 != src 2448x3440
  - Rule: still dimensions == configured capture dimensions (within 1%).
  - Evidence: `ev-id_front-still`, `ev-id_front-preview`, `ev-id_front-analysis`, `ev-id_front-still_raw`
- **`SV-CAM-238` [FAIL · score 100] Frame pose** (CAM)
  - Observed: id_front exif_orient=1 still_rot=0 sensor_rot=90; id_back exif_orient=1 still_rot=0 sensor_rot=90; selfie exif_orient=1 still_rot=0 sensor_rot=270
  - Rule: still orientation tag matches sensor orientation; buffer not pre-rotated.
  - Evidence: `ev-id_front-exif`, `ev-id_back-exif`, `ev-selfie-exif`, `ev-id_front-still`
- **`SV-CAM-248` [FAIL · score 100] Face scale in buffers** (CAM)
  - Observed: id_front stream_scale={'preview': 1.0, 'analysis': 1.0, 'still': 1.77, 'video': 0.89}; selfie stream_scale={'preview': 1.0, 'analysis': 1.0, 'still': 1.87, 'video': 0.89}
  - Rule: face size relative to frame agrees across buffers (ratio 0.8-1.25).
  - Evidence: `ev-id_front-still`, `ev-id_front-preview`, `ev-id_front-analysis`, `ev-id_front-still_raw`
- **`SV-FACE-301` [FAIL · score 99] Device motion** (FACE)
  - Observed: selfie gyro_std=0.0003 accel_std=0.0014
  - Rule: gyro/accel std above threshold (gyro std >= 0.02 rad/s, accel std >= 0.05 m/s^2).
  - Evidence: `ev-selfie-imu`, `ev-selfie-still`, `ev-selfie-preview`, `ev-selfie-analysis`
- **`SV-FACE-327` [FAIL · score 95] Second camera** (FACE)
  - Observed: rear camera detected face n=1 during selfie
  - Rule: rear frame at selfie shows different scene (MAD >= 15; not same face).
  - Evidence: `ev-selfie-still`, `ev-selfie-preview`, `ev-selfie-analysis`, `ev-selfie-still_raw`
- **`SV-CAM-203` [FAIL · score 93] Still vs stream** (CAM)
  - Observed: id_front mad=28.9 (rot=90); id_back mad=36.0 (rot=90); selfie mad=33.6 (rot=90)
  - Rule: MAD(still luma64, analysis luma64) <= 12 pass; 12-20 warn; >20 fail.
  - Evidence: `ev-id_front-still`, `ev-id_front-preview`, `ev-id_front-analysis`, `ev-id_front-still_raw`
- **`SV-FACE-307` [FAIL · score 90] Face motion** (FACE)
  - Observed: selfie cap_seen=0.00 head_seen=1.00 (no ISP face trajectory)
  - Rule: face centre tracks optical flow over step (corr >= 0.5).
  - Evidence: `ev-selfie-still`, `ev-selfie-preview`, `ev-selfie-analysis`, `ev-selfie-still_raw`

## Telemetry & Evidence

- Steps: `3` | Streams: `18` | Frames: `1371` | Drops: `0` (`0.0%`)
- Median analysis FPS: `21.09 fps` | Median sharpness p75: `55.0` | IMU samples: `15`
- Indexed evidence items: `27`

## Machine-Readable Digest (JSON)

```json
{
  "actionable_count": 10,
  "assurance": "partial",
  "doc_type": "DRIVER_LICENSE",
  "evidence_manifest": [
    {
      "evidence_id": "ev-id_front-preview",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "1200x1600",
      "sha8": "06f7d39d",
      "step": "id_front",
      "stream_id": "preview"
    },
    {
      "evidence_id": "ev-id_front-analysis",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "640x480",
      "sha8": "af581d17",
      "step": "id_front",
      "stream_id": "analysis"
    },
    {
      "evidence_id": "ev-id_front-still",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "4080x3072",
      "sha8": "423fcc8a",
      "step": "id_front",
      "stream_id": "still"
    },
    {
      "evidence_id": "ev-id_front-still_raw",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "510x384",
      "sha8": "c6dfaa50",
      "step": "id_front",
      "stream_id": "still_raw"
    },
    {
      "evidence_id": "ev-id_front-postview",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "",
      "sha8": "--------",
      "step": "id_front",
      "stream_id": "postview"
    },
    {
      "evidence_id": "ev-id_front-video",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "480x720",
      "sha8": "5b3977ea",
      "step": "id_front",
      "stream_id": "video"
    },
    {
      "evidence_id": "ev-id_front-exif",
      "has_thumbnail": false,
      "kind": "exif",
      "resolution": "",
      "sha8": "",
      "step": "id_front",
      "stream_id": "exif"
    },
    {
      "evidence_id": "ev-id_front-imu",
      "has_thumbnail": false,
      "kind": "imu",
      "resolution": "",
      "sha8": "",
      "step": "id_front",
      "stream_id": "imu"
    },
    {
      "evidence_id": "ev-id_front-ocr",
      "has_thumbnail": false,
      "kind": "ocr",
      "resolution": "",
      "sha8": "",
      "step": "id_front",
      "stream_id": "ocr"
    },
    {
      "evidence_id": "ev-id_back-preview",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "1200x1600",
      "sha8": "c828b308",
      "step": "id_back",
      "stream_id": "preview"
    },
    {
      "evidence_id": "ev-id_back-analysis",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "640x480",
      "sha8": "1a1191ee",
      "step": "id_back",
      "stream_id": "analysis"
    },
    {
      "evidence_id": "ev-id_back-still",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "4080x3072",
      "sha8": "95c1df94",
      "step": "id_back",
      "stream_id": "still"
    },
    {
      "evidence_id": "ev-id_back-still_raw",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "510x384",
      "sha8": "aca091cf",
      "step": "id_back",
      "stream_id": "still_raw"
    },
    {
      "evidence_id": "ev-id_back-postview",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "",
      "sha8": "--------",
      "step": "id_back",
      "stream_id": "postview"
    },
    {
      "evidence_id": "ev-id_back-video",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "480x720",
      "sha8": "b4f05e5f",
      "step": "id_back",
      "stream_id": "video"
    },
    {
      "evidence_id": "ev-id_back-exif",
      "has_thumbnail": false,
      "kind": "exif",
      "resolution": "",
      "sha8": "",
      "step": "id_back",
      "stream_id": "exif"
    },
    {
      "evidence_id": "ev-id_back-imu",
      "has_thumbnail": false,
      "kind": "imu",
      "resolution": "",
      "sha8": "",
      "step": "id_back",
      "stream_id": "imu"
    },
    {
      "evidence_id": "ev-id_back-ocr",
      "has_thumbnail": false,
      "kind": "ocr",
      "resolution": "",
      "sha8": "",
      "step": "id_back",
      "stream_id": "ocr"
    },
    {
      "evidence_id": "ev-id_back-barcodes",
      "has_thumbnail": false,
      "kind": "barcode",
      "resolution": "",
      "sha8": "",
      "step": "id_back",
      "stream_id": "barcodes"
    },
    {
      "evidence_id": "ev-selfie-preview",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "1200x1600",
      "sha8": "13a881af",
      "step": "selfie",
      "stream_id": "preview"
    },
    {
      "evidence_id": "ev-selfie-analysis",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "640x480",
      "sha8": "57855199",
      "step": "selfie",
      "stream_id": "analysis"
    },
    {
      "evidence_id": "ev-selfie-still",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "3440x2448",
      "sha8": "091f31dd",
      "step": "selfie",
      "stream_id": "still"
    },
    {
      "evidence_id": "ev-selfie-still_raw",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "573x408",
      "sha8": "0b7ca808",
      "step": "selfie",
      "stream_id": "still_raw"
    },
    {
      "evidence_id": "ev-selfie-postview",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "",
      "sha8": "--------",
      "step": "selfie",
      "stream_id": "postview"
    },
    {
      "evidence_id": "ev-selfie-video",
      "has_thumbnail": false,
      "kind": "stream",
      "resolution": "480x720",
      "sha8": "06ac6e5f",
      "step": "selfie",
      "stream_id": "video"
    },
    {
      "evidence_id": "ev-selfie-exif",
      "has_thumbnail": false,
      "kind": "exif",
      "resolution": "",
      "sha8": "",
      "step": "selfie",
      "stream_id": "exif"
    },
    {
      "evidence_id": "ev-selfie-imu",
      "has_thumbnail": false,
      "kind": "imu",
      "resolution": "",
      "sha8": "",
      "step": "selfie",
      "stream_id": "imu"
    }
  ],
  "flow": "DOCS_SELFIE",
  "harness": "SpecterScope",
  "report_type": "ai_digest",
  "result_code": "SV-FAIL-020",
  "risk": 100,
  "schema_version": "2.0.0",
  "sections": {
    "APP": {
      "error": 0,
      "evidence_count": 0,
      "fail": 1,
      "pass": 12,
      "skip": 14,
      "status": "fail",
      "total": 27,
      "warn": 0
    },
    "CAM": {
      "error": 0,
      "evidence_count": 24,
      "fail": 8,
      "pass": 30,
      "skip": 11,
      "status": "fail",
      "total": 49,
      "warn": 0
    },
    "DOC": {
      "error": 0,
      "evidence_count": 15,
      "fail": 0,
      "pass": 18,
      "skip": 13,
      "status": "pass",
      "total": 31,
      "warn": 0
    },
    "FACE": {
      "error": 0,
      "evidence_count": 7,
      "fail": 4,
      "pass": 17,
      "skip": 21,
      "status": "fail",
      "total": 42,
      "warn": 0
    },
    "INFO": {
      "error": 0,
      "evidence_count": 0,
      "fail": 0,
      "pass": 1,
      "skip": 2,
      "status": "pass",
      "total": 3,
      "warn": 0
    },
    "NFC": {
      "error": 0,
      "evidence_count": 0,
      "fail": 0,
      "pass": 0,
      "skip": 5,
      "status": "skip",
      "total": 5,
      "warn": 0
    }
  },
  "session_id": "sample-session-0001",
  "suite": "doc_selfie",
  "telemetry": {
    "drop_rate_pct": 0.0,
    "fps_source": "analysis",
    "imu_total_samples": 15,
    "median_analysis_fps": 21.09,
    "median_sharpness_p75": 55.0,
    "step_count": 3,
    "stream_count": 18,
    "total_drops": 0,
    "total_frames": 1371
  },
  "top_findings": [
    {
      "class": "critical",
      "code": "SV-APP-107",
      "detail": "device_class=1 (non-physical/synthetic input)",
      "evidence_ids": [
        "ev-id_front-still",
        "ev-id_back-still",
        "ev-selfie-still"
      ],
      "family": "APP",
      "hint": "Perform the steps by hand, without helper tools.",
      "inputs": "automation.touch",
      "metrics": {},
      "rule": "touch events physical: device_class == 0, direct source, device_ids [-1], plausible pressure/radius.",
      "score": 100,
      "shadow": false,
      "status": "fail",
      "title": "Screen input"
    },
    {
      "class": "critical",
      "code": "SV-CAM-201",
      "detail": "id_front clusters=2 leak=['still'] maxMAD=28.9; id_back clusters=2 leak=['still'] maxMAD=36.0; selfie clusters=2 leak=['still'] maxMAD=33.6",
      "evidence_ids": [
        "ev-id_front-still",
        "ev-id_front-preview",
        "ev-id_front-analysis",
        "ev-id_front-still_raw"
      ],
      "family": "CAM",
      "hint": "Do not use other camera apps during the check.",
      "inputs": "steps[].streams, divergence",
      "metrics": {},
      "rule": "cluster streams by 64x64 luma (MAD <= 4); fail if >1 cluster or leak streams.",
      "score": 100,
      "shadow": false,
      "status": "fail",
      "title": "Camera streams"
    },
    {
      "class": "standard",
      "code": "SV-CAM-213",
      "detail": "id_front dt=2026:01:01 00:00:00 diff=30823011.0s; id_back dt=2026:01:01 00:00:00 diff=30823057.2s; selfie dt=2026:01:01 00:00:00 diff=30823094.5s",
      "evidence_ids": [
        "ev-id_front-exif",
        "ev-id_back-exif",
        "ev-selfie-exif",
        "ev-id_front-still"
      ],
      "family": "CAM",
      "hint": "Check the device date and time and retry.",
      "inputs": "exif, captured_at_ms",
      "metrics": {},
      "rule": "EXIF datetime within 5 s of captured_at_ms.",
      "score": 100,
      "shadow": false,
      "status": "fail",
      "title": "Capture time"
    },
    {
      "class": "critical",
      "code": "SV-CAM-223",
      "detail": "id_front still 4080x3072 != src 3072x4080; id_front still_container.original=false (4080x3072); id_back still 4080x3072 != src 3072x4080; id_back still_container.original=false (4080x3072); selfie still 3440x2448 != src 2448x3440",
      "evidence_ids": [
        "ev-id_front-still",
        "ev-id_front-preview",
        "ev-id_front-analysis",
        "ev-id_front-still_raw"
      ],
      "family": "CAM",
      "hint": "Retake the picture with the stock camera.",
      "inputs": "streams, still_container",
      "metrics": {},
      "rule": "still dimensions == configured capture dimensions (within 1%).",
      "score": 100,
      "shadow": false,
      "status": "fail",
      "title": "Image geometry"
    },
    {
      "class": "critical",
      "code": "SV-CAM-238",
      "detail": "id_front exif_orient=1 still_rot=0 sensor_rot=90; id_back exif_orient=1 still_rot=0 sensor_rot=90; selfie exif_orient=1 still_rot=0 sensor_rot=270",
      "evidence_ids": [
        "ev-id_front-exif",
        "ev-id_back-exif",
        "ev-selfie-exif",
        "ev-id_front-still"
      ],
      "family": "CAM",
      "hint": "Retake with the stock camera — the frame should arrive the way the sensor delivers it.",
      "inputs": "exif.orientation, streams[].rotation_degrees, sensor_info",
      "metrics": {},
      "rule": "still orientation tag matches sensor orientation; buffer not pre-rotated.",
      "score": 100,
      "shadow": false,
      "status": "fail",
      "title": "Frame pose"
    },
    {
      "class": "critical",
      "code": "SV-CAM-248",
      "detail": "id_front stream_scale={'preview': 1.0, 'analysis': 1.0, 'still': 1.77, 'video': 0.89}; selfie stream_scale={'preview': 1.0, 'analysis': 1.0, 'still': 1.87, 'video': 0.89}",
      "evidence_ids": [
        "ev-id_front-still",
        "ev-id_front-preview",
        "ev-id_front-analysis",
        "ev-id_front-still_raw"
      ],
      "family": "CAM",
      "hint": "Run the check from your own phone with its stock camera, without substituting the video feed.",
      "inputs": "faces_mlkit, streams",
      "metrics": {},
      "rule": "face size relative to frame agrees across buffers (ratio 0.8-1.25).",
      "score": 100,
      "shadow": false,
      "status": "fail",
      "title": "Face scale in buffers"
    },
    {
      "class": "critical",
      "code": "SV-FACE-301",
      "detail": "selfie gyro_std=0.0003 accel_std=0.0014",
      "evidence_ids": [
        "ev-selfie-imu",
        "ev-selfie-still",
        "ev-selfie-preview",
        "ev-selfie-analysis"
      ],
      "family": "FACE",
      "hint": "Hold the phone in your hands, not on a stand.",
      "inputs": "imu",
      "metrics": {},
      "rule": "gyro/accel std above threshold (gyro std >= 0.02 rad/s, accel std >= 0.05 m/s^2).",
      "score": 99,
      "shadow": false,
      "status": "fail",
      "title": "Device motion"
    },
    {
      "class": "critical",
      "code": "SV-FACE-327",
      "detail": "rear camera detected face n=1 during selfie",
      "evidence_ids": [
        "ev-selfie-still",
        "ev-selfie-preview",
        "ev-selfie-analysis",
        "ev-selfie-still_raw"
      ],
      "family": "FACE",
      "hint": "Take the selfie with the phone's own camera without covering the rear lens.",
      "inputs": "steps (rear frame)",
      "metrics": {},
      "rule": "rear frame at selfie shows different scene (MAD >= 15; not same face).",
      "score": 95,
      "shadow": false,
      "status": "fail",
      "title": "Second camera"
    },
    {
      "class": "critical",
      "code": "SV-CAM-203",
      "detail": "id_front mad=28.9 (rot=90); id_back mad=36.0 (rot=90); selfie mad=33.6 (rot=90)",
      "evidence_ids": [
        "ev-id_front-still",
        "ev-id_front-preview",
        "ev-id_front-analysis",
        "ev-id_front-still_raw"
      ],
      "family": "CAM",
      "hint": "Hold the device still at the moment of capture.",
      "inputs": "streams",
      "metrics": {
        "max_mad": 35.98
      },
      "rule": "MAD(still luma64, analysis luma64) <= 12 pass; 12-20 warn; >20 fail.",
      "score": 93,
      "shadow": false,
      "status": "fail",
      "title": "Still vs stream"
    },
    {
      "class": "standard",
      "code": "SV-FACE-307",
      "detail": "selfie cap_seen=0.00 head_seen=1.00 (no ISP face trajectory)",
      "evidence_ids": [
        "ev-selfie-still",
        "ev-selfie-preview",
        "ev-selfie-analysis",
        "ev-selfie-still_raw"
      ],
      "family": "FACE",
      "hint": "Move smoothly, not abruptly.",
      "inputs": "flow_series, capture_series, faces_mlkit",
      "metrics": {},
      "rule": "face centre tracks optical flow over step (corr >= 0.5).",
      "score": 90,
      "shadow": false,
      "status": "fail",
      "title": "Face motion"
    }
  ],
  "totals": {
    "applicable": 157,
    "errored": 0,
    "evaluated": 91,
    "failed": 10,
    "passed": 78,
    "shadow_failed": 3,
    "skipped": 66,
    "warned": 0
  },
  "triage_priority": "P0_BLOCKER",
  "verdict": "FAILED"
}
```
