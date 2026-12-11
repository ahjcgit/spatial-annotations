# Detector preload and request queueing

The optional NanoDet detector in [`backend/app/vision.py`](../backend/app/vision.py) is
loaded when the backend starts. Overlapping `POST /vision/detect` requests wait briefly
for it instead of failing right away. The Android app retries one busy response. Five
tests in [`backend/tests/test_vision.py`](../backend/tests/test_vision.py) cover this.

## Startup preload

When `VISION_MODEL_PATH` points to an existing file, startup loads the model and runs
one blank 416×416 forward pass. The first OpenCV DNN pass is much slower than later
ones. Without this preload, the first user request paid that cost. Startup waits for
the preload, so `/health` responds only after the model is ready.

If loading fails, for example because `backend/requirements-vision.txt` is not
installed, startup logs a warning and continues. QR and note routes keep working. Each
`/vision/detect` call retries the load and returns `503` if it still fails.

`GET /vision/status` now includes `loaded`, which is `true` once the model is in memory.
`configured` still reports only whether the weights file exists.

## Queueing and 429

One inference runs at a time. Other requests wait behind it, within these limits:

| Limit | Value | Result when exceeded |
| --- | --- | --- |
| Requests admitted at once, including the one running | 3 | `429` immediately |
| Time a request waits for the detector | 2 s | `429` after the wait |

Both `429` responses include `Retry-After: 1`. Each waiting request holds a server
threadpool thread, which is why the number of waiting requests is capped. Image
validation runs before a request joins the queue, so a bad upload returns `422` without
waiting.

Successful responses now include `queue_ms`: the time spent waiting for the detector.
`inference_ms` is unchanged and still excludes queueing, model loading and upload.

These limits are constructor defaults (`Detector(path, wait_s=2.0, max_pending=3)`) and
have no environment variable. Like the login limiter, they apply per process and
assume a single Uvicorn worker.

## Android behaviour

- `ApiException` carries the `Retry-After` value. `429` shows "Server busy. Try again in
  a moment." and `503` shows "Service unavailable. Try again in a moment."
- **Detect objects · model** retries a `429` or `503` once. It shows "Model busy ·
  retrying…" and waits for `Retry-After` seconds, clamped to 1–5 s (1 s if the header is
  missing). If the user rescans or stops during the wait, the retry is cancelled. A
  second failure shows the normal error.
- The `SpatialVision` log line adds `queue_ms` and `retried`.

The browser companion does not retry. It shows the `429` message as before.

## Running the tests

From the repository root:

```bash
(cd backend && ../.venv/bin/python -m pytest -v tests/test_vision.py)
```

The tests below replace the model with a fake that sleeps, so they need neither
OpenCV nor the weights. `test_real_model_photo_blank_exif_and_validation` is skipped
unless the real model is installed. When it runs, it also holds the detector lock and
checks that a request times out with `429` and `Retry-After: 1`.

| Test | What it checks |
| --- | --- |
| `test_concurrent_requests_wait_for_the_detector` | Two simultaneous requests both succeed; one reports `queue_ms` ≥ 100 |
| `test_waiting_is_capped_and_times_out` | With 2 slots, one of 3 simultaneous requests gets `429`; a request blocked past `wait_s` gets `429` in under 1 s; the detector works afterwards |
| `test_model_loads_at_startup` | App startup loads the model exactly once and `/vision/status` reports `loaded: true` |
| `test_failed_warm_up_does_not_block_startup` | A load error still lets `/health` return `200`, with `loaded: false` |

## Not covered

- Android retry logic has no unit test. Check it on a device by sending overlapping
  detect requests.
- Multiple Uvicorn workers each load their own model and keep their own queue.
- The 2 s wait and slot count were not tuned against measured RayNeo or emulator load.
