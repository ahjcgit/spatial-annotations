"""Replay the December four-drive archive. All inference is local; no field captures are edited."""

import argparse
import csv
import hashlib
import json
import platform
import resource
import statistics
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from drive_features import DriveFeatures
from drive_vlm_common import pair, read
from eval_models import ROOT, EvaluationModel
from PIL import Image
from setup_vision import fetch_verified

FIELD = ROOT / "experiments/context-labels/viewpoint-study/2026-12-03-four-drives"
OUT = ROOT / "experiments/drive-comparison"
WEIGHT = ROOT / "artifacts/models/squeezenet1.1-7.onnx"
SHA = "1eeff551a67ae8d565ca33b572fc4b66e3ef357b0eb2863bb9ff47a918cc4088"
URL = "https://media.githubusercontent.com/media/onnx/models/c5cae0f1942c8d7727372c7b1f6b485aa39e4421/validated/vision/classification/squeezenet/model/squeezenet1.1-7.onnx"
LAYER = "onnx_node!squeezenet0_concat7"
ALIASES = "ABCD"
DETECTORS = ("nanodet", "yolox_s", "sift")


def encode(image, method, net):
    if method == "color":
        from app.identity.appearance import ColorGrid

        return ColorGrid().encode(Image.fromarray(image))
    rgb = cv2.resize(image, (224, 224)).astype(np.float32) / 255
    rgb -= np.float32([0.485, 0.456, 0.406])
    rgb /= np.float32([0.229, 0.224, 0.225])
    net.setInput(rgb.transpose(2, 0, 1)[None])
    vector = net.forward(LAYER).mean(axis=(2, 3)).ravel()
    return vector / max(np.linalg.norm(vector), 1e-8)


def rank(crop, method, net, gallery):
    vector = encode(crop, method, net)
    scores = sorted(
        (
            (float(max(v @ vector for v in refs)), alias)
            for alias, refs in gallery[method].items()
        ),
        reverse=True,
    )
    return scores[0][1], scores[0][0] - scores[1][0]


def crop(image, box):
    x, y, r, b = box
    return image[y:b, x:r]


def rgb(raw):
    bgr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def archived():
    scenes = []
    for folder in sorted((FIELD / "random-placement/raw").glob("scene*-*")):
        name = folder.name.split("-")[0]
        local = FIELD / "scene01-display-analysis" if name == "scene01" else folder
        review = read(folder / "full-frame-review.json")["detections"]
        ids = {
            r["position"]: r["alias"]
            for r in read(folder / "operator-confirmation.json")["positions"]
        }
        refs = [dict(d, truth=ids[d["position"]]) for d in review]
        filename = folder / "source.jpg"
        w, h = Image.open(filename).size
        answer = read(local / "response.json")
        qwen = [
            {
                "alias": d["alias"],
                "box": [
                    round(x * dim / 1000)
                    for x, dim in zip(d["bbox_1000"], (w, h, w, h))
                ],
            }
            for d in json.loads(answer["choices"][0]["message"]["content"])[
                "detections"
            ]
        ]
        scenes.append(
            {
                "id": name,
                "path": str(filename.relative_to(ROOT)),
                "width": w,
                "height": h,
                "refs": refs,
                "qwen": qwen,
                "timing": read(local / "timing.json"),
                "folder": str(folder.relative_to(ROOT)),
            }
        )
    return scenes


def row_crops(split):
    folder = FIELD / split
    truth = read(folder / "truth.json")
    for case in read(folder / "observations.json")["cases"]:
        yield (
            case["id"],
            crop(rgb((folder / case["image"]).read_bytes()), case["box"]),
            truth[case["id"]],
        )


def summarize_boxes(records, method):
    n = matched = total = correct = wrong = withheld = 0
    for s in records:
        p, r = s[method], s["refs"]
        matches = pair(p, r)
        n += len(r)
        total += len(p)
        matched += len(matches)
        correct += sum(m["id_correct"] for m in matches)
        withheld += sum(p[m["pred"]]["alias"] in ("unknown", None) for m in matches)
    wrong = matched - correct - withheld
    return {
        "targets": n,
        "proposals": total,
        "matched": matched,
        "correct": correct,
        "wrong_matched": wrong,
        "withheld_matched": withheld,
        "false_boxes": total - matched,
        "missed": n - matched,
        "precision": matched / total if total else None,
        "recall": matched / n,
        "correct_coverage": correct / n,
    }


def snapshot(detector, raw, net, gallery):
    if isinstance(detector, DriveFeatures):
        start = time.perf_counter_ns()
        preds = detector.infer(raw)
        return preds, (time.perf_counter_ns() - start) / 1e6
    output = detector.infer(raw)
    image = rgb(raw)
    h, w = image.shape[:2]
    found = []
    for d in output["detections"]:
        box = [round(v * dim) for v, dim in zip(d["box"], (w, h, w, h))]
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        alias, margin = rank(crop(image, box), "squeeze", net, gallery)
        found.append(
            {
                "box": box,
                "alias": alias,
                "margin": margin,
                "category": d["label"],
                "confidence": d["confidence"],
            }
        )
    return found, output["total_ms"]


def distribution(values):
    return {
        "n": len(values),
        "median": float(np.median(values)),
        "min": min(values),
        "max": max(values),
        "p95": float(np.percentile(values, 95)) if len(values) >= 20 else None,
    }


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summarize_crops(records):
    metrics = []
    for split in ("random", "rows"):
        for method in ("color", "squeeze"):
            subset = [
                r for r in records if r["split"] == split and r["method"] == method
            ]
            for policy in ("forced", "gated"):
                matrix = {}
                counts = Counter()
                for r in subset:
                    target = r["truth"]
                    label = r[policy] or None
                    matrix.setdefault(target, Counter())[label or "withheld"] += 1
                    if target == "none":
                        counts["empty"] += 1
                        counts["empty_labeled" if label else "empty_clear"] += 1
                    else:
                        counts["present"] += 1
                        counts[
                            "withheld"
                            if not label
                            else "correct"
                            if target == label
                            else "wrong"
                        ] += 1
                metrics.append(
                    dict(
                        split=split,
                        method=method,
                        policy=policy,
                        n=len(subset),
                        **counts,
                        matrix=matrix,
                        median_ms=statistics.median(float(r["ms"]) for r in subset),
                    )
                )
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--repeats", type=int, default=6)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    # Verify evidence before running. The field summarizer also verifies image-to-response bindings.
    import subprocess
    import sys

    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=FIELD, check=True)
    assert (
        subprocess.check_output([sys.executable, "summarize_scenes.py"], cwd=FIELD)
        == (FIELD / "scene-results.csv").read_bytes()
    )
    cv2.setNumThreads(2)
    fetch_verified(URL, WEIGHT, SHA, 5_000_000)
    net = cv2.dnn.readNetFromONNX(str(WEIGHT))
    scenes = archived()
    gallery = {}
    methods = ("color", "squeeze")
    for method in methods:
        gallery[method] = {
            a: [
                encode(rgb(path.read_bytes()), method, net)
                for path in sorted((FIELD / "evaluation/refs").glob(f"{a}-*.jpg"))
            ]
            for a in ALIASES
        }
        assert all(len(v) == 3 for v in gallery[method].values())
    # Gate fixed before test: require a larger margin than every unsafe practice proposal.
    gates = {}
    for method in methods:
        unsafe = []
        for _, image, key in row_crops("development"):
            a, margin = rank(image, method, net, gallery)
            if not key["identifiable"] or a != key["body"]:
                unsafe.append(margin)
        gates[method] = max(unsafe, default=0)
    crop_rows = []

    def measure_crop(split, scene, region, image, body, eligible, condition):
        for method in methods:
            start = time.perf_counter_ns()
            a, margin = rank(image, method, net, gallery)
            crop_rows.append(
                {
                    "split": split,
                    "scene": scene,
                    "region": region,
                    "method": method,
                    "truth": body,
                    "identifiable": eligible,
                    "condition": condition,
                    "forced": a,
                    "margin": margin,
                    "gated": a if margin > gates[method] else None,
                    "ms": (time.perf_counter_ns() - start) / 1e6,
                }
            )

    for case, image, key in row_crops("evaluation"):
        measure_crop(
            "rows",
            case,
            case,
            image,
            key["body"],
            key["identifiable"],
            key["condition"],
        )
    for s in scenes:
        image = rgb((ROOT / s["path"]).read_bytes())
        for r in s["refs"]:
            # No independent evidence-visibility key for random scenes.
            measure_crop(
                "random",
                s["id"],
                r["position"],
                crop(image, r["box"]),
                r["truth"],
                None,
                "random",
            )
    write_csv(out / "crop-decisions.csv", crop_rows)
    samples, models = [], {}
    for name in DETECTORS:
        if name == "sift":
            detector = DriveFeatures(
                [
                    (a, rgb(p.read_bytes()))
                    for a in ALIASES
                    for p in sorted((FIELD / "evaluation/refs").glob(f"{a}-*.jpg"))
                ]
            )
            models[name] = {
                "name": "SIFT gallery homography",
                "max_features": 1500,
                "ratio": 0.75,
                "ransac_pixels": 3,
                "min_inliers": 6,
            }
        else:
            detector = EvaluationModel(name)
            models[name] = detector.metadata
        # Warm-up uses a practice image; all gallery matching and decoding inside snapshot are timed.
        snapshot(
            detector,
            next((FIELD / "development/images").glob("*.jpg")).read_bytes(),
            net,
            gallery,
        )
        for rep in range(args.repeats):
            for j in range(len(scenes)):
                s = scenes[(j + rep) % len(scenes)]
                raw = (ROOT / s["path"]).read_bytes()
                start, cpu = time.perf_counter_ns(), time.process_time_ns()
                preds, det_ms = snapshot(detector, raw, net, gallery)
                wall = (time.perf_counter_ns() - start) / 1e6
                samples.append(
                    {
                        "method": name,
                        "scene": s["id"],
                        "repeat": rep + 1,
                        "ms": wall,
                        "detector_ms": det_ms,
                        "cpu_ms": (time.process_time_ns() - cpu) / 1e6,
                    }
                )
                if rep == 0:
                    s[name] = preds
                else:
                    assert preds == s[name], "Predictions varied across CPU replays"
        del detector
    write_csv(out / "timings.csv", samples)
    comparison = {k: summarize_boxes(scenes, k) for k in (*DETECTORS, "qwen")}
    archive_stats = list(csv.DictReader((FIELD / "scene-results.csv").open()))
    sims = []
    for s, field in zip(scenes[1:], archive_stats[1:]):
        cap, ack = (
            s["timing"][k]
            for k in (
                "android_capture_command_to_saved_ms",
                "display_submission_to_ack_monotonic_ms",
            )
        )
        for method in (*DETECTORS, "qwen"):
            durations = (
                [float(field["model_http_ms"])]
                if method == "qwen"
                else [
                    r["ms"]
                    for r in samples
                    if r["scene"] == s["id"] and r["method"] == method
                ]
            )
            sims.append(
                {
                    "scene": s["id"],
                    "method": method,
                    "capture_ms": cap,
                    "compute_ms": statistics.median(durations),
                    "submit_ack_ms": ack,
                    "simulated_ms": cap + statistics.median(durations) + ack,
                }
            )
    write_csv(out / "simulation.csv", sims)
    crop_metrics = summarize_crops(crop_rows)
    timings = {
        m: {
            k: distribution([r[k] for r in samples if r["method"] == m])
            for k in ("ms", "cpu_ms", "detector_ms")
        }
        for m in DETECTORS
    }
    cpu_model = next(
        (
            l.split(":")[1].strip()
            for l in Path("/proc/cpuinfo").read_text().splitlines()
            if l.startswith("model name")
        ),
        platform.machine(),
    )
    result = {
        "archive": "734cbae",
        "manifest_sha256": hashlib.sha256(
            (FIELD / "SHA256SUMS").read_bytes()
        ).hexdigest(),
        "cpu": cpu_model,
        "threads": 2,
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "combined_process_peak_rss_mib": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss
        / 1024,
        "models": models,
        "embedding": {
            "url": URL,
            "sha256": SHA,
            "layer": LAYER,
            "bytes": WEIGHT.stat().st_size,
        },
        "gates": gates,
        "scenes": scenes,
        "box_metrics": comparison,
        "crop_metrics": crop_metrics,
        "sim": sims,
        "timings": timings,
        "field": archive_stats,
    }
    (out / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(comparison, indent=2))
    print(
        [
            (
                r["split"],
                r["method"],
                r["policy"],
                r.get("correct", 0),
                r.get("wrong_body", 0),
                r.get("withheld", 0),
            )
            for r in crop_metrics
        ]
    )


if __name__ == "__main__":
    main()
