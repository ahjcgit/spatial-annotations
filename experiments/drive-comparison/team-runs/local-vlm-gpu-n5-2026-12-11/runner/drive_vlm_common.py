"""Shared input validation, file formats and source-pixel box matching."""

import hashlib
import json


def read(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def detections(content, size):
    obj = json.loads(content)
    if not isinstance(obj, dict) or not isinstance(obj.get("detections"), list):
        raise TypeError("Expected a detections array")
    predictions = []
    for item in obj["detections"]:
        if not isinstance(item, dict) or item.get("alias") not in (
            "A",
            "B",
            "C",
            "D",
            "unknown",
        ):
            raise ValueError("Invalid alias")
        box = item.get("bbox_1000")
        if (
            not isinstance(box, list)
            or len(box) != 4
            or not all(type(v) in (int, float) and 0 <= v <= 1000 for v in box)
            or box[0] >= box[2]
            or box[1] >= box[3]
        ):
            raise ValueError("Invalid normalized bounding box")
        pixels = [round(v * dim / 1000) for v, dim in zip(box, size * 2)]
        if pixels[0] >= pixels[2] or pixels[1] >= pixels[3]:
            raise ValueError("Empty source-pixel bounding box")
        predictions.append({"alias": item["alias"], "box": pixels})
    return predictions


def intersect_over_union(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    area = sum((r - l) * (bottom - t) for l, t, r, bottom in (a, b))
    return intersection / (area - intersection)


def pair(preds, refs):
    candidates = sorted(
        (
            (intersect_over_union(p["box"], r["box"]), i, j)
            for i, p in enumerate(preds)
            for j, r in enumerate(refs)
        ),
        reverse=True,
    )
    used_p, used_r, matches = set(), set(), []
    for score, i, j in candidates:
        if score >= 0.5 and i not in used_p and j not in used_r:
            used_p.add(i)
            used_r.add(j)
            matches.append(
                {
                    "pred": i,
                    "ref": j,
                    "iou": score,
                    "id_correct": preds[i]["alias"] == refs[j]["truth"],
                }
            )
    return matches
