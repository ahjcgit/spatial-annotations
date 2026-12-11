"""Tabulate the n=5 GPU rounds and the box-format pilot from saved events and summaries.

usage: python analyze.py PLAN_DIR   (PLAN_DIR = the portable kit's plan folder, for truth.json)
Writes results-by-round.csv, results-summary.csv and pilot-box-formats.csv next to this script.
"""
import csv, glob, json, os, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = [("qwen3vl-8b", "Qwen3-VL 8B Instruct"), ("ministral3-8b", "Ministral 3 8B"), ("minicpmv-8b", "MiniCPM-V 8B")]
ARMS = ["names-only", "front-only", "all-views"]


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def localization(events, truth, arms=None):
    """Best IoU of any predicted box with each true scene drive (invalid replies count as 0)."""
    best = []
    for e in events:
        if not e["case"].startswith("scene") or (arms and e["arm"] not in arms):
            continue
        boxes = [p["box"] for p in e.get("predictions") or []]
        best += [max([iou(b, r["box"]) for b in boxes], default=0) for r in truth[e["case"]]["refs"]]
    return best


def round_row(path, truth):
    summary = {(r["arm"], r["split"]): r for r in json.load(open(f"{path}/summary.json"))}
    events = [json.load(open(f)) for f in sorted(glob.glob(f"{path}/events/*.json"))]
    meta = json.load(open(f"{path}/run.json"))
    row = {"temperature": meta["decoding"]["temperature"], "seed": meta["decoding"]["seed"],
           "box_format": meta.get("box_format", "orig")}
    for a in ARMS:
        row[f"scene_correct_{a}_of18"] = summary[(a, "scenes")]["correct_id_and_note"]
    row["scene_correct_total_of54"] = sum(row[f"scene_correct_{a}_of18"] for a in ARMS)
    for a in ARMS:
        row[f"occupied_correct_{a}_of16"] = summary[(a, "rows")]["present_correct_id_and_note"]
    for a in ARMS:
        row[f"empty_clear_{a}_of4"] = summary[(a, "rows")]["empty_correct"]
    best = localization(events, truth)
    row["scene_boxes_iou50_of54"] = sum(b >= 0.5 for b in best)
    row["scene_median_best_iou"] = round(st.median(best), 3)
    row["valid_of75"] = sum(e["status"] == "ok" for e in events)
    errors = {}
    for e in events:
        if e["status"] != "ok":
            k = (e.get("error") or e["status"]).split(":")[0]
            errors[k] = errors.get(k, 0) + 1
    row["invalid_reasons"] = "; ".join(f"{k} x{v}" for k, v in sorted(errors.items()))
    row["median_request_s"] = round(st.median(e["request_ms"] / 1000 for e in events if e["status"] == "ok"), 1)
    return row


def main(plan):
    truth = json.load(open(os.path.join(plan, "truth.json")))
    rows, summary = [], []
    for tag, name in MODELS:
        model_rows = []
        for path in sorted(glob.glob(f"{HERE}/runs/{tag}/r*")):
            r = {"model": name, "round": os.path.basename(path), **round_row(path, truth)}
            rows.append(r)
            if not r["round"].startswith("r0"):
                model_rows.append(r)
        out = {"model": name, "rounds": len(model_rows)}
        for k, v in model_rows[0].items():
            if isinstance(v, (int, float)) and k not in ("temperature", "seed"):
                vals = [m[k] for m in model_rows]
                out[k + "_mean"] = round(st.mean(vals), 3)
                out[k + "_sd"] = round(st.stdev(vals), 3)
        gains = [(m["scene_correct_all-views_of18"] - m["scene_correct_names-only_of18"]) / 18 * 100 for m in model_rows]
        out["sheet_gain_pp_mean"], out["sheet_gain_pp_sd"] = round(st.mean(gains), 1), round(st.stdev(gains), 1)
        summary.append(out)
    for fname, data in (("results-by-round.csv", rows), ("results-summary.csv", summary)):
        with open(os.path.join(HERE, fname), "w", newline="") as f:
            w = csv.DictWriter(f, list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    pilot = []
    for path in sorted(glob.glob(f"{HERE}/pilot/*-*/")) + [f"{HERE}/runs/{t}/r0-greedy/" for t in ("ministral3-8b", "minicpmv-8b")]:
        events = [json.load(open(f)) for f in glob.glob(f"{path}events/*.json")]
        best = localization(events, truth, arms=("names-only", "all-views"))
        meta = json.load(open(f"{path}run.json"))
        pilot.append({"run": os.path.relpath(path, HERE).rstrip("/"), "box_format": meta.get("box_format", "orig"),
                      "valid_of10": sum(e["status"] == "ok" and e["case"].startswith("scene") and e["arm"] in ("names-only", "all-views") for e in events),
                      "boxes_iou50_of36": sum(b >= 0.5 for b in best), "median_best_iou": round(st.median(best), 3)})
    with open(os.path.join(HERE, "pilot-box-formats.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, list(pilot[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(pilot)
    for s in summary:
        print(s)
    for p in pilot:
        print(p)


if __name__ == "__main__":
    main(sys.argv[1])
