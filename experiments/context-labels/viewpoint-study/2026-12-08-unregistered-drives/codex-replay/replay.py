"""Run the frozen unregistered-drive captures through the project's Codex vision adapter."""
import argparse
import base64
import hashlib
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STUDY = ROOT.parent
sys.path.insert(0, str(STUDY.parents[3] / "scripts"))
from drive_codex_vision import infer

MODELS = ("gpt-6.2-astra", "gpt-6.2-sol")
ARMS = ("original", "capacity")



def write_event(path, event):
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(event, indent=2) + "\n")
    tmp.replace(path)


def run(job):
    case, model, arm, output = job
    prompt = (STUDY / "prompt.txt").read_text()
    if arm == "capacity":
        assert prompt.count("A: Blue WD\n") == 1
        prompt = prompt.replace("A: Blue WD\n", "A: Blue WD 1 TB\n")
    data = (STUDY / case["image"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == case["sha256"]
    content = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {
        "url": "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")}}]
    path = output / model / arm / (case["case"] + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    event = dict(model=model, catalog=arm, case=case["case"], source_sha256=case["sha256"],
                 prompt=prompt, reasoning_effort="low")
    if path.exists():
        saved = json.loads(path.read_text())
        if any(saved.get(k) != v for k, v in event.items()):
            raise ValueError(f"Existing event settings differ: {path}")
        return
    event["cli"] = subprocess.check_output(["codex", "--version"], text=True).strip()
    try:
        raw = infer({"model": model, "messages": [{"role": "user", "content": content}]}, event, 180)
        # Some CLI completions wrap the JSON in a Markdown fence.
        payload = raw.strip()
        if payload.startswith("```") and payload.endswith("```"):
            payload = payload.split("\n", 1)[1].removesuffix("```").strip()
        detections = json.loads(payload)["detections"]
        if not isinstance(detections, list):
            raise ValueError("Expected an array of detections")
        for detection in detections:
            box = detection["box"]
            if not isinstance(box, list) or len(box) != 4 or not all(type(x) in (int, float) for x in box):
                raise ValueError("Invalid pixel box")
            if not (0 <= box[0] < box[2] <= case["width"] and 0 <= box[1] < box[3] <= case["height"]):
                raise ValueError("Box outside source image or degenerate")
            if detection["key"] not in ("A", "B", "C", "D", "unknown"):
                raise ValueError("Invalid identity key")
        event.update(status="ok", detections=detections)
    except (ValueError, KeyError, TypeError, OSError) as error:
        event.update(status="failed", error=str(error))
    write_event(path, event)
    print(model, arm, case["case"], event["status"], event.get("error", "")[:160], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="Restrict to a single case ID")
    parser.add_argument("--catalog", choices=ARMS)
    parser.add_argument("--output", type=Path, default=ROOT / "events", help="Event directory; existing responses are reused")
    parser.add_argument("--check", action="store_true", help="Verify inputs and count pending jobs offline")
    args = parser.parse_args()
    plan = json.loads((ROOT / "plan.json").read_text())
    jobs = [(c, model, arm, args.output) for c in plan if not args.case or c["case"] == args.case
            for model in MODELS for arm in ARMS if not args.catalog or args.catalog == arm]
    if not jobs:
        parser.error("No cases matched")
    if args.check:
        for c in plan:
            if hashlib.sha256((STUDY / c["image"]).read_bytes()).hexdigest() != c["sha256"]:
                raise ValueError(f"Image checksum mismatch: {c['case']}")
        saved = sum((out / mod / arm / (c["case"] + ".json")).is_file() for c, mod, arm, out in jobs)
        print(f"{len(plan)} verified photos; {saved}/{len(jobs)} saved requests; {len(jobs)-saved} pending")
        sys.exit(0)
    random.Random(20261208).shuffle(jobs)
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(run, jobs))
