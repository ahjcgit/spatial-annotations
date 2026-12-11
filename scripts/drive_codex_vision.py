"""Submit one blinded matrix request as an isolated Codex CLI vision turn."""

import base64
import json
import subprocess
import tempfile
import time
from pathlib import Path


def infer(body, event, timeout):
    content = body["messages"][0]["content"]
    with tempfile.TemporaryDirectory(prefix="drive-vision-") as work:
        root = Path(work)
        cmd = [
            "codex",
            "exec",
            "--model",
            body["model"],
            "--ephemeral",
            "--json",
            "--ignore-user-config",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "-c",
            'model_reasoning_effort="low"',
            "-c",
            "project_doc_max_bytes=0",
            "-c",
            'base_instructions="Inspect only the supplied images and answer the user directly in JSON. Do not use tools."',
            "--disable",
            "shell_tool",
            "--disable",
            "unified_exec",
            "--disable",
            "multi_agent",
            "-c",
            'web_search="disabled"',
        ]
        for i, item in enumerate(content[1:]):
            raw = base64.b64decode(
                item["image_url"]["url"].split(",", 1)[1], validate=True
            )
            suffix = "png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else "jpg"
            path = root / f"image-{i + 1}.{suffix}"
            path.write_bytes(raw)
            cmd.extend(["-i", str(path)])
        cmd.extend(["--", "-"])
        start = time.monotonic_ns()
        try:
            result = subprocess.run(
                cmd,
                input=content[0]["text"],
                text=True,
                capture_output=True,
                cwd=root,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Codex CLI timeout") from exc
        finally:
            event["request_ms"] = (time.monotonic_ns() - start) / 1e6
        event["cli_exit_code"] = result.returncode
        last = None
        errors = []
        for line in result.stdout.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            kind = row.get("type")
            if kind == "thread.started":
                event["provider_request_id"] = row.get("thread_id")
            elif kind == "item.completed":
                item = row["item"]
                if item["type"] == "agent_message":
                    last = item["text"]
                elif item["type"] == "error":
                    event.setdefault("cli_notices", []).append(item.get("message", ""))
                elif item["type"] not in ("reasoning", "plan_update"):
                    raise ValueError(
                        "Unexpected tool use in blinded turn: " + item["type"]
                    )
            elif kind == "turn.completed":
                usage = row.get("usage") or {}
                event["cli_usage"] = usage
                event["usage"] = {
                    "prompt_tokens": usage.get("input_tokens"),
                    "completion_tokens": usage.get("output_tokens"),
                    "prompt_tokens_details": {
                        "cached_tokens": usage.get("cached_input_tokens")
                    },
                }
            elif kind in ("turn.failed", "error"):
                errors.append(row.get("message") or str(row.get("error", "")))
        event["response_body"] = last
        if result.returncode or last is None:
            message = "; ".join(errors) or result.stderr[-1200:]
            raise ValueError("Codex CLI did not return a completion: " + message)
        return last
