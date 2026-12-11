"""Frozen public inputs for the viewer-specific stress replay."""

import base64
import hashlib
import json
import random
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(
    0, str(ROOT / "experiments/drive-comparison/team-runs/local-vlm-2026-12-10")
)
import repeat as prior


CPU_METHODS = ("sift", "nanodet-squeezenet", "yolox-s-squeezenet")
BBOX_1000_MODELS = ("qwen3-vl-8b",)
# 20 passes, with 129 calls for each VLM and 77 for each CPU method per pass.
EXPECTED_CALLS = 20 * (3 * 129 + len(CPU_METHODS) * 77)
EXPECTED_PAIRS = EXPECTED_CALLS + 20 * 52


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare():
    cases, inputs = {}, {}
    with zipfile.ZipFile(prior.KIT) as archive:
        kit = zipfile.Path(archive) / "plan"
        plan = json.loads((kit / "plan.json").read_text())
        truth = json.loads((kit / "truth.json").read_text())
        sheets = {
            name: (kit / name).read_bytes()
            for name in ("front.jpg", "angled.jpg", "back.jpg")
        }
        assert all(sha(raw) == plan["files"][name] for name, raw in sheets.items())
        for case in plan["cases"]:
            cid = case["id"]
            target = f"targets/{cid}.jpg"
            raw = (kit / target).read_bytes()
            assert sha(raw) == plan["files"][target]
            key = "registered-" + cid
            cases[key] = dict(
                task="registered",
                split=case["split"],
                condition=truth[cid].get("condition", "whole-scene"),
                truth=truth[cid],
                photo_sha256=sha(raw),
                source=str(prior.KIT.relative_to(ROOT)) + "!/plan/" + target,
            )
            for arm, refs in [
                ("names-only", []),
                ("front-only", [sheets["front.jpg"]]),
                ("all-views", list(sheets.values())),
            ]:
                inputs[key, arm] = ((kit / "prompt.txt").read_text(), [*refs, raw])
    for case in prior.PLAN:
        cid = case["case"]
        key = "unregistered-" + cid
        file = prior.STUDY / case["image"]
        raw = file.read_bytes()
        assert sha(raw) == case["sha256"]
        cases[key] = dict(
            task="unregistered",
            split=case["split"],
            condition=case["split"],
            truth={"refs": prior.report.REFERENCE[cid]},
            photo_sha256=sha(raw),
            source=str(file.relative_to(ROOT)),
        )
        for arm, prompt in prior.ARMS.items():
            inputs[key, arm] = (prompt, [raw])
    assert len(cases) == 52 and len(inputs) == 129
    return cases, inputs


def body(model, prompt, images):
    content = [{"type": "text", "text": prompt}]
    for img in images:
        content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/jpeg;base64," + base64.b64encode(img).decode()
                },
            }
        )
    return {"model": model, "messages": [{"role": "user", "content": content}]}


def proposals(case, raw, method=None):
    if case["task"] == "registered":
        preds = prior.matrix.parse(raw, (480, 640), dict.fromkeys("ABCD"))
        # The catalog lookup gets only a recognized key. Inconsistent or withheld assignments suppress the overlay.
        for p in preds:
            p["overlay_key"] = p["alias"] if p["alias"] == p["label_key"] else None
        return preds
    if method in BBOX_1000_MODELS:
        # Qwen3-VL answers the pixel-box prompt on its native 0-1000 grid regardless of the instruction.
        answer = json.loads(raw)
        for d in answer.get("detections", []) if isinstance(answer, dict) else []:
            b = d.get("box") if isinstance(d, dict) else None
            if isinstance(b, list) and len(b) == 4 and all(type(v) in (float, int) for v in b):
                d["box"] = [b[0] * 480 / 1000, b[1] * 640 / 1000, b[2] * 480 / 1000, b[3] * 640 / 1000]
        raw = json.dumps(answer)
    reply = {"done": True, "message": {"content": raw}}
    return [
        dict(alias=d["key"], box=d["box"], overlay_key=d["key"], cue=d.get("cue"))
        for d in prior.predictions(reply, {"width": 480, "height": 640})
    ]


def schedule(keys, methods):
    for repeat in range(1, 21):
        jobs = [(repeat, method, *k) for k in keys for method in methods]
        random.Random(20261210 + repeat).shuffle(jobs)
        yield from jobs


def event_path(repeat, method, key, arm):
    return HERE / "events" / method / f"{repeat:02}" / f"{key}--{arm}.json"
