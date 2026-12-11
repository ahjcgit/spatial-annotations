"""Regenerate balanced Qwen comparison tables from the frozen local VLM replies."""
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
SETTINGS = json.loads((HERE.parent / "settings.json").read_text())
MANIFEST = HERE.parents[3] / "access-controlled-drives/stress-20/manifest.json"


def write(name, rows):
    with (HERE / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    raw = MANIFEST.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SETTINGS["manifest_sha256"]
    inputs = set(json.loads(raw)["inputs"])
    by_model = defaultdict(list)
    seen = defaultdict(set)
    cells = defaultdict(list)
    errors = Counter()
    with gzip.open(HERE / "traces.jsonl.gz", "rt") as stream:
        for line in stream:
            event = json.loads(line)
            model, rep = event["model"], event["repeat"]
            stimulus = event["photo"] + "/" + event["arm"]
            assert model in SETTINGS["models"] and 1 <= rep <= 20
            assert stimulus in inputs and stimulus not in seen[model, rep]
            assert event["reply"]["done"] and event["reply"]["model"] == model
            seen[model, rep].add(stimulus)
            if rep <= 17:
                by_model[model].append(event)
                cells[model, event["split"], event["arm"]].append(event)
                if not event["valid"]:
                    errors[model, event["invalid_reason"]] += 1
    coverage = []
    for model in SETTINGS["models"]:
        for rep in range(1,21):
            received = seen[model,rep]
            if rep <= 17:
                assert received == inputs
            coverage.append(dict(model=model, repeat=rep, saved=len(received),
                                 planned=len(inputs), balanced_comparison=int(rep<=17)))
    assert sum(r["saved"] for r in coverage) == 6747
    write("coverage.csv", coverage)
    runtime = []
    for model, events in sorted(by_model.items()):
        runtime.append(dict(model=model, replies=len(events), valid=sum(e["valid"] for e in events),
                            mean_seconds=round(mean(e["latency_ms"]/1000 for e in events),3),
                            mean_input_tokens=round(mean(e["reply"]["prompt_eval_count"] for e in events),2),
                            mean_output_tokens=round(mean(e["reply"]["eval_count"] for e in events),2)))
    write("runtime.csv",runtime)
    write("invalid-replies.csv",[dict(model=m,reason=k,count=v) for (m,k),v in sorted(errors.items())])
    summary=[]
    for (model, split, arm),events in sorted(cells.items()):
        good=[e for e in events if e["valid"]]
        row=dict(model=model,split=split,arm=arm,replies=len(events),valid=len(good),
                 correct="",opportunities="",correct_per_pass_mean="",correct_per_pass_sd="",
                 matched_boxes="")
        if split in ("rows","scenes"):
            metric="correct_focal_action" if split=="rows" else "correct_id_and_note"
            counts=Counter()
            for e in good:
                counts[e["repeat"]]+=e["scores"][metric]
            reps=[counts[i] for i in range(1,18)]
            row.update(correct=sum(reps),opportunities=(20 if split=="rows" else 18)*17,
                       correct_per_pass_mean=mean(reps),correct_per_pass_sd=stdev(reps))
            if split=="scenes":
                assert len(good)==len(events)
                row["matched_boxes"]=sum(e["scores"]["matched"] for e in good)
        summary.append(row)
    write("conditions.csv",summary)


if __name__=="__main__":
    main()
