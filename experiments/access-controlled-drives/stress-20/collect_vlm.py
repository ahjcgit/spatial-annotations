"""Run each planned image request in an isolated low-effort CLI turn, resumably."""

import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from study import HERE, ROOT, prepare, proposals, body, event_path, prior, schedule, sha
import sys

sys.path.insert(0, str(ROOT / "scripts"))
from drive_codex_vision import infer

MODELS = ("gpt-6.2-astra", "gpt-6.2-sol", "qwen3-vl-8b")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    cases, inputs = prepare()
    cli = subprocess.check_output(["codex", "--version"], text=True).strip()
    configs = {}
    for (key, arm), (prompt, imgs) in inputs.items():
        configs[key, arm] = dict(
            prompt_sha256=sha(prompt.encode()), images_sha256=[sha(i) for i in imgs]
        )
    prior.save(
        HERE / "manifest.json",
        dict(
            protocol="access-stress-1",
            repeats=20,
            cases=cases,
            prompts={sha(p.encode()): p for p, _ in inputs.values()},
            inputs={f"{k}/{a}": v for (k, a), v in configs.items()},
            cli=cli,
            effort="low",
            timeout_s=240,
        ),
    )

    def collect(job):
        repeat, model, key, arm = job
        path = event_path(*job)
        identity = dict(
            repeat=repeat, method=model, case=key, arm=arm, **configs[key, arm]
        )
        if path.exists():
            old = json.loads(path.read_text())
            if not all(old[k] == v for k, v in identity.items()):
                raise ValueError(f"Conflicting checkpoint {path}")
            return
        request = body(model, *inputs[key, arm])
        event = dict(
            identity, started_utc=datetime.now(timezone.utc).isoformat(), attempts=[]
        )
        for attempt in range(3):
            result = {}
            try:
                raw = infer(request, result, 240)
            except (OSError, ValueError) as exc:
                event["attempts"].append(
                    dict(error=str(exc)[:600], ms=result.get("request_ms"))
                )
                if attempt == 2:
                    event.update(
                        status="transport_error", error=str(exc)[:600], **result
                    )
                    break
                time.sleep(3 * (attempt + 1))
            else:
                event.update(result)
                try:
                    event.update(predictions=proposals(cases[key], raw), status="ok")
                except (ValueError, KeyError, TypeError) as exc:
                    event.update(status="invalid", error=str(exc))
                break
        prior.save(path, event)
        print(*job, event["status"], flush=True)
        if event["status"] == "transport_error":
            raise RuntimeError(f"Transport unavailable: {key} {model}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        # Bound the queue so persistent provider failures stop collection promptly.
        jobs = iter(schedule(inputs, MODELS))
        from itertools import islice

        while batch := list(islice(jobs, 2 * args.workers)):
            list(pool.map(collect, batch))


if __name__ == "__main__":
    main()
