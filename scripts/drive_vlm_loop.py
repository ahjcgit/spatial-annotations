"""Compare vision models on the five archived full-frame drive scenes."""

import argparse
import base64
import csv
import json
import math
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from drive_comparison import FIELD, summarize_boxes
from drive_vlm_common import detections, digest, read, save
from PIL import Image

PROTOCOL = "four-drive-full-frame-v1"
GALLERY = FIELD / "scene01-display-analysis"


def study():
    # Check against the archive before associating a result with its scene.
    sums = {}
    for line in (FIELD / "SHA256SUMS").read_text().splitlines():
        checksum, filename = line.split(None, 1)
        sums[filename] = checksum

    def checked(path):
        raw = path.read_bytes()
        if digest(raw) != sums[str(path.relative_to(FIELD))]:
            raise ValueError(f"Archive checksum mismatch: {path.name}")
        return raw

    prompt = checked(GALLERY / "prompt.txt").decode().strip()
    gallery = checked(GALLERY / "gallery.jpg")
    cases = []
    for folder in sorted((FIELD / "random-placement/raw").glob("scene*-*")):
        name = folder.name.split("-")[0]
        photo = checked(folder / "source.jpg")
        review = json.loads(checked(folder / "full-frame-review.json"))
        truth = json.loads(checked(folder / "operator-confirmation.json"))
        if truth["source_sha256"] != digest(photo) or review["source_sha256"] != digest(
            photo
        ):
            raise ValueError(f"Image mismatch in {name}")
        labels = {r["position"]: r["alias"] for r in truth["positions"]}
        refs = [
            {"box": r["box"], "truth": labels[r["position"]]}
            for r in review["detections"]
        ]
        with Image.open(folder / "source.jpg") as im:
            size = im.size
        cases.append(
            {
                "id": name,
                "photo": photo,
                "size": size,
                "refs": refs,
                "record": GALLERY if name == "scene01" else folder,
            }
        )
    if len(cases) != 5:
        raise ValueError("Expected all five archived scenes")
    manifest = {
        "protocol": PROTOCOL,
        "prompt_sha256": digest(prompt.encode()),
        "gallery_sha256": digest(gallery),
        "archive_sha256": digest((FIELD / "SHA256SUMS").read_bytes()),
        "images": {c["id"]: digest(c["photo"]) for c in cases},
    }
    return prompt, gallery, cases, manifest


def inputs(prompt, gallery, photo):
    content = [{"type": "text", "text": prompt}]
    for image in (gallery, photo):
        url = "data:image/jpeg;base64," + base64.b64encode(image).decode()
        content.append({"type": "image_url", "image_url": {"url": url}})
    return [{"role": "user", "content": content}]


def prepare(out, prompt, gallery, cases, manifest):
    out.mkdir(parents=True, exist_ok=False)
    (out / "prompt.txt").write_text(prompt + "\n")
    (out / "gallery.jpg").write_bytes(gallery)
    for case in cases:
        (out / (case["id"] + ".jpg")).write_bytes(case["photo"])
    save(out / "manifest.json", manifest)


def run(a):
    prompt, gallery, cases, manifest = study()
    model = a.model
    endpoint = getattr(a, "endpoint", None)
    if a.command == "archive":
        model = read(GALLERY / "request.json")["model"]
    if endpoint:
        url = urlsplit(endpoint)
        if (
            url.scheme not in ("https", "http")
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError(
                "Supply the API base URL without credentials, query or fragment"
            )
    if a.command == "import":
        if read(a.responses / "manifest.json") != manifest:
            raise ValueError("Response bundle does not match this study")
        files = {"gallery.jpg": gallery, "prompt.txt": (prompt + "\n").encode()}
        files.update({c["id"] + ".jpg": c["photo"] for c in cases})
        if any(
            (a.responses / name).read_bytes() != expected
            for name, expected in files.items()
        ):
            raise ValueError("Prepared images or prompt changed")
    if a.command == "run" and (not math.isfinite(a.timeout) or a.timeout <= 0):
        raise ValueError("Timeout must be positive")
    a.out.mkdir(parents=True, exist_ok=False)
    settings = {
        "temperature": 0,
        "seed": 42,
        "max_tokens": 650,
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    if getattr(a, "minimal_request", False):
        settings = {}
    metadata = {
        "study": manifest,
        "mode": a.command,
        "requested_model": model,
        "started_utc": datetime.now(UTC).isoformat(),
        "endpoint": endpoint,
        "request_settings": settings if a.command != "import" else None,
    }
    save(a.out / "run.json", metadata)
    rows = []
    key = os.getenv("DRIVE_VLM_API_KEY") if endpoint else None
    with httpx.Client(
        timeout=getattr(a, "timeout", 120),
        trust_env=False,
        headers={"Authorization": f"Bearer {key}"} if key else {},
    ) as client:
        for c in cases:
            event = {
                "scene": c["id"],
                "status": "ok",
                "latency_ms": None,
                "reported_model": None,
                "usage": None,
            }
            preds = []
            try:
                if a.command == "import":
                    event["content"] = (a.responses / (c["id"] + ".json")).read_text()
                else:
                    body = dict(
                        model=model,
                        messages=inputs(prompt, gallery, c["photo"]),
                        **settings,
                    )
                    if a.command == "archive":
                        if body != read(c["record"] / "request.json"):
                            raise ValueError(
                                "Archived request differs from this protocol"
                            )
                        reply = read(c["record"] / "response.json")
                        event["latency_ms"] = (
                            read(GALLERY / "timing.json")["model_http_roundtrip_ms"]
                            if c["id"] == "scene01"
                            else float((c["record"] / "model-http-ms.txt").read_text())
                        )
                    else:
                        start = time.monotonic()
                        try:
                            response = client.post(
                                endpoint.rstrip("/") + "/chat/completions", json=body
                            )
                        finally:
                            event["latency_ms"] = round(
                                1000 * (time.monotonic() - start), 3
                            )
                        response.raise_for_status()
                        event["raw_http_body"] = response.text
                        reply = response.json()
                    event["reply"] = reply
                    event.pop("raw_http_body", None)
                    event.update(
                        reported_model=reply.get("model"), usage=reply.get("usage")
                    )
                    choice = reply["choices"][0]
                    if choice.get("finish_reason") != "stop":
                        raise ValueError("Incomplete completion")
                    event["content"] = choice["message"]["content"]
                preds = detections(event["content"], c["size"])
            except (
                httpx.HTTPError,
                OSError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                IndexError,
            ) as exc:
                event["status"] = "failed"
                event["error"] = (
                    f"HTTP {exc.response.status_code}"
                    if isinstance(exc, httpx.HTTPStatusError)
                    else str(exc)
                    if isinstance(exc, ValueError)
                    else type(exc).__name__
                )
            metrics = summarize_boxes(
                [{"refs": c["refs"], "predictions": preds}], "predictions"
            )
            event["predictions"] = preds
            save(a.out / (c["id"] + ".json"), event)
            rows.append(
                dict(
                    scene=c["id"],
                    status=event["status"],
                    reported_model=event["reported_model"],
                    latency_ms=event["latency_ms"],
                    **metrics,
                )
            )
    return report(a.out, metadata, rows)


def report(out, meta, rows):
    with (out / "scenes.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    totals = {
        k: sum(r[k] for r in rows)
        for k in (
            "targets",
            "proposals",
            "matched",
            "correct",
            "wrong_matched",
            "withheld_matched",
            "false_boxes",
            "missed",
        )
    }
    times = [
        r["latency_ms"]
        for r in rows
        if r["status"] == "ok" and r["latency_ms"] is not None
    ]
    summary = dict(
        protocol=meta["study"],
        model=meta["requested_model"],
        mode=meta["mode"],
        reported_models=sorted(
            {r["reported_model"] for r in rows if isinstance(r["reported_model"], str)}
        ),
        valid_scenes=sum(r["status"] == "ok" for r in rows),
        scenes=len(rows),
        **totals,
        correct_id_coverage=totals["correct"] / totals["targets"],
        median_successful_request_ms=statistics.median(times) if times else None,
    )
    save(out / "summary.json", summary)
    print(
        f"{summary['model']} | {summary['valid_scenes']}/{len(rows)} valid scenes | "
        f"{totals['correct']}/{totals['targets']} correct identities | {out}"
    )
    return summary["valid_scenes"] == len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("prepare", "archive", "run", "import"):
        p = sub.add_parser(cmd)
        p.add_argument("--out", required=True, type=Path)
        if cmd in ("run", "import"):
            p.add_argument(
                "--model", required=True, help="Exact model ID or revision used"
            )
        else:
            p.set_defaults(model=None)
        if cmd == "run":
            p.add_argument(
                "--endpoint", required=True, help="OpenAI-compatible /v1 base URL"
            )
            p.add_argument(
                "--minimal-request",
                action="store_true",
                help="Send just model and messages for endpoints that reject decoding options",
            )
            p.add_argument(
                "--timeout", type=float, default=120, help="HTTP timeout in seconds"
            )
        if cmd == "import":
            p.add_argument("--responses", required=True, type=Path)
    p = sub.add_parser("compare")
    p.add_argument("runs", nargs="+", type=Path)
    from drive_vlm_matrix import add_commands, parse_runner_args

    add_commands(sub)
    a = parse_runner_args(parser)
    if hasattr(a, "matrix_action"):
        a.matrix_action(a)
        return
    if a.command == "prepare":
        prepare(a.out, *study())
    elif a.command == "compare":
        entries = [read(r / "summary.json") for r in a.runs]
        if any(e["protocol"] != entries[0]["protocol"] for e in entries):
            raise ValueError("Runs used different study inputs")
        writer = csv.writer(sys.stdout)
        fields = [k for k in entries[0] if k != "protocol"]
        writer.writerow(["run", *fields])
        for path, entry in zip(a.runs, entries):
            writer.writerow(
                [
                    path,
                    *(
                        " | ".join(entry[k]) if k == "reported_models" else entry[k]
                        for k in fields
                    ),
                ]
            )
    elif not run(a):
        raise SystemExit("Incomplete run. See each scene record for errors.")


if __name__ == "__main__":
    main()
