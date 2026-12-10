"""Audit historical comparability and the covered drive using the combined exports."""
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
DATA = ROOT / "experiments/context-labels/viewpoint-study/2026-12-08-unregistered-drives/results"
with (DATA/"vlm-all-runs.csv").open(encoding="utf-8-sig") as f:
    records = list(csv.DictReader(f))
keys = ("study","model","photo","condition")
old = {tuple(r[k] for k in keys):r for r in records if r["phase"]=="full" and r["model"].startswith("gpt-6.2-")}
for task in ("sheets","capacity"):
    matched = Counter()
    for r in records:
        if not (r["run"].startswith("astra-sol-15/") and r["run"].endswith("/"+task) and r["repeat"]=="1"):
            continue
        baseline = old[tuple(r[k] for k in keys)]
        matched["rows"] += 1
        for k in ("prompt","scorer","input_image_sha256_in_order","reasoning_effort","runtime","timeout_s"):
            matched[k] += r[k]==baseline[k]
    print(task,dict(matched))
for model in ("gpt-6.2-astra","gpt-6.2-sol"):
    print(model,"historical repeat IDs",sorted({r["repeat"] for r in old.values() if r["model"]==model}))
    for arm in ("names-only","all-views"):
        selected = [r for r in records if r["run"]==f"astra-sol-15/{model}/sheets" and r["photo"]=="scene04"
                    and r["condition"]==arm and r["request_status"]=="ok"]
        for n in (15,20):
            subset = [r for r in selected if int(r["repeat"])<=n]
            hits = sum(any(m["confirmed_key"]=="C" and m["id_correct"] and m["display_matches_body"]
                           for m in json.loads(r["matches"])) for r in subset)
            print(model,arm,"scene04 covered C",hits,"/",len(subset))
    print("original focal rows across gallery conditions",Counter(r["staging_condition"] for r in old.values()
          if r["model"]==model and r["split"]=="rows"))
