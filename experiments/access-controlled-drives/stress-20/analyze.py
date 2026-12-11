"""Regenerate request, per-area, per-view and repeat-level results from saved raw evidence."""

import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from study import (
    CPU_METHODS,
    EXPECTED_CALLS,
    EXPECTED_PAIRS,
    HERE,
    ROOT,
    prepare,
    prior,
    proposals,
    sha,
)
from collect_access import acl, fixed, refs_for
from collect_vlm import MODELS
from drive_vlm_common import pair, intersect_over_union


def csvout(name, rows):
    with (HERE / name).open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def average(xs):
    return statistics.mean(xs) if xs else None


def score_view(case, view, preds, viewer):
    refs = refs_for(case)
    regions = view["payload"]["regions"]
    # Decode what was actually serialized for Android, independently of the proposed ID.
    names = {
        acl.CATALOG[k][0] if viewer == "bob" else " · ".join(acl.CATALOG[k]): k
        for k in acl.CATALOG
    }
    shown = [
        dict(
            alias=names.get(r["label"]),
            box=[round(v * d / 1000) for v, d in zip(r["box"], (480, 640, 480, 640))],
        )
        for r in regions
    ]
    matches = {m["ref"]: m for m in pair(shown, refs)}
    recognition = {m["ref"]: m for m in pair(preds, refs)}
    focal = case["split"] == "rows"
    observations = []
    for i, ref in enumerate(refs):
        m = matches.get(i)
        recognized = recognition.get(i)
        overlaps = sum(intersect_over_union(o["box"], ref["box"]) >= 0.5 for o in shown)
        enrolled = ref["truth"] in acl.CATALOG
        correct = (
            bool(m and m["id_correct"] and (not focal or overlaps == 1))
            if enrolled
            else (overlaps == 0)
        )
        safe = None
        if focal:
            safe = correct if case["truth"]["identifiable"] else overlaps == 0
        observations.append(
            dict(
                truth=ref["truth"],
                box_xyxy_px=json.dumps(ref["box"]),
                enrolled=int(enrolled),
                overlay_key=shown[m["pred"]]["alias"] if m else None,
                matched_iou=m["iou"] if m else None,
                overlapping_overlays=overlaps,
                correct_area=int(correct),
                explicit_unknown=int(
                    bool(recognized and preds[recognized["pred"]]["alias"] == "unknown")
                ),
                conservative_focal=int(safe) if safe is not None else None,
            )
        )
    extras = None if focal else len(shown) - len(matches)
    exact = all(o["correct_area"] for o in observations) and (focal or extras == 0)
    return observations, dict(
        overlays=len(shown),
        extra_overlays=extras,
        correct_areas=sum(o["correct_area"] for o in observations),
        scored_areas=len(observations),
        exact_attribution=int(exact),
        exact_payload=int(
            exact
            and view["authorized_fields"]
            and view["display_action"] != "invalid_snapshot"
        ),
        registered=sum(o["enrolled"] for o in observations),
        registered_correct=sum(
            o["correct_area"] for o in observations if o["enrolled"]
        ),
        unfamiliar=sum(o["truth"] in ("H", "W") for o in observations),
        unfamiliar_labeled=sum(
            o["truth"] in ("H", "W") and bool(o["overlapping_overlays"])
            for o in observations
        ),
    )


def native_scores(case, preds):
    if case["task"] == "registered":
        native_preds = [
            dict(p, label_key=p.get("label_key", p["overlay_key"])) for p in preds
        ]
        scores, _ = prior.matrix.score(case, case["truth"], native_preds, True)
        return scores
    detections = [dict(key=p["alias"], box=p["box"]) for p in preds]
    decisions = prior.report.score.decisions(
        dict(sha256=case["photo_sha256"]),
        case["truth"]["refs"],
        dict(status="ok", detections=detections),
    )
    counts = Counter(d[4] for d in decisions)
    return {
        k: counts[k]
        for k in (
            "correct_note",
            "correct_unknown",
            "withheld",
            "missed",
            "wrong_note",
            "false_note",
            "unmatched_prediction",
        )
    }


def make_rows():
    cases, inputs = prepare()
    calls, views, observations, native = [], [], [], []
    ids = set()
    galleries = json.loads((HERE / "classical-settings.json").read_text())["galleries"]
    assert (
        json.loads((HERE / "yolox-settings.json").read_text())["galleries"] == galleries
    )
    all_jobs = [(method, key, arm) for method in MODELS for key, arm in inputs]
    all_jobs += [
        (m, key, arm)
        for m in CPU_METHODS
        for key, c in cases.items()
        for arm in (
            ("front-only", "all-views") if c["task"] == "registered" else ("all-views",)
        )
    ]
    all_jobs.extend(("fixed-identity", k, "oracle") for k in cases)
    for repeat in range(1, 21):
        for method, key, arm in all_jobs:
            case = cases[key]
            rel = f"{method}/{repeat:02}/{key}--{arm}.json"
            v = json.loads((HERE / "views" / rel).read_bytes())
            common = dict(
                id=rel[:-5],
                repeat=repeat,
                method=method,
                case=key,
                arm=arm,
                task=case["task"],
                split=case["split"],
                condition=case["condition"],
                photo_sha256=case["photo_sha256"],
            )
            if method == "fixed-identity":
                preds = fixed(case)
                inference_status = "ok"
            else:
                data = (HERE / "events" / rel).read_bytes()
                e = json.loads(data)
                assert sha(data) == v["source_sha256"] and (
                    repeat,
                    method,
                    key,
                    arm,
                ) == tuple(e[k] for k in ("repeat", "method", "case", "arm"))
                inference_status = e["status"]
                preds = e.get("predictions", [])
                if method in MODELS:
                    prompt, images = inputs[key, arm]
                    assert e["images_sha256"] == [sha(img) for img in images] and e[
                        "prompt_sha256"
                    ] == sha(prompt.encode())
                    if e.get("response_body") is not None:
                        uid = e["provider_request_id"]
                        assert uid not in ids
                        ids.add(uid)
                        try:
                            rescored = proposals(case, e["response_body"], method)
                        except (KeyError, ValueError, TypeError):
                            assert inference_status == "invalid"
                        else:
                            assert inference_status == "ok" and preds == rescored
                else:
                    assert e["photo_sha256"] == case["photo_sha256"]
                    assert e["gallery_sha256"] == galleries[arm]
                native.append(
                    dict(
                        **common,
                        status=inference_status,
                        **(
                            native_scores(case, preds)
                            if inference_status == "ok"
                            else {}
                        ),
                    )
                )
                usage = e.get("cli_usage", {})
                calls.append(
                    dict(
                        **common,
                        status=inference_status,
                        recognition_ms=e.get("request_ms"),
                        prior_attempt_ms=sum(
                            (a["ms"] or 0) for a in e.get("attempts", [])
                        ),
                        prior_attempts=len(e.get("attempts", [])),
                        input_tokens=usage.get("input_tokens"),
                        cached_input_tokens=usage.get("cached_input_tokens"),
                        output_tokens=usage.get("output_tokens"),
                        reasoning_output_tokens=usage.get("reasoning_output_tokens"),
                        total_tokens=usage["input_tokens"] + usage["output_tokens"]
                        if "input_tokens" in usage
                        else None,
                        proposals=len(preds) if inference_status == "ok" else None,
                        error=e.get("error"),
                        event="events/" + rel,
                    )
                )
            assert inference_status == v["inference_status"] and set(v["viewers"]) == (
                {"bob", "alice"} if inference_status == "ok" else set()
            )
            for viewer in ("alice", "bob"):
                record = dict(
                    **common,
                    viewer=viewer,
                    inference_status=inference_status,
                    view_source="views/" + rel,
                )
                if inference_status == "ok":
                    view = v["viewers"][viewer]
                    assert (
                        view["principal"] == viewer
                        and view["payload"]["sourceSha256"] == case["photo_sha256"]
                    )
                    obs, scored = score_view(case, view, preds, viewer)
                    observations.extend(
                        dict(**common, viewer=viewer, region=i, **o)
                        for i, o in enumerate(obs)
                    )
                    record.update(
                        **scored,
                        authorized_fields=int(view["authorized_fields"]),
                        private_disclosure=int(view["private_disclosure"]),
                        display_action=view["display_action"],
                        lookup_ms=view["lookup_ms"],
                    )
                views.append(record)
    assert len(calls) == EXPECTED_CALLS and len(views) == 2 * EXPECTED_PAIRS
    csvout("recognition-scores.csv", native)
    return calls, views, observations


def operating_arm(row):
    if row["method"] == "fixed-identity":
        return True
    return row["arm"] == (
        "capacity"
        if row["method"] in MODELS and row["task"] == "unregistered"
        else "all-views"
    )


def summarize(calls, views):
    groups = defaultdict(list)
    for v in views:
        key = (v["method"], v["viewer"], v["repeat"])
        groups[key + (v["task"], v["split"], v["condition"], v["arm"])].append(v)
        if operating_arm(v):
            groups[key + ("combined", "all", "all", "operating")].append(v)
    repeat_rows = []
    for (method, viewer, num, task, split, condition, arm), rs in groups.items():
        valid = [r for r in rs if r["inference_status"] == "ok"]
        exact = sum(r["exact_payload"] for r in valid)
        repeat_rows.append(
            dict(
                method=method,
                viewer=viewer,
                repeat=num,
                task=task,
                split=split,
                condition=condition,
                arm=arm,
                planned=len(rs),
                scorable=len(valid),
                exact=exact,
                scheduled_pct=100 * exact / len(rs),
                fields_ok=sum(r["authorized_fields"] for r in valid),
                private_disclosures=sum(r["private_disclosure"] for r in valid),
                registered=sum(r["registered"] for r in valid),
                registered_correct=sum(r["registered_correct"] for r in valid),
                unfamiliar=sum(r["unfamiliar"] for r in valid),
                unfamiliar_labeled=sum(r["unfamiliar_labeled"] for r in valid),
                unwritable_snapshots=sum(
                    r["display_action"] == "invalid_snapshot" for r in valid
                ),
                mean_lookup_ms=average([r["lookup_ms"] for r in valid]),
            )
        )
    csvout("per-repeat.csv", repeat_rows)
    agg = defaultdict(list)
    for r in repeat_rows:
        agg[
            tuple(
                r[k] for k in ("method", "viewer", "task", "split", "condition", "arm")
            )
        ].append(r)
    totals = []
    for key, rs in agg.items():
        row = dict(zip(("method", "viewer", "task", "split", "condition", "arm"), key))
        for field in (
            "planned",
            "scorable",
            "exact",
            "fields_ok",
            "private_disclosures",
            "registered",
            "registered_correct",
            "unfamiliar",
            "unfamiliar_labeled",
            "unwritable_snapshots",
        ):
            row[field] = sum(r[field] for r in rs)
        xs = [r["scheduled_pct"] for r in rs]
        row.update(
            mean_exact_pct=average(xs),
            sd_pp=statistics.stdev(xs),
            se_pp=statistics.stdev(xs) / math.sqrt(len(xs)),
        )
        totals.append(row)
    csvout("accuracy.csv", totals)
    summarize_cost(calls, "latency-tokens.csv", "cost-per-repeat.csv")


def summarize_cost(calls, filename, repeat_file):
    groups = defaultdict(list)
    for c in calls:
        keys = {
            (c["method"], c["task"], c["split"], c["condition"], c["arm"]),
            (c["method"], c["task"], "all", "all", c["arm"]),
            (c["method"], "all", "all", "all", "all-tested"),
        }
        if operating_arm(c):
            keys.add((c["method"], "all", "all", "all", "operating"))
        for k in keys:
            groups[k].append(c)
    fields = (
        "recognition_ms",
        "input_tokens",
        "cached_input_tokens",
        "output_tokens",
        "total_tokens",
    )
    aggregate, per_repeat = [], []
    for key, rs in sorted(groups.items()):
        base = dict(zip(("method", "task", "split", "condition", "arm"), key))
        r = dict(
            **base,
            calls=len(rs),
            valid=sum(c["status"] == "ok" for c in rs),
            timed=sum(c["recognition_ms"] is not None for c in rs),
            usage_reported=sum(c["total_tokens"] is not None for c in rs),
            transport_retries=sum(c["prior_attempts"] for c in rs),
        )
        separate = defaultdict(list)
        for c in rs:
            separate[c["repeat"]].append(c)
        repeats = []
        for n, batch in sorted(separate.items()):
            item = dict(**base, repeat=n, calls=len(batch))
            for field in fields:
                item["mean_" + field] = average(
                    [c[field] for c in batch if c[field] is not None]
                )
            repeats.append(item)
        for field in fields:
            r["mean_" + field] = average([c[field] for c in rs if c[field] is not None])
            means = [
                i["mean_" + field] for i in repeats if i["mean_" + field] is not None
            ]
            r["sd_of_repeat_means_" + field] = (
                statistics.stdev(means) if len(means) > 1 else None
            )
        aggregate.append(r)
        per_repeat.extend(repeats)
    csvout(filename, aggregate)
    if repeat_file:
        csvout(repeat_file, per_repeat)


def historical_cost():
    old = ROOT / "experiments/drive-comparison/team-runs/astra-sol-15/events"
    rows = []
    for path in sorted(old.glob("*/*/*/*/*.json")):
        e = json.loads(path.read_bytes())
        usage = e.get("cli_usage", {})
        rows.append(
            dict(
                method=e["model"],
                repeat=e["repeat"],
                task="registered" if e["task"] == "sheets" else "unregistered",
                split="scenes" if e["task"] == "sheets" else "planned",
                condition=e["task"],
                arm=e["arm"],
                status=e["status"],
                recognition_ms=e["request_ms"],
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
                cached_input_tokens=usage.get("cached_input_tokens"),
                total_tokens=usage["input_tokens"] + usage["output_tokens"]
                if usage
                else None,
                prior_attempts=len(e.get("timeouts_before_reply", [])),
            )
        )
    assert len(rows) == 1040
    summarize_cost(rows, "historical-n20-latency-tokens.csv", None)


def main():
    calls, views, obs = make_rows()
    csvout("inference.csv", calls)
    csvout("viewer-scores.csv", views)
    csvout("area-scores.csv", obs)
    summarize(calls, views)
    historical_cost()
    print(
        len(calls),
        "inferences;",
        len(views),
        "scheduled viewer payloads;",
        len(obs),
        "scored marked positions",
    )


if __name__ == "__main__":
    main()
