# Detector preload and request queueing

Two CPU recognition endpoints share one bounded request queue, `InferenceQueue` in
[`backend/app/vision.py`](../backend/app/vision.py):

- `POST /experiment/drives/{mode}`, the drive study's marker and appearance recognition
  in [`experiments/access-controlled-drives/live.py`](../experiments/access-controlled-drives/live.py).
- `POST /vision/detect`, the optional NanoDet detector used by the mug and bottle demo.

Overlapping requests wait briefly instead of piling up or failing right away. The
glasses app and the drive web study retry one busy response. The NanoDet model is also
loaded at backend startup.

## Queueing and 429

Each endpoint has its own queue. One recognition runs at a time; other requests wait
behind it, within these limits:

| Limit | Value | Result when exceeded |
| --- | --- | --- |
| Requests admitted at once, including the one running | 3 | `429` immediately |
| Time a request waits for its turn | 2 s | `429` after the wait |

Both `429` responses include `Retry-After: 1`. The message is "Drive recognition busy.
Try again." for the drive endpoint and "Detector busy. Try again." for `/vision/detect`.
Each waiting request holds a server threadpool thread, which is why the number of
waiting requests is capped. Image validation runs before a request joins the queue, so a
bad upload returns `422` without waiting.

Successful responses include `queue_ms`, the time spent waiting for a turn. The drive
response is otherwise unchanged (`sha256`, `regions`). For `/vision/detect`,
`inference_ms` still excludes queueing, model loading and upload.

Before this change the drive endpoint used a plain lock with no limit: every
overlapping capture waited indefinitely and held a thread the whole time.

The limits are constructor defaults (`InferenceQueue(wait_s=2.0, max_pending=3)`) with
no environment variable. Like the login limiter, they apply per process and assume a
single Uvicorn worker. The drive app exposes its queue as `app.state.drive_queue`.

## NanoDet startup preload

When `VISION_MODEL_PATH` points to an existing file, startup loads the model and runs
one blank 416×416 forward pass. The first OpenCV DNN pass is much slower than later
ones. Without this preload, the first user request paid that cost. Startup waits for
the preload, so `/health` responds only after the model is ready. The drive study does
not set `VISION_MODEL_PATH`, so its startup is unaffected.

If loading fails, for example because `backend/requirements-vision.txt` is not
installed, startup logs a warning and continues. QR and note routes keep working. Each
`/vision/detect` call retries the load and returns `503` if it still fails.

`GET /vision/status` includes `loaded`, which is `true` once the model is in memory.
`configured` still reports only whether the weights file exists.

## Client behaviour

- **Android `ApiClient`:** `ApiException` carries the `Retry-After` value. A `429` shows
  "Server busy. Try again in a moment.", except on sign-in, which shows "Too many
  sign-in attempts. Try again in N s." A `503` shows "Service unavailable. Try again in
  a moment."
- **Drive labels screen (`DriveCaptureActivity`):** a `429` from recognition is retried
  once. It shows "Recognition busy · retrying…" and waits for `Retry-After` seconds,
  clamped to 1–5 s. Switching wearer or capturing again cancels the retry.
- **Detect objects · model (`MainActivity`):** retries a `429` or `503` once with the
  same wait and shows "Model busy · retrying…". The `SpatialVision` log line includes
  `queue_ms` and `retried`.
- **Drive web study (`web/study.js`):** retries a busy recognition once with the same
  wait, and shows readable messages for busy and sign-in lockout responses instead of
  "Request failed (HTTP 429)".
- **Browser companion:** does not retry and shows the `429` message.

## Running the tests

From the repository root (on Windows, use `.venv\Scripts\python.exe`):

```bash
(cd backend && ../.venv/bin/python -m pytest -v tests/test_vision.py)
.venv/bin/python -m pytest -v scripts/tests/test_drive_live.py
```

`test_drive_live.py` starts the real drive study app with a temporary database and the
committed reference photos. It needs OpenCV, which the drive study already requires.

| Test | What it checks |
| --- | --- |
| `test_marker_capture_reports_queue_time` | A printed marker for drive A is recognized and the response includes `queue_ms` |
| `test_busy_recognition_returns_429_then_recovers` | While another recognition holds the queue past the wait, a capture gets `429` with `Retry-After: 1`; the next capture succeeds |
| `test_invalid_image_is_rejected_without_queueing` | A bad upload gets `422` even while the queue is held |
| `test_login_limiter_protects_study_accounts` | See [login rate limit tests](LOGIN_RATE_LIMIT_TESTS.md) |
| `test_concurrent_requests_wait_for_the_detector` | Two simultaneous detect requests both succeed; one reports `queue_ms` ≥ 100 |
| `test_waiting_is_capped_and_times_out` | With 2 slots, one of 3 simultaneous requests gets `429`; a request blocked past `wait_s` gets `429` in under 1 s; the detector works afterwards |
| `test_model_loads_at_startup` | App startup loads the model exactly once and `/vision/status` reports `loaded: true` |
| `test_failed_warm_up_does_not_block_startup` | A load error still lets `/health` return `200`, with `loaded: false` |

The detector tests replace the model with a fake that sleeps, so they need neither
OpenCV nor the weights. `test_real_model_photo_blank_exif_and_validation` is skipped
unless the real model is installed. When it runs, it also checks that a blocked request
times out with `429`.

## Not covered

- The Android and web retries have no automated test. Check them on a device by
  sending overlapping captures.
- Multiple Uvicorn workers each keep their own queue and, for NanoDet, their own model.
- The 2 s wait and slot count were not tuned against measured RayNeo or emulator load.
