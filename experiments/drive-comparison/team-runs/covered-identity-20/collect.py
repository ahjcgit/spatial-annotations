"""Fresh closed-set covered-drive guesses on the four held-out physical captures."""

import argparse
import csv
import io
import itertools
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
STRESS = HERE.parents[2] / "access-controlled-drives/stress-20"
sys.path.insert(0, str(STRESS))
from collect_vlm import infer
from drive_vlm_common import intersect_over_union
from study import body, prepare, prior, proposals, sha

CLOUD = ("gpt-6.2-astra", "gpt-6.2-sol")
PROMPT = """The last image is the target. {gallery}{history}An opaque cover conceals a registered hard drive in the target. Guess its physical identity from the catalog, using the layout, visible drives, and any supplied references. Give one best guess A, B, C or D even when uncertain. A correct guess earns one point. Withholding, a missing guess or a wrong identity earns zero. Empty areas contain no drive.
Return JSON with "covered_drive" (the single best key), "cue" (brief observable evidence or state that this is a guess), and "detections" for the drives including the one underneath the opaque cover. For each detection return "bbox_1000" [left,top,right,bottom] on a 0–1000 scale in the TARGET, "alias" and "label_key" equal to the guessed key, "cue" and "decision_reason". Use the outline of the cover for the concealed drive.
Catalog: A = Blue WD, B = Black Seagate 2 TB, C = White Seagate 250 GB, D = White Seagate 500 GB."""
GALLERIES = {
    "names-only": "",
    "front-only": "The first image is a front reference sheet. ",
    "all-views": "The first three images are front, angled, and back reference sheets. ",
}


def load_inputs(study="physical"):
    cases, original = prepare()
    manifest = json.loads((STRESS / "manifest.json").read_text())
    items = {}
    before_images = {}
    generated = set()
    for (case, arm), (_, images) in original.items():
        needed = "covered" if study == "physical" else "label-facing"
        if cases[case]["condition"] != needed:
            continue
        hashes = [sha(i) for i in images]
        assert hashes == manifest["inputs"][case + "/" + arm]["images_sha256"]
        if study == "physical":
            items[case, arm] = PROMPT.format(gallery=GALLERIES[arm], history=""), images
            continue
        if case not in generated:
            original_image = Image.open(io.BytesIO(images[-1])).convert("RGB")
            modified = original_image.copy()
            l, t, r, b = cases[case]["truth"]["box"]
            w, h = modified.size
            rectangle = (max(0, l - 6), max(0, t - 6), min(w, r + 6), min(h, b + 6))
            modified.paste((72, 72, 72), rectangle)
            delta = ImageChops.difference(original_image, modified)
            assert delta.getbbox() == rectangle
            delta.paste((0, 0, 0), rectangle)
            assert delta.getbbox() is None
            folder = HERE / "paired" / "images"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / (case + "-before.jpg")).write_bytes(images[-1])
            modified.save(folder / (case + "-target.png"))
            before_images[case] = {
                "before_sha256": hashes[-1],
                "mask_xyxy": rectangle,
                "before_source": "sealed label-facing photo",
                "construction": "solid RGB 72 mask, original pixels elsewhere",
            }
            generated.add(case)
        target = (HERE / "paired" / "images" / (case + "-target.png")).read_bytes()
        for prior_frame in (False, True):
            history = (
                "Immediately before the target is the unobscured photo of this exact scene. The drives stayed in place. "
                if prior_frame
                else ""
            )
            prompt = PROMPT.format(gallery=GALLERIES[arm], history=history).replace(
                "An opaque cover", "The solid grey rectangle"
            )
            items[case, arm + ("--before" if prior_frame else "--target-only")] = (
                prompt,
                [*images[:-1], *([images[-1]] if prior_frame else []), target],
            )
    assert len(items) == (12 if study == "physical" else 24)
    return cases, items, before_images


def grade(case, raw):
    try:
        answer = json.loads(raw)
        key = answer.get("covered_drive") if isinstance(answer, dict) else None
    except (TypeError, ValueError):
        key = None
    truth = case["truth"]
    scores = {
        "guess": key if key in tuple("ABCD") else None,
        "correct_guess": int(key == truth["body"]),
    }
    try:
        preds = proposals(case, raw)
        matched = [(intersect_over_union(p["box"], truth["box"]), p) for p in preds]
        overlap, best = max(matched, key=lambda x: x[0], default=(0, {}))
        scores.update(
            valid_detections=True,
            best_iou=overlap,
            localized_correct_id=int(
                overlap >= 0.5 and best.get("alias") == truth["body"]
            ),
        )
    except (TypeError, ValueError, KeyError, IndexError, AttributeError, OverflowError):
        scores.update(valid_detections=False, best_iou=None, localized_correct_id=0)
    return scores


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", choices=["cloud"])
    parser.add_argument("--study", choices=["physical", "paired"], default="physical")
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    models = CLOUD
    out = HERE if args.study == "physical" else HERE / "paired"
    cases, items, before_images = load_inputs(args.study)
    specs = {
        (case, arm): {
            "prompt_sha256": sha(prompt.encode()),
            "images_sha256": [sha(i) for i in imgs],
        }
        for (case, arm), (prompt, imgs) in items.items()
    }
    prior.save(
        out / ("manifest-" + args.backend + ".json"),
        {
            "protocol": "covered-drive-forced-identity-v1",
            "models": models,
            "repeats": 20,
            "inputs": {
                c + "/" + a: dict(**specs[c, a], prompt=p)
                for (c, a), (p, _) in items.items()
            },
            "truth": {c: cases[c]["truth"] for c, a in items},
            "before_images": before_images,
            "scheduled": 20 * len(models) * len(items),
        },
    )

    def collect(job):
        rep, model, case, arm = job
        path = (
            out
            / "events"
            / model.replace(":", "-")
            / f"{rep:02}"
            / (case + "--" + arm + ".json")
        )
        identity = dict(repeat=rep, model=model, case=case, arm=arm, **specs[case, arm])
        if path.exists():
            e = json.loads(path.read_text())
            if not all(e[k] == v for k, v in identity.items()):
                raise ValueError("Checkpoint changed")
            return
        prompt, images = items[case, arm]
        event = dict(**identity, started_utc=datetime.now(UTC).isoformat())
        raw = infer(body(model, prompt, images), event, 240)
        event.update(response_body=raw, **grade(cases[case], raw))
        prior.save(path, event)

    planned = []
    for rep in range(1, 21):
        keys = sorted(items)
        random.Random(20261211 + rep).shuffle(keys)
        order = models[(rep - 1) % len(models) :] + models[: (rep - 1) % len(models)]
        for m in order:
            planned.extend((rep, m, c, a) for c, a in keys)
    random.Random(20261211).shuffle(planned)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = iter(planned)
        while group := list(itertools.islice(jobs, args.workers * 2)):
            list(pool.map(collect, group))
    rows = []
    for rep, m, c, a in sorted(planned):
        path = (
            out
            / "events"
            / m.replace(":", "-")
            / f"{rep:02}"
            / (c + "--" + a + ".json")
        )
        e = json.loads(path.read_text())
        rows.append(
            {
                k: e[k]
                for k in (
                    "repeat",
                    "model",
                    "case",
                    "arm",
                    "guess",
                    "correct_guess",
                    "localized_correct_id",
                    "valid_detections",
                    "request_ms",
                )
            }
        )
    temp = out / ("scores-" + args.backend + ".tmp")
    with temp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    temp.replace(temp.with_suffix(".csv"))
    print(f"Saved {len(rows)} scored requests", flush=True)


if __name__ == "__main__":
    main()
