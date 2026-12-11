"""Measure warmed CPU localization plus identity assignment on every planned photo."""

import argparse
import json
import platform
import time
from datetime import datetime, timezone

from study import HERE, ROOT, event_path, prepare, prior, schedule, sha
import sys

sys.path.insert(0, str(ROOT / "scripts"))
from drive_comparison import (
    ALIASES,
    FIELD,
    SHA,
    WEIGHT,
    DriveFeatures,
    EvaluationModel,
    cv2,
    encode,
    rgb,
    snapshot,
)

METHODS = ("sift", "nanodet-squeezenet")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--yolox", action="store_true", help="Run the matched YOLOX-S extension only"
    )
    args = parser.parse_args()
    methods = ("yolox-s-squeezenet",) if args.yolox else METHODS
    cases, inputs = prepare()
    cv2.setNumThreads(2)
    assert sha(WEIGHT.read_bytes()) == SHA
    net = cv2.dnn.readNetFromONNX(str(WEIGHT))
    detector = EvaluationModel("yolox_s" if args.yolox else "nanodet")
    refs = FIELD / "evaluation/refs"
    configurations = {}
    for arm, views in [("front-only", [1]), ("all-views", [1, 2, 3])]:
        paths = [(key, refs / f"{key}-{v}.jpg") for key in ALIASES for v in views]
        images = [(key, rgb(path.read_bytes())) for key, path in paths]
        gallery = {
            "squeeze": {
                a: [encode(img, "squeeze", net) for k, img in images if k == a]
                for a in ALIASES
            }
        }
        configurations[arm] = (
            None if args.yolox else DriveFeatures(images),
            gallery,
            [sha(p.read_bytes()) for _, p in paths],
        )
    warm = next((FIELD / "development/images").glob("*.jpg")).read_bytes()
    for sift, gallery, _ in configurations.values():
        for d in (detector,) if args.yolox else (sift, detector):
            snapshot(d, warm, net, gallery)
    prior.save(
        HERE / ("yolox-settings.json" if args.yolox else "classical-settings.json"),
        dict(
            **{detector.name: detector.metadata},
            squeezenet_sha256=SHA,
            **(
                {}
                if args.yolox
                else {
                    "sift": dict(
                        max_features=1500, ratio=0.75, ransac_px=3, min_inliers=6
                    )
                }
            ),
            python=platform.python_version(),
            opencv=cv2.__version__,
            threads=2,
            galleries={k: v[2] for k, v in configurations.items()},
        ),
    )
    jobs = [
        (key, arm)
        for key, c in cases.items()
        for arm in (
            ("front-only", "all-views") if c["task"] == "registered" else ("all-views",)
        )
    ]
    photos = {k: imgs[-1] for (k, _), (_, imgs) in inputs.items()}
    for repeat, method, key, arm in schedule(jobs, methods):
        path = event_path(repeat, method, key, arm)
        sift, gallery, refs = configurations[arm]
        if path.exists():
            saved = json.loads(path.read_bytes())
            if (
                saved["repeat"],
                saved["method"],
                saved["case"],
                saved["arm"],
                saved["photo_sha256"],
                saved["gallery_sha256"],
            ) != (repeat, method, key, arm, cases[key]["photo_sha256"], refs):
                raise ValueError(f"Conflicting CPU checkpoint: {path}")
            continue
        start_utc = datetime.now(timezone.utc).isoformat()
        start = time.perf_counter_ns()
        preds, stage_ms = snapshot(
            sift if method == "sift" else detector, photos[key], net, gallery
        )
        elapsed = (time.perf_counter_ns() - start) / 1e6
        for p in preds:
            p["overlay_key"] = p["alias"]
        prior.save(
            path,
            dict(
                repeat=repeat,
                method=method,
                case=key,
                arm=arm,
                started_utc=start_utc,
                photo_sha256=cases[key]["photo_sha256"],
                gallery_sha256=refs,
                request_ms=elapsed,
                detector_stage_ms=stage_ms,
                predictions=preds,
                status="ok",
            ),
        )
    print("Finished 20 passes for", ", ".join(methods), flush=True)


if __name__ == "__main__":
    main()
