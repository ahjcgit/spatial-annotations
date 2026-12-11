"""Run the stress-20 VLM schedule against a local OpenAI-compatible server (vLLM), resumably."""

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import islice

import httpx

from study import HERE, prepare, proposals, body, event_path, prior, schedule, sha

MODEL = os.environ.get("QWEN_MODEL", "qwen3-vl-8b")
API_URL = os.environ.get("QWEN_URL", "http://127.0.0.1:8000/v1").rstrip("/")
DECODING = dict(
    temperature=0, seed=42, max_tokens=1536, response_format={"type": "json_object"}
)


def infer(request, event, timeout):
    start = time.monotonic_ns()
    try:
        response = httpx.post(
            API_URL + "/chat/completions", json={**request, **DECODING}, timeout=timeout
        )
    except httpx.HTTPError as exc:
        raise OSError(str(exc)) from exc
    finally:
        event["request_ms"] = (time.monotonic_ns() - start) / 1e6
    if response.status_code >= 400:
        raise OSError(f"HTTP {response.status_code}: {response.text[:500]}")
    reply = response.json()
    choice = reply["choices"][0]
    usage = reply.get("usage") or {}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    event.update(
        provider_request_id=reply["id"],
        reported_model=reply.get("model"),
        finish_reason=choice.get("finish_reason"),
        usage=usage,
        cli_usage=dict(
            input_tokens=usage.get("prompt_tokens"),
            cached_input_tokens=cached,
            output_tokens=usage.get("completion_tokens"),
        ),
        response_body=choice["message"]["content"],
    )
    return event["response_body"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    cases, inputs = prepare()
    configs = {
        (key, arm): dict(
            prompt_sha256=sha(prompt.encode()), images_sha256=[sha(i) for i in imgs]
        )
        for (key, arm), (prompt, imgs) in inputs.items()
    }
    jobs = [j for j in schedule(inputs, (MODEL,)) if j[0] <= args.repeats]
    done = sum(event_path(*j).exists() for j in jobs)
    print(f"{MODEL} at {API_URL}: {len(jobs)} requests, {done} already saved", flush=True)
    if args.dry_run:
        return
    served = httpx.get(API_URL + "/models", timeout=30).json()
    if MODEL not in {m["id"] for m in served["data"]}:
        raise SystemExit(f"Server does not serve {MODEL}; start vLLM with --served-model-name {MODEL}")
    prior.save(
        HERE / f"{MODEL}-run.json",
        dict(protocol="access-stress-1", model=MODEL, endpoint=API_URL, decoding=DECODING,
             served_models=served["data"], repeats=args.repeats, timeout_s=240),
    )

    def collect(job):
        repeat, model, key, arm = job
        path = event_path(*job)
        identity = dict(repeat=repeat, method=model, case=key, arm=arm, **configs[key, arm])
        if path.exists():
            old = json.loads(path.read_text())
            if not all(old[k] == v for k, v in identity.items()):
                raise ValueError(f"Conflicting checkpoint {path}")
            return
        request = body(model, *inputs[key, arm])
        event = dict(identity, started_utc=datetime.now(timezone.utc).isoformat(), attempts=[])
        for attempt in range(3):
            result = {}
            try:
                raw = infer(request, result, 240)
            except (OSError, ValueError) as exc:
                event["attempts"].append(dict(error=str(exc)[:600], ms=result.get("request_ms")))
                if attempt == 2:
                    event.update(status="transport_error", error=str(exc)[:600], **result)
                    break
                time.sleep(3 * (attempt + 1))
            else:
                event.update(result)
                try:
                    event.update(predictions=proposals(cases[key], raw, model), status="ok")
                except (ValueError, KeyError, TypeError) as exc:
                    event.update(status="invalid", error=str(exc))
                break
        prior.save(path, event)
        print(*job, event["status"], round(event.get("request_ms") or 0), flush=True)
        if event["status"] == "transport_error":
            raise RuntimeError(f"Transport unavailable: {key} {model}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        queue = iter(jobs)
        while batch := list(islice(queue, 2 * args.workers)):
            list(pool.map(collect, batch))


if __name__ == "__main__":
    main()
