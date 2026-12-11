"""Repeat the frozen December 10 paired protocol in independent Codex vision turns."""
import argparse
import base64
import json
import random
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "local-vlm-2026-12-10"))
import repeat as protocol
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from drive_codex_vision import infer

MODELS = ("gpt-6.2-astra", "gpt-6.2-sol")
REPEATS = range(1, 16)


def load_protocol():
    with zipfile.ZipFile(protocol.KIT) as archive:
        kit = zipfile.Path(archive) / "plan"
        plan = json.loads((kit / "plan.json").read_text())
        truth = json.loads((kit / "truth.json").read_text())
        inputs = {job: protocol.inputs(*job, kit, plan)[:2] for job in protocol.jobs(plan)}
    return inputs, truth


def path_for(number, model, task, case, arm):
    return HERE / "events" / f"{number:02}" / model / task / arm / (case + ".json")


def score(event, truth):
    return protocol.grade({**event, "reply": {"done": True, "message": {"content": event["response_body"]}}}, truth)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, choices=(15, 20), default=15, help="Last repeat, inclusive")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--pilot", action="store_true", help="Collect the first scheduled call per model")
    args = parser.parse_args()
    inputs, truth = load_protocol()
    cli = subprocess.check_output(["codex", "--version"], text=True).strip()
    def run(job):
        number, model, task, case, arm = job
        path = path_for(*job)
        prompt, images = inputs[task, case, arm]
        settings = dict(repeat=number, model=model, task=task, case=case, arm=arm, prompt=prompt,
                        image_sha256=[protocol.digest(i) for i in images], reasoning_effort="low")
        if path.exists():
            saved = json.loads(path.read_text())
            if any(saved[k] != v for k, v in settings.items()):
                raise ValueError(f"Settings mismatch: {path}")
            return
        event = dict(settings, cli=cli, started_utc=datetime.now(timezone.utc).isoformat())
        content = [{"type": "text", "text": prompt}]
        for image in images:
            url = "data:image/jpeg;base64," + base64.b64encode(image).decode()
            content.append({"type": "image_url", "image_url": {"url": url}})
        body = {"model": model, "messages": [{"role": "user", "content": content}]}
        for attempt in range(2):
            try:
                infer(body, event, 240)
                break
            except ValueError as error:
                if str(error) != "Codex CLI timeout":
                    raise
                event.setdefault("timeouts_before_reply", []).append(240)
                if attempt == 1:
                    raise
        try:
            event.update(score(event, truth), status="ok")
        except (TypeError, KeyError, ValueError) as error:
            event.update(status="invalid", error=str(error))
        protocol.save(path, event)
        print(*job, event["status"], flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for number in range(1, args.through + 1):
            cases = list(inputs)
            random.Random(20261210 + number).shuffle(cases)
            batch = [(number, model, *case) for case in cases for model in MODELS]
            list(pool.map(run, batch[:2] if args.pilot else batch))
            if args.pilot:
                break

if __name__ == "__main__":
    main()
