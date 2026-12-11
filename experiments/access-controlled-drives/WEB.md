# Run the drive-label experiment in a browser

From the application repository, start the study with:

```bash
./experiments/access-controlled-drives/glasses.sh --web
```

Open **http://localhost:8127/study/** on that computer, or use its LAN address and port 8127 from a lab device. The browser-only launcher uses the same backend and catalog as the Android app. It requires Python 3.11+ or uv and installs the backend and vision dependencies if needed. A headset and ADB are optional. Keep the launcher running. If the study is already running, open its existing URL.

1. Read the generated wearer passwords from `artifacts/live-drive-study/accounts.json` on the operator computer. Sign in as Alice.
2. Select **Registered QR marker** and **Try sample image**. The blue WD marker should display “Blue WD 1 TB · Backup.” Choose **Appearance (SIFT)** to try a captured scene from the second-half dataset, or choose a photo from your device. The browser displays the image, draws the labels at the inferred positions and lists their text underneath.
3. Choose **Switch wearer**. The image and labels clear. Sign in as Bob and try the same image. The public name remains available. The server filters the private note. A blank image produces an empty overlay.
4. Open **Experiment results** to filter the 52-photo comparison and download the CSVs, source images and traces. **Manage annotations** opens the existing companion for managing objects, notes and groups.

The **QR** example uses the current installation’s blue-drive marker. The **appearance** example is the [captured t01 scene](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/raw/t01-D6vkd0/source.jpg). Each click runs recognition and authenticated note lookup with the current wearer’s session. Selecting a phone photo makes one upload. The web page previews the returned result in the browser. The [Android app](GLASSES.md) captures and displays directly on the glasses.

## Reproduce the browser check

With the backend running, install Python Playwright and Chromium in the test environment and run:

```bash
python experiments/access-controlled-drives/check_web.py --state artifacts/live-drive-study
```

The test accepts `--url`, `--chrome` for an existing Chromium executable, and `--out` for a new JSON evidence file. It exercises both real accounts at desktop and mobile widths, sample inference, photo uploads, wearer handoff and the dashboard filters. [Saved browser evidence](verification/web-check.json) · [Repeat of the 24-view software experiment](verification/software-2026-12-11/summary.json) · [Raw repeat traces](verification/software-2026-12-11/trials.jsonl).
