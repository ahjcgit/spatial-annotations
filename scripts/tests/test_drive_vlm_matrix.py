"""Protocol regressions for the paired profile and label attribution experiment."""

import csv
import json
import sqlite3
import sys
from argparse import Namespace
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import drive_vlm_matrix as m


def test_plan_inputs_and_counterbalanced_repeats(tmp_path):
    folder = tmp_path / "plan"
    m.plan(Namespace(out=folder, seed=42, repeats=2, cases=None))
    spec = m.read(folder / "plan.json")
    assert len(spec["jobs"]) == 150 and len({j["id"] for j in spec["jobs"]}) == 150
    assert len(m.read(folder / "truth.json")) == 25
    assert (
        sum(
            x.get("identifiable", False) for x in m.read(folder / "truth.json").values()
        )
        == 8
    )
    with sqlite3.connect(folder / "catalog.sqlite") as db:
        notes = dict(db.execute("SELECT key,display_label FROM objects"))
    assert notes == {"A": "Backup", "B": "Archive", "C": "Dead", "D": "Formatted"}
    for key in [*notes, None]:
        detection = {
            "bbox_1000": [10, 10, 500, 500],
            "alias": key or "unknown",
            "label_key": key,
            "cue": "test",
            "decision_reason": "test",
        }
        result = m.parse(json.dumps({"detections": [detection]}), (480, 640), notes)
        assert result[0]["display_label"] == notes.get(key)
    messages = {}
    for arm, n in zip(m.ARMS, [4, 2, 1]):
        job = {"case": "t01", "arm": arm}
        content = m.request_body(folder, job, "test", {})["messages"][0]["content"]
        assert len(content) == 1 + n
        assert content[0]["text"] == (folder / "prompt.txt").read_text()
        assert "Blue WD" in content[0]["text"] and "t01" not in content[0]["text"]
        messages[arm] = content
    assert messages["all-views"][1] == messages["front-only"][1]
    assert all(x[-1] == messages["names-only"][-1] for x in messages.values())


def pred(box, alias, key):
    return {"box": box, "alias": alias, "label_key": key}


def test_guess_display_and_withhold_have_distinct_scores():
    ref = {"box": [0, 0, 100, 100], "truth": "B"}
    predictions = [pred(ref["box"], "B", None), pred([200, 200, 300, 300], "A", "A")]
    result, _ = m.score({"split": "scenes"}, {"refs": [ref]}, predictions, True)
    assert result["identified"] == 1 and result["matched_withheld"] == 1
    assert (
        result["labels_on_correct_body"] == 0
        and result["wrong_or_unmatched_labels"] == 1
    )
    for body, visible, guessed, note, valid, expected in [
        ("B", False, "B", "B", True, 1),
        ("B", True, "B", "B", True, 1),
        ("B", False, "B", None, True, 0),
        ("B", False, None, None, True, 0),
        ("B", True, "A", "B", True, 0),
        ("B", True, "B", "A", True, 0),
        ("none", False, None, None, True, 1),
        ("none", False, "B", "B", True, 0),
        ("none", False, None, None, False, 0),
    ]:
        guesses = [pred(ref["box"], guessed, note)] if guessed else []
        answer = {"box": ref["box"], "body": body, "identifiable": visible}
        row, _ = m.score({"split": "rows"}, answer, guesses, valid)
        assert row["correct_focal_action"] == expected


def test_recording_compare_and_resume(tmp_path, monkeypatch, capsys):
    plan = tmp_path / "plan"
    out = tmp_path / "run"
    m.plan(Namespace(out=plan, seed=2, repeats=1, cases=["scene04", "t01"]))
    received = []

    def endpoint(request):
        body = json.loads(request.content)
        received.append(body)
        if len(received) == 2:
            return httpx.Response(429, json={"error": "rate limited"})
        return httpx.Response(
            200,
            json={
                "id": "req",
                "model": "test-revision",
                "usage": {"prompt_tokens": 9, "completion_tokens": 5},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": '{"detections":[]}',
                            "reasoning_summary": "No drive selected.",
                        },
                    }
                ],
            },
        )

    client = httpx.Client
    monkeypatch.setattr(
        m.httpx,
        "Client",
        lambda **kw: client(transport=httpx.MockTransport(endpoint), **kw),
    )
    a = Namespace(
        plan=plan,
        out=out,
        model="test",
        endpoint="http://localhost:1234/v1",
        minimal_request=False,
        setup=None,
        timeout=3,
        resume=False,
    )
    with pytest.raises(SystemExit):
        m.benchmark(a)
    jobs = m.read(plan / "plan.json")["jobs"]
    assert len(received) == 6
    for job, body in zip(jobs, received, strict=True):
        e = m.read(out / "events" / (job["id"] + ".json"))
        assert body == m.read(out / e["request_file"])
        assert e["request_ms"] >= 0 and e["client_process_cpu_ms"] >= 0
        if e["status"] == "ok":
            assert (
                e["reported_model"] == "test-revision"
                and e["usage"]["prompt_tokens"] == 9
            )
            assert e["provider_reasoning"]["reasoning_summary"] == "No drive selected."
        else:
            assert e["http_status"] == 429 and "rate limited" in e["response_body"]
    # An interruption is visible and never silently repeated.
    interrupted = out / "events" / (jobs[0]["id"] + ".json")
    e = m.read(interrupted)
    e.update(status="started", predictions=[])
    m.save(interrupted, e)
    a.resume = True
    with pytest.raises(SystemExit):
        m.benchmark(a)
    assert len(received) == 6 and m.read(interrupted)["status"] == "interrupted"
    capsys.readouterr()
    m.compare(Namespace(runs=[out]))
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 6 and sum(int(r["valid"]) for r in rows) == 4
    (plan / "front.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="inputs"):
        m.benchmark(a)


def test_abstentions_misses_and_refusals_stay_in_denominator():
    boxes = [[x, 0, x + 10, 10] for x in (0, 20, 40, 60)]
    refs = [{"box": b, "truth": k} for b, k in zip(boxes, "ABCD", strict=True)]
    guesses = [
        pred(boxes[0], "A", "A"),
        pred(boxes[1], "unknown", None),
        pred(boxes[2], "C", None),
    ]
    scene = {"split": "scenes"}
    scored, _ = m.score(scene, {"refs": refs}, guesses, True)
    assert (
        scored["targets"],
        scored["correct_id_and_note"],
        scored["present_failures"],
        scored["present_abstentions"],
        scored["missed"],
    ) == (4, 1, 3, 2, 1)
    failed, _ = m.score(scene, {"refs": refs}, guesses, False)
    assert failed["present_failures"] == 4
    empty, _ = m.score(
        {"split": "rows"}, {"body": "none", "box": boxes[1]}, guesses, True
    )
    assert empty["empty_correct"] == 0 and empty["empty_with_detection"] == 1
    with pytest.raises(ValueError, match="declined"):
        m.parse('{"detections": [], "abstain": true}', (480, 640), {})
    with pytest.raises(ValueError, match="refused"):
        m.completion_content({"choices": [{"message": {"refusal": "uncertain"}}]}, {})
