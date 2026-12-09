"""Write one CSV row per marked drive or extra prediction, including pending runs."""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from replay import ARMS, MODELS, ROOT, STUDY
from drive_vlm_common import pair

NOTES = {"A": "Backup", "B": "Archive", "C": "Dead", "D": "Formatted"}


def ground_truth():
    cases = defaultdict(list)
    for folder in (STUDY, STUDY / "additional-scenes"):
        with (folder / "operator-truth.csv").open() as f:
            for row in csv.DictReader(f):
                box = [int(row[k + "_px"]) for k in ("left", "top", "right", "bottom")]
                cases[row["case"]].append(dict(truth=row["physical_drive"], box=box,
                    digest=row["source_sha256"], capacity=row["capacity_legible"]))
    return cases


def decisions(case, refs, event):
    status = event["status"] if event else "pending"
    predictions = [{"alias": d["key"], "box": d["box"]} for d in event["detections"]] if status == "ok" else []
    matches = pair(predictions, refs)
    by_ref = {m["ref"]: m for m in matches}
    used = {m["pred"] for m in matches}
    for i, ref in enumerate(refs):
        assert ref["digest"] == case["sha256"]
        match = by_ref.get(i)
        key = predictions[match["pred"]]["alias"] if match else ""
        if status != "ok":
            outcome = status
        elif not match:
            outcome = "missed"
        elif key == "unknown":
            outcome = "withheld" if ref["truth"] in NOTES else "correct_unknown"
        elif key == ref["truth"]:
            outcome = "correct_note"
        else:
            outcome = "wrong_note" if ref["truth"] in NOTES else "false_note"
        yield ref["truth"], ref["capacity"], key, NOTES.get(key, ""), outcome, match["iou"] if match else ""
    for i, pred in enumerate(predictions):
        if i not in used:
            key = pred["alias"]
            yield "", "", key, NOTES.get(key, ""), "unmatched_prediction", ""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=ROOT / "events")
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("model","catalog","case","split","physical_drive","capacity_legible",
                     "predicted_key","note","outcome","iou"))
    truth = ground_truth()
    for case in json.loads((ROOT / "plan.json").read_text()):
        refs = truth[case["case"]]
        if not refs:
            raise ValueError(f"Missing truth for {case['case']}")
        for model in MODELS:
            for arm in ARMS:
                path = args.events / model / arm / (case["case"] + ".json")
                event = json.loads(path.read_text()) if path.is_file() else None
                if event and (event["source_sha256"], event["model"], event["catalog"], event["case"]) != (
                    case["sha256"], model, arm, case["case"]):
                    raise ValueError(f"Event does not match the plan: {path}")
                for row in decisions(case, refs, event):
                    writer.writerow((model, arm, case["case"], case["split"], *row))
