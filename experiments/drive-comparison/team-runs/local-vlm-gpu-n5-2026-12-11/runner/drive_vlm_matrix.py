"""Paired full-frame drive experiments using a frozen enrollment catalog."""

import argparse
import base64
import csv
import io
import json
import math
import os
import platform
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from drive_vlm_common import detections, digest, intersect_over_union, pair, read, save

ARMS = ("all-views", "front-only", "names-only")
VIEWS = ("front", "angled", "back")
PROMPT = """Inspect the last image, the unmarked target scene. Every drive in this closed-set experiment is one of the registered drives below. Locate every visible drive, including partially covered drives. Give one bounding box per drive. Some registered drives can be absent.
For each drive choose the single best catalog key even if confidence is low, and set both alias and label_key to that key. Include a brief observable cue and a short reason for the choice. Each present drive requires the correct box, identity and note. Giving up, withholding a note, or missing a present drive earns zero for that drive. Leave empty locations unmarked. Return an empty list only when the entire target photo contains no drives.
Return JSON only, with this structure: {"detections":[{"bbox_1000":[100,200,400,500],"alias":"A","label_key":"A","cue":"visible detail","decision_reason":"reason for this choice"}]}. The example illustrates format. Use the actual keys and boxes from the target. Coordinates are left, top, right, bottom on a 0 to 1000 scale for each axis.
Catalog:
"""
VERSION = "drive-label-attribution-v4"
SCORING = "closed-set-id-and-note-v2"

# n=5 extension: sampling settings and alternative box formats. Boxes in every
# format are converted to the kit's 0-1000 bbox_1000 before the unchanged scorer runs.
BOX_FORMAT = "orig"
ORIG_FORMAT = 'Return JSON only, with this structure: {"detections":[{"bbox_1000":[100,200,400,500],"alias":"A","label_key":"A","cue":"visible detail","decision_reason":"reason for this choice"}]}. The example illustrates format. Use the actual keys and boxes from the target. Coordinates are left, top, right, bottom on a 0 to 1000 scale for each axis.'
FORMATS = {
    "box2d": ('Return JSON only, with this structure: {"detections":[{"box_2d":[x_min,y_min,x_max,y_max],"alias":"A","label_key":"A","cue":"visible detail","decision_reason":"reason for this choice"}]}. '
              'Replace x_min, y_min, x_max, y_max with integers: the drive\'s left, top, right and bottom edges in the target image, normalized between 0 and 1000 on each axis.'),
    "pixel": ('Return JSON only, with this structure: {"detections":[{"bbox_px":[x_min,y_min,x_max,y_max],"alias":"A","label_key":"A","cue":"visible detail","decision_reason":"reason for this choice"}]}. '
              'The target image is {w} pixels wide and {h} pixels tall. Replace x_min, y_min, x_max, y_max with integer pixel coordinates of the drive\'s left, top, right and bottom edges in the target image.'),
    "unit": ('Return JSON only, with this structure: {"detections":[{"bbox":[x_min,y_min,x_max,y_max],"alias":"A","label_key":"A","cue":"visible detail","decision_reason":"reason for this choice"}]}. '
             'Replace x_min, y_min, x_max, y_max with decimals between 0 and 1: the drive\'s left, top, right and bottom edges as fractions of the target image width and height.'),
}
KEYS = {"box2d": "box_2d", "pixel": "bbox_px", "unit": "bbox"}


def prompt_text(text, size):
    if BOX_FORMAT == "orig":
        return text
    if text.count(ORIG_FORMAT) != 1:
        raise ValueError("Prompt does not contain the expected format sentence")
    return text.replace(ORIG_FORMAT, FORMATS[BOX_FORMAT].replace("{w}", str(size[0])).replace("{h}", str(size[1])))


def to_bbox_1000(content, size):
    """Rewrite boxes from the requested format into bbox_1000 (clamped to the image)."""
    if BOX_FORMAT == "orig":
        return content
    obj = json.loads(content)
    if not isinstance(obj, dict) or not isinstance(obj.get("detections"), list):
        return content
    key = KEYS[BOX_FORMAT]
    for item in obj["detections"]:
        if not isinstance(item, dict):
            continue
        box = item.pop(key, None)
        if box is None and "bbox_1000" in item:
            box = item.pop("bbox_1000")
        if isinstance(box, list) and len(box) == 4 and all(type(v) in (int, float) for v in box):
            if BOX_FORMAT == "pixel":
                scale = [1000 / size[0], 1000 / size[1]] * 2
            elif BOX_FORMAT == "unit":
                scale = [1000] * 4
            else:
                scale = [1] * 4
            box = [min(1000, max(0, round(v * f, 1))) for v, f in zip(box, scale)]
        item["bbox_1000"] = box
    return json.dumps(obj)


def sha(path):
    return digest(path.read_bytes())


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def catalog(out, verified):
    """Materialize a research database from the archived registry and original JPEG crops."""
    from drive_comparison import FIELD, ROOT
    from PIL import Image, ImageDraw, ImageOps

    records = list(
        csv.DictReader(io.StringIO(verified(FIELD / "registry.csv").decode()))
    )
    notes = read(ROOT / "experiments/drive-comparison/display-notes.json")
    if set(notes) != {r["alias"] for r in records}:
        raise ValueError("Display notes must cover the four registered drives")
    with sqlite3.connect(out / "catalog.sqlite") as db:
        db.execute(
            "CREATE TABLE objects (key TEXT PRIMARY KEY, description TEXT, display_label TEXT)"
        )
        db.execute(
            "CREATE TABLE photos (object_key TEXT, view TEXT, jpeg BLOB, PRIMARY KEY(object_key,view))"
        )
        for r in records:
            key = r["alias"]
            db.execute(
                "INSERT INTO objects VALUES (?,?,?)",
                (key, r["physical_label"], notes[key]),
            )
            for i, view in enumerate(VIEWS, 1):
                jpeg = verified(FIELD / "evaluation/refs" / f"{key}-{i}.jpg")
                db.execute("INSERT INTO photos VALUES (?,?,?)", (key, view, jpeg))
        entries = db.execute(
            "SELECT key,description FROM objects ORDER BY key"
        ).fetchall()
        for view in VIEWS:
            sheet = Image.new("RGB", (720, 600), "white")
            draw = ImageDraw.Draw(sheet)
            for i, (key, jpeg) in enumerate(
                db.execute(
                    "SELECT object_key,jpeg FROM photos WHERE view=? ORDER BY object_key",
                    (view,),
                )
            ):
                x, y = (i % 2) * 360, (i // 2) * 300
                with Image.open(io.BytesIO(jpeg)) as original:
                    tile = ImageOps.contain(original.convert("RGB"), (352, 265))
                sheet.paste(
                    tile,
                    (x + (360 - tile.width) // 2, y + 30 + (265 - tile.height) // 2),
                )
                draw.text(
                    (x + 10, y + 7), f"{key}  /  {view}", fill="black", stroke_width=0
                )
            sheet.save(out / f"{view}.jpg", quality=92)
    (out / "prompt.txt").write_text(PROMPT + "\n".join(f"{k}: {d}" for k, d in entries))


def plan(a):
    from drive_comparison import FIELD, ROOT
    from drive_vlm_loop import GALLERY, study
    from PIL import Image

    if a.repeats < 1:
        raise ValueError("Repeats must be positive")
    _, _, scenes, original = study()
    checks = {
        name: h
        for h, name in (
            line.split(None, 1)
            for line in (FIELD / "SHA256SUMS").read_text().splitlines()
        )
    }

    def verified(path):
        raw = path.read_bytes()
        if digest(raw) != checks[str(path.relative_to(FIELD))]:
            raise ValueError(f"Changed archive input: {path.name}")
        return raw

    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "targets").mkdir()
    catalog(a.out, verified)
    truth = {}
    cases = []
    history = {
        "archive_directory": str(FIELD.relative_to(ROOT)),
        "archive_manifest_sha256": original["archive_sha256"],
        "original_setup": read(GALLERY / "run-info.json"),
        "original_model": read(GALLERY / "model-provenance.json"),
        "original_database": read(GALLERY / "database.json"),
        "original_archive_commit": "734cbae5ff5cf4b958066e4403f9d1a83410430c",
        "scenes": {},
    }
    field_rows = {
        r["scene"]: r
        for r in csv.DictReader(
            io.StringIO(verified(FIELD / "scene-results.csv").decode())
        )
    }
    for c in scenes:
        key = c["id"]
        if a.cases and key not in a.cases:
            continue
        (a.out / "targets" / f"{key}.jpg").write_bytes(c["photo"])
        cases.append({"id": key, "split": "scenes", "size": c["size"]})
        truth[key] = {"refs": c["refs"]}
        history["scenes"][key] = {
            "measurements": field_rows[key],
            "timing": read(c["record"] / "timing.json"),
            "records": str(c["record"].relative_to(FIELD)),
            "attempt_notes": (
                verified(c["record"] / "model-attempts.txt").decode().strip()
                if (c["record"] / "model-attempts.txt").is_file()
                else None
            ),
        }
    evaluation = FIELD / "evaluation"
    rows = json.loads(verified(evaluation / "observations.json"))
    answers = json.loads(verified(evaluation / "truth.json"))
    for c in rows["cases"]:
        key = c["id"]
        if a.cases and key not in a.cases:
            continue
        jpeg = verified(evaluation / c["image"])
        (a.out / "targets" / f"{key}.jpg").write_bytes(jpeg)
        with Image.open(io.BytesIO(jpeg)) as image:
            cases.append({"id": key, "split": "rows", "size": image.size})
        truth[key] = dict(answers[key], box=c["box"])
    if a.cases:
        selected = set(a.cases)
        if not selected <= truth.keys():
            raise ValueError(f"Unknown case IDs: {sorted(selected - truth.keys())}")
        cases = [c for c in cases if c["id"] in selected]
        truth = {c["id"]: truth[c["id"]] for c in cases}
    save(a.out / "truth.json", truth)
    save(a.out / "historical.json", history)
    jobs = []
    rng = random.Random(a.seed)
    for rep in range(1, a.repeats + 1):
        ordered = rng.sample(cases, len(cases))
        # Rotate arm order across images; each block visits every image before its next arm.
        for block in range(len(ARMS)):
            for i, c in enumerate(ordered):
                arm = ARMS[(block + i + rep - 1) % len(ARMS)]
                jobs.append(
                    {
                        "id": f"r{rep:02d}-{c['id']}-{arm}",
                        "case": c["id"],
                        "arm": arm,
                        "repeat": rep,
                    }
                )
    files = {
        f.relative_to(a.out).as_posix(): sha(f)
        for f in sorted(a.out.rglob("*"))
        if f.is_file()
    }
    save(
        a.out / "plan.json",
        {
            "protocol": VERSION,
            "cases": cases,
            "seed": a.seed,
            "repeats": a.repeats,
            "jobs": jobs,
            "files": files,
        },
    )
    print(
        f"{len(cases)} target photos × 3 conditions × {a.repeats} repeat(s) = {len(jobs)} requests per model. {a.out}"
    )


def image_item(path):
    url = "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": url}}


def request_body(folder, job, model, settings, size=None):
    views = {"all-views": VIEWS, "front-only": VIEWS[:1], "names-only": ()}[job["arm"]]
    content = [{"type": "text", "text": prompt_text((folder / "prompt.txt").read_text(), size)}]
    content.extend(image_item(folder / f"{v}.jpg") for v in views)
    content.append(image_item(folder / "targets" / (job["case"] + ".jpg")))
    return {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        **settings,
    }


def parse(content, size, labels):
    answer = json.loads(content)
    if isinstance(answer, dict) and (
        answer.get("refusal") or answer.get("abstain") or answer.get("abstained")
    ):
        raise ValueError("Model declined the request")
    content = to_bbox_1000(content, size)
    answer = json.loads(content)
    boxes = detections(content, tuple(size))
    for pred, d in zip(boxes, answer["detections"], strict=True):
        key = d["label_key"]
        if key is not None and (not isinstance(key, str) or key not in labels):
            raise ValueError("Unknown catalog label")
        for field in ("cue", "decision_reason"):
            if not isinstance(d.get(field), str) or not d[field].strip():
                raise ValueError(f"Missing {field}")
        pred.update(
            label_key=key,
            display_label=labels.get(key),
            cue=d["cue"],
            decision_reason=d["decision_reason"],
        )
    return boxes


def score(case, truth, preds, valid):
    """Score complete scenes and focal annotations in separate populations."""
    if not valid:
        preds = []
    if case["split"] == "scenes":
        refs = truth["refs"]
        pairs = pair(preds, refs)
        correct = sum(m["id_correct"] for m in pairs)
        matched_labels = [
            (preds[m["pred"]]["label_key"], refs[m["ref"]]["truth"]) for m in pairs
        ]
        shown = sum(p["label_key"] is not None for p in preds)
        right = sum(k == target for k, target in matched_labels)
        for match in pairs:
            prediction, ref = preds[match["pred"]], refs[match["ref"]]
            match.update(
                confirmed_key=ref["truth"],
                displayed_key=prediction["label_key"],
                display_matches_body=prediction["label_key"] == ref["truth"],
            )
        joint = sum(m["id_correct"] and m["display_matches_body"] for m in pairs)
        abstentions = sum(
            preds[m["pred"]]["alias"] == "unknown"
            or preds[m["pred"]]["label_key"] is None
            for m in pairs
        )
        return {
            "targets": len(refs),
            "present_failures": len(refs) - joint,
            "present_abstentions": abstentions,
            "proposals": len(preds),
            "matched": len(pairs),
            "missed": len(refs) - len(pairs),
            "unmatched": len(preds) - len(pairs),
            "identified": correct,
            "correct_id_and_note": joint,
            "labels_shown": shown,
            "labels_on_correct_body": right,
            "wrong_or_unmatched_labels": shown - right,
            "wrong_matched_labels": sum(
                k is not None and k != target for k, target in matched_labels
            ),
            "unmatched_labels": shown - sum(k is not None for k, _ in matched_labels),
            "matched_withheld": sum(k is None for k, _ in matched_labels),
        }, pairs
    hits = [
        (intersect_over_union(p["box"], truth["box"]), i) for i, p in enumerate(preds)
    ]
    hits = sorted(((iou, i) for iou, i in hits if iou >= 0.5), reverse=True)
    best = preds[hits[0][1]] if hits else None
    labels = [
        preds[i]["label_key"] for _, i in hits if preds[i]["label_key"] is not None
    ]
    body = truth["body"]
    present = body != "none"
    correct_id = valid and present and best is not None and best["alias"] == body
    correct_note = (
        valid
        and present
        and best is not None
        and best["label_key"] == body
        and len(labels) == 1
    )
    empty_clear = valid and not present and not hits
    return {
        "present": int(present),
        "empty": int(not present),
        "located_present": int(present and best is not None),
        "identified_present": int(correct_id),
        "present_correct_note": int(correct_note),
        "present_correct_id_and_note": int(correct_id and correct_note),
        "present_no_note": int(valid and present and not labels),
        "empty_with_detection": int(not present and bool(hits)),
        "empty_no_note": int(valid and not present and not labels),
        "empty_correct": int(empty_clear),
        "present_failures": int(present and not (correct_id and correct_note)),
        "present_abstentions": int(
            present
            and best is not None
            and (best["alias"] == "unknown" or best["label_key"] is None)
        ),
        "empty_with_note": int(not present and bool(labels)),
        "correct_focal_action": int((correct_id and correct_note) or empty_clear),
    }, [{"pred": i, "iou": iou} for iou, i in hits]


def call(client, url, body, event):
    start = time.monotonic_ns()
    cpu_start = time.process_time_ns()
    try:
        response = client.post(url, json=body)
    finally:
        event["request_ms"] = (time.monotonic_ns() - start) / 1e6
        event["client_process_cpu_ms"] = (time.process_time_ns() - cpu_start) / 1e6
    event.update(http_status=response.status_code, response_body=response.text)
    response.raise_for_status()
    return completion_content(response.json(), event)


def completion_content(reply, event):
    event.update(
        reported_model=reply.get("model"),
        usage=reply.get("usage"),
        provider_timings=reply.get("timings"),
        fingerprint=reply.get("system_fingerprint"),
        provider_request_id=reply.get("id"),
    )
    if event["usage"] is not None and not isinstance(event["usage"], dict):
        event["usage"] = None
    choice = reply["choices"][0]
    message = choice["message"]
    if message.get("refusal"):
        raise ValueError("Model refused the request")
    event["provider_reasoning"] = {
        k: v
        for k, v in message.items()
        if k
        in ("reasoning", "reasoning_content", "reasoning_summary", "reasoning_details")
    } or None
    if choice.get("finish_reason") != "stop":
        raise ValueError("Incomplete completion")
    return message["content"]


def summarize(out, events):
    rows = []
    groups = defaultdict(list)
    for e in events:
        groups[(e["arm"], e["split"], e["repeat"])].append(e)
        usage = e["usage"] or {}
        rows.append(
            dict(
                job=e["id"],
                case=e["case"],
                arm=e["arm"],
                split=e["split"],
                repeat=e["repeat"],
                status=e["status"],
                condition=e.get("condition"),
                request_ms=e["request_ms"],
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                **e["scores"],
            )
        )
    # The two splits deliberately have different score columns.
    columns = dict.fromkeys(k for row in rows for k in row)
    write_csv(out / "decisions.csv", [{k: r.get(k) for k in columns} for r in rows])
    summary = []
    for (arm, split, rep), group in sorted(groups.items()):
        totals = {k: sum(e["scores"][k] for e in group) for k in group[0]["scores"]}
        durations = [e["request_ms"] for e in group if e["status"] == "ok"]
        usage = {}
        for k in ("prompt_tokens", "completion_tokens"):
            values = [(e["usage"] or {}).get(k) for e in group]
            known = [v for v in values if type(v) is int]
            usage[k + "_reported"] = sum(known) if known else None
            usage[k + "_requests_reporting"] = len(known)
        summary.append(
            dict(
                arm=arm,
                split=split,
                repeat=rep,
                attempts=len(group),
                valid=len(durations),
                median_valid_request_ms=statistics.median(durations)
                if durations
                else None,
                **usage,
                **totals,
            )
        )
    for row in summary:
        denominators = (
            {
                "box_precision": ("matched", "proposals"),
                "id_and_note_accuracy": ("correct_id_and_note", "targets"),
                "box_recall": ("matched", "targets"),
                "identity_coverage": ("identified", "targets"),
                "correct_display_coverage": ("labels_on_correct_body", "targets"),
                "display_precision": ("labels_on_correct_body", "labels_shown"),
            }
            if row["split"] == "scenes"
            else {
                "present_id_and_note_rate": ("present_correct_id_and_note", "present"),
                "empty_correct_rate": ("empty_correct", "empty"),
                "empty_no_note_rate": ("empty_no_note", "empty"),
                "focal_action_accuracy": ("correct_focal_action", "attempts"),
            }
        )
        for name, (num, den) in denominators.items():
            row[name] = row[num] / row[den] if row[den] else None
    save(out / "summary.json", summary)
    by_case = defaultdict(dict)
    for e in events:
        by_case[(e["case"], e["repeat"])][e["arm"]] = e
    differences = []
    for (case, rep), arms in by_case.items():
        for first, second in (
            ("front-only", "names-only"),
            ("all-views", "front-only"),
            ("all-views", "names-only"),
        ):
            left, right = arms[first], arms[second]
            metric = (
                "correct_id_and_note"
                if left["split"] == "scenes"
                else "correct_focal_action"
            )
            both_valid = left["status"] == right["status"] == "ok"
            differences.append(
                {
                    "case": case,
                    "split": left["split"],
                    "repeat": rep,
                    "arm": first,
                    "baseline": second,
                    "both_valid": both_valid,
                    "metric": metric,
                    "count_difference": left["scores"][metric]
                    - right["scores"][metric],
                    "request_ms_difference": left["request_ms"] - right["request_ms"]
                    if both_valid
                    else None,
                }
            )
    write_csv(out / "paired.csv", differences)
    return summary


def lock_run(lock):
    """The OS releases this exclusive lock when the handle closes, including after a crash."""
    if os.name == "nt":
        import msvcrt

        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def agent_content(command, body, event, timeout):
    import tempfile

    with tempfile.TemporaryDirectory(prefix="drive-vlm-") as work:
        start = time.monotonic_ns()
        try:
            result = subprocess.run(
                command,
                input=json.dumps(body),
                text=True,
                encoding="utf-8",
                capture_output=True,
                cwd=work,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Agent command timed out") from exc
        except OSError as exc:
            raise ValueError(f"Agent command failed to start: {exc}") from exc
        finally:
            event["request_ms"] = (time.monotonic_ns() - start) / 1e6
    event.update(command_exit_code=result.returncode, response_body=result.stdout)
    if result.returncode:
        raise ValueError(f"Agent command exited with status {result.returncode}")
    reply = json.loads(result.stdout)
    if isinstance(reply, dict) and "choices" in reply:
        return completion_content(reply, event)
    return result.stdout


def benchmark(a):
    global BOX_FORMAT
    BOX_FORMAT = a.box_format
    agent = getattr(a, "agent_command", None)
    if agent == []:
        raise ValueError("--agent-command requires an executable")
    codex = getattr(a, "codex", False)
    url = urlsplit(a.endpoint or "")
    if (
        not codex
        and not agent
        and (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        )
    ):
        raise ValueError(
            "Supply an HTTP(S) base URL without credentials, fragment or query"
        )
    if not math.isfinite(a.timeout) or a.timeout <= 0:
        raise ValueError("Timeout must be positive")
    spec = read(a.plan / "plan.json")
    if spec["protocol"] != VERSION:
        raise ValueError(
            "New runs require a forced-choice plan. Use matrix-rescore for archived runs."
        )
    if any(sha(a.plan / f) != h for f, h in spec["files"].items()):
        raise ValueError("Plan or inputs differ from the prepared protocol")
    cases = {c["id"]: c for c in spec["cases"]}
    truth = read(a.plan / "truth.json")
    with sqlite3.connect(
        (a.plan / "catalog.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        labels = dict(db.execute("SELECT key,display_label FROM objects"))
    settings = (
        {}
        if a.minimal_request or codex or agent
        else {
            "temperature": a.temperature,
            "seed": a.sample_seed,
            "max_tokens": 1536,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
    )
    setup = {
        k: None
        for k in (
            "revision",
            "runtime",
            "hardware",
            "quantization",
            "threads",
            "context_window",
            "cache_policy",
        )
    }
    if a.setup:
        setup.update(read(a.setup))
    meta = {
        "scoring": SCORING,
        "plan_sha256": sha(a.plan / "plan.json"),
        "model": a.model,
        "endpoint": a.endpoint,
        "inference_server_operator_reported": setup,
        "decoding": settings,
        "box_format": a.box_format,
        "timeout_s": a.timeout,
        "client": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "httpx": httpx.__version__,
        },
        "runner_sha256": sha(Path(__file__)),
        "common_sha256": sha(Path(__file__).with_name("drive_vlm_common.py")),
    }
    if agent:
        executable = shutil.which(agent[0])
        if not executable:
            raise ValueError(f"Agent executable not found: {agent[0]}")
        agent = [
            str(Path(executable).absolute()),
            *[
                str(Path(arg).absolute()) if Path(arg).is_file() else arg
                for arg in agent[1:]
            ],
        ]
        meta.update(
            transport="agent-command",
            command=agent,
            latency_scope="command launch to exit",
        )
    if codex:
        meta.update(
            transport="codex-exec",
            reasoning_effort="low",
            latency_scope="CLI launch to exit",
            adapter_sha256=sha(Path(__file__).with_name("drive_codex_vision.py")),
            cli_version=subprocess.check_output(
                ["codex", "--version"], text=True
            ).strip(),
        )
    if not a.resume:
        a.out.mkdir(parents=True, exist_ok=False)
    with (a.out / ".lock").open("a+b") as lock:
        lock_run(lock)
        if a.resume:
            if read(a.out / "run.json") != meta:
                raise ValueError(
                    "Resume requires the original plan, model, setup and runner"
                )
        else:
            save(a.out / "run.json", meta)
            (a.out / "events").mkdir()
            (a.out / "requests").mkdir()
        token = os.getenv("DRIVE_VLM_API_KEY")
        events = []
        with httpx.Client(
            timeout=a.timeout,
            trust_env=False,
            headers={"Authorization": f"Bearer {token}"} if token else {},
        ) as client:
            for job in spec["jobs"]:
                path = a.out / "events" / (job["id"] + ".json")
                c = cases[job["case"]]
                key = truth[c["id"]]
                if path.exists():
                    event = read(path)
                    if event["status"] != "started":
                        events.append(event)
                        continue
                    event.update(
                        status="interrupted", error="Previous request outcome unknown"
                    )
                else:
                    body = request_body(a.plan, job, a.model, settings, c["size"])
                    request = a.out / "requests" / path.name
                    save(request, body)
                    event = {
                        **job,
                        "split": c["split"],
                        "condition": key.get("condition"),
                        "status": "started",
                        "started_utc": datetime.now(UTC).isoformat(),
                        "request_file": str(request.relative_to(a.out)),
                        "request_sha256": sha(request),
                        "input_image_count": len(body["messages"][0]["content"]) - 1,
                        "request_ms": None,
                        "usage": None,
                        "reported_model": None,
                        "provider_reasoning": None,
                        "predictions": [],
                    }
                    save(path, event)
                    try:
                        if codex:
                            from drive_codex_vision import infer

                            content = infer(body, event, a.timeout)
                        elif agent:
                            content = agent_content(agent, body, event, a.timeout)
                        else:
                            content = call(
                                client,
                                a.endpoint.rstrip("/") + "/chat/completions",
                                body,
                                event,
                            )
                        event["predictions"] = parse(content, c["size"], labels)
                        event["status"] = "ok"
                    except (
                        httpx.HTTPError,
                        ValueError,
                        KeyError,
                        TypeError,
                        IndexError,
                        AttributeError,
                    ) as exc:
                        event.update(status="failed", error=str(exc))
                    event["finished_utc"] = datetime.now(UTC).isoformat()
                event["scores"], event["matches"] = score(
                    c, key, event["predictions"], event["status"] == "ok"
                )
                save(path, event)
                events.append(event)
        summarize(a.out, events)
        failed = sum(e["status"] != "ok" for e in events)
        print(f"{len(events) - failed}/{len(events)} valid. Results in {a.out}")
        if failed:
            raise SystemExit("One or more requests failed. See per-request records.")


def rescore(a):
    """Apply current scoring to a completed run without sending new requests."""
    meta = read(a.run / "run.json")
    spec = read(a.plan / "plan.json")
    if sha(a.plan / "plan.json") != meta["plan_sha256"] or any(
        sha(a.plan / name) != expected for name, expected in spec["files"].items()
    ):
        raise ValueError("Saved run does not match this plan")
    cases = {c["id"]: c for c in spec["cases"]}
    truth = read(a.plan / "truth.json")
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "events").mkdir()
    (a.out / "requests").mkdir()
    events = []
    for job in spec["jobs"]:
        name = job["id"] + ".json"
        event = read(a.run / "events" / name)
        request = a.run / "requests" / name
        if (
            any(event[k] != v for k, v in job.items())
            or event["status"] == "started"
            or sha(request) != event["request_sha256"]
        ):
            raise ValueError(f"Incomplete or mismatched record: {name}")
        shutil.copyfile(request, a.out / "requests" / name)
        key = job["case"]
        event["scores"], event["matches"] = score(
            cases[key], truth[key], event["predictions"], event["status"] == "ok"
        )
        save(a.out / "events" / name, event)
        events.append(event)
    save(
        a.out / "run.json",
        {
            **meta,
            "scoring": SCORING,
            "source_run_sha256": sha(a.run / "run.json"),
            "rescoring_source_sha256": sha(Path(__file__)),
            "rescoring_common_sha256": sha(
                Path(__file__).with_name("drive_vlm_common.py")
            ),
        },
    )
    summarize(a.out, events)


def compare(a):
    entries = [(p, read(p / "run.json"), read(p / "summary.json")) for p in a.runs]
    if len({m["plan_sha256"] for _, m, _ in entries}) != 1:
        raise ValueError("Models must share the same plan")
    if len({m.get("scoring", "historical") for _, m, _ in entries}) != 1:
        raise ValueError("Runs must share a scoring rule")
    rows = [
        dict(run=str(p), model=m["model"], **row)
        for p, m, summary in entries
        for row in summary
    ]
    fields = list(dict.fromkeys(k for r in rows for k in r))
    writer = csv.DictWriter(sys.stdout, fields)
    writer.writeheader()
    writer.writerows(rows)


def add_commands(sub, *, include_plan=True):
    if include_plan:
        p = sub.add_parser(
            "matrix-plan",
            help="Freeze the three gallery conditions and both scoring splits",
        )
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--repeats", type=int, default=1)
        p.add_argument(
            "--cases",
            nargs="+",
            help="Optional subset of archived case IDs for a smoke run",
        )
        p.add_argument("--seed", type=int, default=42)
        p.set_defaults(matrix_action=plan)
    p = sub.add_parser("matrix-run", help="Run one model against a prepared matrix")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--endpoint")
    source.add_argument(
        "--agent-command",
        nargs=argparse.REMAINDER,
        help="Last option: executable and arguments for a JSON stdin/stdout adapter",
    )
    source.add_argument(
        "--codex",
        action="store_true",
        help="Use a fresh Codex CLI vision turn per image set",
    )
    p.add_argument(
        "--setup",
        type=Path,
        help="JSON containing inference server hardware, runtime and revision",
    )
    p.add_argument("--timeout", type=float, default=120)
    p.add_argument("--minimal-request", action="store_true")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--temperature", type=float, default=0)
    p.add_argument("--sample-seed", type=int, default=42)
    p.add_argument("--box-format", choices=("orig", "box2d", "pixel", "unit"), default="orig")
    p.set_defaults(matrix_action=benchmark)
    p = sub.add_parser(
        "matrix-rescore",
        help="Score saved replies against physical drive IDs and notes",
    )
    for flag in ("--plan", "--run", "--out"):
        p.add_argument(flag, required=True, type=Path)
    p.set_defaults(matrix_action=rescore)
    p = sub.add_parser(
        "matrix-compare", help="Export matched-plan model and arm summaries as CSV"
    )
    p.add_argument("runs", nargs="+", type=Path)
    p.set_defaults(matrix_action=compare)


def parse_runner_args(parser):
    argv = sys.argv[1:]
    if argv[:1] == ["matrix-run"] and "--agent-command" in argv:
        # Forward even a literal -- unchanged to the downstream command.
        start = argv.index("--agent-command") + 1
        args = parser.parse_args(argv[:start])
        args.agent_command = argv[start:]
        return args
    return parser.parse_args(argv)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    add_commands(cli.add_subparsers(required=True), include_plan=False)
    args = parse_runner_args(cli)
    args.matrix_action(args)
