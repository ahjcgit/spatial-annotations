"""Verify a recorded practice collection and export its per-take comparisons."""
import argparse
import csv
import math
import sys
from pathlib import Path

from PIL import Image

scripts = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts.parent / "backend"))
from app.identity.config import Config
from judge import data
from judge.methods import Inputs


def analyze(root, output):
    observations = data.verified(root)
    cases = observations["cases"]
    truth = data.truth_key(root, cases)
    seal = data.read(root / "seal.json")
    for key, filename in (("truth", "truth.json"), ("operator_sheet", "operator.csv")):
        if data.sha(root / filename) != seal[key]:
            raise ValueError(f"Checkpoint seal mismatch for {filename}")

    for status_path in (root / "raw").glob("*/status.json"):
        if data.sha(status_path.with_name("source.jpg")) != data.read(status_path)["sourceSha256"]:
            raise ValueError(f"Raw image mismatch in {status_path.parent}")
    local = Inputs(root, observations, Config()).local
    rows = []
    for case in cases:
        if not case["id"].endswith("-test"):
            continue
        take = case["take"]
        review_path, = (root / "raw").glob(f"{take}-test-*/practice-review.json")
        anchors_path, = (root / "raw").glob(f"{take}-start-*/operator-anchors.json")
        anchors = data.read(anchors_path)
        review = data.read(review_path)
        labels = data.read(review_path.with_name("snapshot-labels.json"))
        device = data.read(review_path.with_name("device-status.json"))
        digest = data.sha(review_path.with_name("source.jpg"))
        if (any(record["sourceSha256"] != digest for record in (labels, device))
                or review["source_sha256"] != digest or device["phase"] != "snapshot"
                or labels["regions"] != device["regions"]):
            raise ValueError(f"Display provenance mismatch for {take}")
        if anchors["source_sha256"] != data.sha(anchors_path.with_name("source.jpg")):
            raise ValueError(f"Starting frame mismatch for {take}")
        with Image.open(review_path.with_name("display.png")) as screenshot:
            screenshot.verify()
        with Image.open(root / case["image"]) as test:
            size = test.size

        def center(box, dimensions):
            x, y, right, bottom = box
            w, h = dimensions
            return ((x + right) / (2*w), (y + bottom) / (2*h))

        focal = center(case["box"], size)
        distances = {side: math.dist(focal, center(box, anchors["size"]))
                     for side, box in anchors["boxes_xyxy_pixels"].items()}
        closest = min(distances, key=distances.get)
        fixed = None if distances["left"] == distances["right"] else anchors["observed_identities"][closest]
        if fixed != review["fixed_position_prediction"]:
            raise ValueError(f"Position replay differs for {take}")

        key = truth[case["id"]]
        nearest = local[case["id"]]
        rows.append(dict(take=take, condition=key["condition"], body=key["body"],
                         identifiable=key["identifiable"], visual=review["focal_identity"],
                         position=fixed, nearest_appearance=nearest["candidate"],
                         similarity_A=nearest["scores"]["A"], similarity_B=nearest["scores"]["B"]))
    if output:
        with output.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    eligible = [r for r in rows if r["identifiable"] and r["body"] in ("A", "B")]
    controls = [r for r in rows if r not in eligible]
    for arm in ("visual", "position", "nearest_appearance"):
        correct = sum(r[arm] == r["body"] for r in eligible)
        withheld = sum(r[arm] is None for r in controls)
        print(f"{arm}: {correct}/{len(eligible)} correct visible, {withheld}/{len(controls)} withheld controls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    analyze(args.study, args.csv)
