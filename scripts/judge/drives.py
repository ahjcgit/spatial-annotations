"""Prepare a four-drive session and enroll crops from the RayNeo capture workflow."""

import csv
import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from app.identity.tracker import valid_box
from . import data

ALIASES = "ABCD"
VIEWS = ("face", "oblique", "back")


def prepare(root, seed):
    data.fresh(root)
    rng = random.Random(seed)
    enrollment = data.fresh(root / "enrollment")
    ids = [f"{alias}-{view}" for alias in ALIASES for view in VIEWS]
    data.save(enrollment / "observations.json", {"cases": [{"id": key} for key in ids]})
    with (root / "registry.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("alias", "physical_label", "display_note"))
        writer.writerows((alias, "", "") for alias in ALIASES)

    for split in ("development", "evaluation"):
        folder = root / split
        study = data.blank(folder, ALIASES)
        study["split"] = split
        rows, truth = [], {}
        conditions = ("label-facing", "oblique", "label-hidden", "absent", "covered")
        for index, condition in enumerate(conditions):
            targets = ALIASES if split == "evaluation" else [ALIASES[index % len(ALIASES)]]
            slots = rng.sample(range(4), 4)
            for target, slot in zip(targets, slots):
                others = [alias for alias in ALIASES if alias != target]
                rng.shuffle(others)
                others.insert(slot, target)
                rows.append((condition, "".join(others), slot + 1))
        rng.shuffle(rows)
        with (folder / "operator.csv").open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("case", "condition", "staged_order_left_to_right", "focal_slot"))
            for i, (condition, order, slot) in enumerate(rows, 1):
                key = f"t{i:02}"
                writer.writerow((key, condition, order, slot))
                study["cases"].append(dict(id=key, take=key, image=f"images/{key}.jpg",
                                           box=None, time_ms=None, prior=None, gap=True,
                                           deadline_ms=None, second=None))
                truth[key] = dict(condition=condition, stage="test", body=None, identifiable=None)
        data.save(folder / "observations.json", study)
        data.save(folder / "truth.json", truth)


def enroll(root, case, source, box):
    enrollment = root / "enrollment"
    cases = data.read(enrollment / "observations.json")["cases"]
    if case not in {c["id"] for c in cases}:
        raise ValueError("Unknown enrollment case")
    alias, view = case.split("-")
    reference = Path("refs") / f"{alias}-{VIEWS.index(view) + 1}.jpg"
    destinations = [root / split / reference for split in ("development", "evaluation")]
    if any((path.parent.parent / "seal.json").exists() for path in destinations):
        raise ValueError("Gallery is sealed")
    with Image.open(source) as image:
        upright = ImageOps.exif_transpose(image).convert("RGB")
        valid_box(box, upright.size)
        buffer = BytesIO()
        upright.crop(tuple(box)).save(buffer, "JPEG", quality=95)
    payload = buffer.getvalue()
    if any(path.exists() and path.read_bytes() != payload for path in destinations):
        raise ValueError("A different crop is already enrolled for this view")
    for path in destinations:
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(payload)
