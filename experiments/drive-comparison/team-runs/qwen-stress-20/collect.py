"""Run and resume the frozen 52-photo recognition protocol on local Ollama."""
import argparse
import base64
import csv
import fcntl
import gzip
import itertools
import json
import os
import random
import re
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE.parents[2] / "access-controlled-drives/stress-20"
sys.path.insert(0, str(PROTOCOL))
from study import prepare, proposals, sha
from analyze import native_scores

QWEN = ("qwen3.5:4b", "qwen3-vl:2b-instruct", "qwen3-vl:8b-instruct")
GEMMA = ("gemma3:latest", "gemma3:12b", "gemma4:e4b")
REPEATS = 20
OPTIONS = dict(temperature=0, seed=42, num_predict=1536)


def utc():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, indent=2) + "\n")
    temp.replace(path)


def wait_for_tags(api, out):
    """Keep the collector alive through a connection outage before verifying weights."""
    while True:
        try:
            return api("GET", "tags")["models"]
        except (requests.ConnectionError, requests.Timeout):
            checkpoint = out / "progress.json"
            if checkpoint.is_file():
                progress = json.loads(checkpoint.read_text())
                if progress["state"] != "waiting for inference host":
                    progress["state"] = "waiting for inference host"
                    progress["waiting_since_utc"] = utc()
                    write_json(checkpoint, progress)
            time.sleep(30)


def jobs(keys, models):
    # Verify every model on its first scheduled input before running longer blocks.
    for rep in range(1, REPEATS + 1):
        ordered = list(sorted(keys))
        random.Random(20261210 + rep).shuffle(ordered)
        offset = (rep - 1) % len(models)
        model_order = models[offset:] + models[:offset]
        if rep == 1:
            for model in model_order:
                yield rep, model, *ordered[0]
            ordered = ordered[1:]
        for model in model_order:
            for key, arm in ordered:
                yield rep, model, key, arm


def serialized_jobs(pending, first_input):
    # Keep queue wait outside the latency timer. Hold the lock for one model block.
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir()))
    with (runtime / f"drive-recognition-{os.getuid()}.lock").open("a") as lock:
        def block_key(job):
            if job[0] == 1 and job[2:] == first_input:
                return (1, "initial model checks")
            return job[:2]

        for _, block in itertools.groupby(pending, key=block_key):
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield from block
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


def run(suite, out):
    tags_to_run = QWEN if suite == "qwen" else GEMMA
    out.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(out / "checkpoint.sqlite3")
    db.execute("CREATE TABLE IF NOT EXISTS calls(rep INTEGER, model TEXT, photo TEXT, arm TEXT, event TEXT, PRIMARY KEY(rep,model,photo,arm))")
    db.execute("CREATE TABLE IF NOT EXISTS attempts(rep INTEGER, model TEXT, photo TEXT, arm TEXT, ts TEXT, error TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS config(value TEXT)")
    cases, inputs = prepare()
    manifest_raw = (PROTOCOL / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    assert cases == manifest["cases"]
    encoded = {}
    for (key, arm), (prompt, imgs) in inputs.items():
        hashes = dict(prompt_sha256=sha(prompt.encode()), images_sha256=[sha(im) for im in imgs])
        assert hashes == manifest["inputs"][key + "/" + arm]
        for digest, raw in zip(hashes["images_sha256"], imgs):
            if digest not in encoded:
                encoded[digest] = base64.b64encode(raw).decode("ascii")
    session = requests.Session()
    session.trust_env = False
    base = os.environ["OLLAMA_URL"].rstrip("/") + "/api/"
    def api(method, path, **kwargs):
        res = session.request(method, base + path, timeout=(10, 600), **kwargs)
        res.raise_for_status()
        return res.json()
    tags = {t["name"]: t for t in wait_for_tags(api, out)}
    models = {}
    for name in tags_to_run:
        tag = tags[name]
        details = api("POST", "show", json={"model": name})
        assert "vision" in details["capabilities"] and re.fullmatch(r"[a-f0-9]{64}", tag["digest"])
        models[name] = dict(digest=tag["digest"], size_bytes=tag["size"], details=tag["details"], capabilities=details["capabilities"])
    settings = dict(protocol=f"phase2-{suite}-stress20-v1", manifest_sha256=sha(manifest_raw), models=models,
                    ollama=api("GET", "version")["version"], options=OPTIONS, format="json",
                    context=dict(registered=8192, unregistered=4096), repeats=REPEATS,
                    expected=len(inputs)*len(tags_to_run)*REPEATS, backend="local Ollama /api/chat",
                    thinking="disabled for models advertising thinking", concurrent_requests=1)
    saved = db.execute("SELECT value FROM config").fetchone()
    if saved and json.loads(saved[0]) != settings:
        raise ValueError("Runtime settings or model digest changed")
    if not saved:
        db.execute("INSERT INTO config VALUES (?)", (json.dumps(settings),))
        db.commit()
    write_json(out / "settings.json", settings)
    completed = set(db.execute("SELECT rep,model,photo,arm FROM calls"))
    counts = {m: sum(k[1] == m for k in completed) for m in tags_to_run}
    def status(state):
        write_json(out / "progress.json", dict(state=state, updated_utc=utc(), completed=len(completed), expected=settings["expected"], by_model=counts))
    status("running")
    pending = (job for job in jobs(inputs, tags_to_run) if job not in completed)
    first_input = next(jobs(inputs, tags_to_run))[2:]
    for job in serialized_jobs(pending, first_input):
        rep, model, key, arm = job
        case = cases[key]
        spec = manifest["inputs"][key + "/" + arm]
        prompt = inputs[key, arm][0]
        options = dict(OPTIONS, num_ctx=settings["context"][case["task"]])
        body = dict(model=model, format="json", stream=False, options=options, messages=[
            dict(role="user", content=prompt, images=[encoded[h] for h in spec["images_sha256"]])])
        if "thinking" in models[model]["capabilities"]:
            body["think"] = False
        ts = utc()
        start = time.monotonic()
        try:
            reply = api("POST", "chat", json=body)
            if reply.get("model") != model or reply.get("done") is not True or not isinstance(reply.get("message",{}).get("content"), str):
                raise ValueError("incomplete server envelope")
        except (requests.RequestException, ValueError) as err:
            response = getattr(err, "response", None)
            error = type(err).__name__ + (f" HTTP {response.status_code}" if response is not None else "")
            db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?)", (*job, ts, error))
            db.commit()
            status("retry pending")
            raise RuntimeError(error) from None
        latency = round(1000 * (time.monotonic() - start), 2)
        scores = None
        if reply.get("done_reason") == "length":
            invalid = "output token limit"
        else:
            try:
                preds = proposals(case, reply["message"]["content"])
            except (ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError) as exc:
                invalid = f"{type(exc).__name__}: {exc}"[:300]
            else:
                scores = native_scores(case, preds)
                invalid = None
        event = dict(repeat=rep, model=model, photo=key, arm=arm, task=case["task"], split=case["split"],
                     condition=case["condition"], started_utc=ts, latency_ms=latency, valid=scores is not None,
                     invalid_reason=invalid, scores=scores, reply=reply)
        db.execute("INSERT INTO calls VALUES (?,?,?,?,?)", (*job, json.dumps(event, separators=(",", ":"))))
        db.commit()
        completed.add(job)
        counts[model] += 1
        status("running")
    assert len(completed) == settings["expected"]
    export(db, out)
    status("complete")


def export(db, out):
    columns = ["repeat","model","photo","arm","task","split","condition","started_utc","latency_ms","valid","invalid_reason"]
    with gzip.open(out / "traces.jsonl.gz.tmp", "wt") as traces, (out / "calls.csv.tmp").open("w", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=columns+["input_tokens","output_tokens","scores_json"])
        writer.writeheader()
        for (raw,) in db.execute("SELECT event FROM calls ORDER BY rep,model,photo,arm"):
            traces.write(raw+"\n")
            e = json.loads(raw)
            writer.writerow(dict({k:e[k] for k in columns},input_tokens=e["reply"].get("prompt_eval_count"),
                                 output_tokens=e["reply"].get("eval_count"),scores_json=json.dumps(e["scores"])))
    (out / "traces.jsonl.gz.tmp").replace(out / "traces.jsonl.gz")
    (out / "calls.csv.tmp").replace(out / "calls.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("qwen", "gemma"), default="qwen")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    default = Path(os.environ.get("QWEN_RESULTS", HERE)) if args.suite == "qwen" else HERE.with_name("gemma-stress-20")
    run(args.suite, args.out or default)
