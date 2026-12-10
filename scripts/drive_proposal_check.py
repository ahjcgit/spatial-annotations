"""Exploratory check of the COCO 'cell phone' proxy discovered on the five random scenes."""

import argparse
from pathlib import Path

from drive_comparison import (
    DETECTORS,
    FIELD,
    OUT,
    EvaluationModel,
    intersect_over_union,
    read,
    summarize_boxes,
    write_csv,
)
from PIL import Image


def run(out):
    data = read(out / "results.json")
    summary = []
    details = []
    folder = FIELD / "evaluation"
    truth = read(folder / "truth.json")
    for method in (m for m in DETECTORS if m != "sift"):
        model = EvaluationModel(method)
        for c in read(folder / "observations.json")["cases"]:
            path = folder / c["image"]
            with Image.open(path) as image:
                w, h = image.size
            pred = model.infer(path.read_bytes())["detections"]
            for rule in ("all", "phone"):
                use = [p for p in pred if rule == "all" or p["label"] == "cell phone"]
                overlap = max(
                    (
                        intersect_over_union(
                            c["box"],
                            [round(v * dim) for v, dim in zip(p["box"], (w, h, w, h))],
                        )
                        for p in use
                    ),
                    default=0,
                )
                details.append(
                    dict(
                        method=method,
                        rule=rule,
                        case=c["id"],
                        **truth[c["id"]],
                        proposals=len(use),
                        best_iou=overlap,
                        focal_hit=overlap >= 0.5,
                    )
                )
        for rule in ("all", "phone"):
            scenes = [
                {
                    "refs": s["refs"],
                    "subset": [
                        p
                        for p in s[method]
                        if rule == "all" or p["category"] == "cell phone"
                    ],
                }
                for s in data["scenes"]
            ]
            summary.append(
                dict(method=method, rule=rule, **summarize_boxes(scenes, "subset"))
            )
    write_csv(out / "proposal-filter.csv", summary)
    write_csv(out / "row-localization.csv", details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    run(parser.parse_args().out)
