"""Rebuild the omitted request files of a saved run and check them against the saved hashes.

Each event stores request_sha256, the SHA-256 of the exact request body that was sent.
The request files (base64 images, ~19 MB per round) are not committed; this script
recreates them from the kit plan, the run's decoding settings and box format, and the
n=5 runner, then verifies every hash. Files were written on Windows, so the original
bytes use CRLF line endings; the script reproduces either form.

usage: python rebuild_requests.py PLAN_DIR RUN_DIR [RUN_DIR ...]
"""
import hashlib, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "runner"))
import drive_vlm_matrix as m  # noqa: E402


def main(plan, runs):
    spec = json.loads((plan / "plan.json").read_text())
    cases = {c["id"]: c for c in spec["cases"]}
    bad = 0
    for run in runs:
        meta = json.loads((run / "run.json").read_text())
        m.BOX_FORMAT = meta.get("box_format", "orig")
        (run / "requests").mkdir(exist_ok=True)
        ok = 0
        for event_path in sorted((run / "events").glob("*.json")):
            event = json.loads(event_path.read_text())
            body = m.request_body(plan, event, meta["model"], meta["decoding"], cases[event["case"]]["size"])
            text = json.dumps(body, indent=2, allow_nan=False) + "\n"
            for data in (text.replace("\n", "\r\n").encode(), text.encode()):
                if hashlib.sha256(data).hexdigest() == event["request_sha256"]:
                    (run / "requests" / event_path.name).write_bytes(data)
                    ok += 1
                    break
            else:
                bad += 1
                print("MISMATCH", run / "events" / event_path.name)
        print(f"{run}: {ok} requests rebuilt and verified")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]])
