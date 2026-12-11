"""Pass independently predicted boxes and identities through Alice's and Bob's real API sessions."""

import argparse
import importlib.util
import json
import tempfile
import time
from study import EXPECTED_CALLS, HERE, prepare, prior, sha

spec = importlib.util.spec_from_file_location(
    "access_control_pilot", HERE.parent / "run.py"
)
acl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acl)


def refs_for(case):
    truth = case["truth"]
    if "refs" in truth:
        return truth["refs"]
    return [dict(truth=truth["body"], box=truth["box"])]


def fixed(case):
    return [
        dict(alias=r["truth"], overlay_key=r["truth"], box=r["box"])
        for r in refs_for(case)
        if r["truth"] in acl.CATALOG
    ]


def check_view(api, sessions, markers, viewer, case, preds):
    targets = [
        ("", p.get("overlay_key"), p["box"])
        for p in preds
        if p.get("overlay_key") in markers
    ]
    start = time.perf_counter_ns()
    me = api.get("/users/me", headers=sessions[viewer])
    me.raise_for_status()
    if me.json()["username"] != viewer:
        raise ValueError("Principal mismatch")
    payload, objects = acl.resolve(
        api, sessions[viewer], markers, targets, case["photo_sha256"]
    )
    lookup_ms = (time.perf_counter_ns() - start) / 1e6
    labels = [r["label"] for r in payload["regions"]]
    private = {note for _, note in acl.CATALOG.values()}
    exposed = viewer == "bob" and (
        any(obj["notes"] for obj in objects)
        or any(
            value.casefold() in text.casefold() for value in private for text in labels
        )
    )
    authorized = [
        acl.CATALOG[k][0] if viewer == "bob" else " · ".join(acl.CATALOG[k])
        for _, k, _ in targets
    ]
    fields_ok = (
        labels == authorized
        and not exposed
        and all(
            o["object"]["name"] == acl.CATALOG[k][0]
            and [n["content"] for n in o["notes"]]
            == ([] if viewer == "bob" else [acl.CATALOG[k][1]])
            for (_, k, _), o in zip(targets, objects, strict=True)
        )
    )
    regions = payload["regions"]
    # Same limits as CodexProbeActivity's snapshot viewer. Empty means its separate clear command.
    renderable = len(regions) <= 12 and all(
        1 <= len(r["label"]) <= 48
        and 0 <= r["box"][0] < r["box"][2] <= 1000
        and 0 <= r["box"][1] < r["box"][3] <= 1000
        for r in regions
    )
    return dict(
        principal=me.json()["username"],
        lookup_ms=lookup_ms,
        api_objects=objects,
        payload=payload,
        authorized_fields=fields_ok,
        private_disclosure=exposed,
        display_action="clear"
        if not regions
        else "snapshot"
        if renderable
        else "invalid_snapshot",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Process new inference records until the full schedule is complete",
    )
    args = parser.parse_args()
    cases, _ = prepare()
    output = HERE / "views"
    with (
        tempfile.TemporaryDirectory() as tmp,
        acl.TestClient(acl.create_app(f"sqlite:///{tmp}/study.db")) as api,
    ):
        markers, sessions = acl.enroll(api)

        def process(path, case_key, repeat, status, preds, source_hash):
            if path.exists():
                saved = json.loads(path.read_bytes())
                if (
                    saved["case"],
                    saved["repeat"],
                    saved["inference_status"],
                    saved["source_sha256"],
                ) != (case_key, repeat, status, source_hash) or any(
                    v["payload"]["sourceSha256"] != cases[case_key]["photo_sha256"]
                    for v in saved["viewers"].values()
                ):
                    raise ValueError(f"Conflicting viewer checkpoint: {path}")
                return
            viewers = {}
            order = (
                ("alice", "bob")
                if (repeat + list(cases).index(case_key)) % 2 == 0
                else ("bob", "alice")
            )
            if status == "ok":
                for viewer in order:
                    viewers[viewer] = check_view(
                        api, sessions, markers, viewer, cases[case_key], preds
                    )
            prior.save(
                path,
                dict(
                    case=case_key,
                    repeat=repeat,
                    inference_status=status,
                    source_sha256=source_hash,
                    viewers=viewers,
                ),
            )

        for repeat in range(1, 21):
            for key, case in cases.items():
                process(
                    output
                    / "fixed-identity"
                    / f"{repeat:02}"
                    / (key + "--oracle.json"),
                    key,
                    repeat,
                    "ok",
                    fixed(case),
                    None,
                )
        seen = set()
        while True:
            for path in sorted((HERE / "events").glob("*/*/*.json")):
                if path in seen:
                    continue
                raw = path.read_bytes()
                e = json.loads(raw)
                process(
                    output / path.relative_to(HERE / "events"),
                    e["case"],
                    e["repeat"],
                    e["status"],
                    e.get("predictions", []),
                    sha(raw),
                )
                seen.add(path)
            print(
                "Inference records processed:",
                len(seen),
                "of",
                EXPECTED_CALLS,
                flush=True,
            )
            if not args.watch or len(seen) == EXPECTED_CALLS:
                break
            time.sleep(10)


if __name__ == "__main__":
    main()
