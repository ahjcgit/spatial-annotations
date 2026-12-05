"""Regression checks for identity, localization and timing denominators in the real replay."""

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drive_comparison import OUT, pair, summarize_boxes


def test_duplicate_and_withheld_boxes_have_distinct_outcomes():
    refs = [{"box": [2, 0, 12, 10], "truth": "B"}]
    proposals = [
        {"box": [0, 0, 10, 10], "alias": "B"},
        {"box": [2, 0, 12, 10], "alias": "unknown"},
    ]
    score = summarize_boxes([{"refs": refs, "model": proposals}], "model")
    assert score["false_boxes"] == score["withheld_matched"] == 1
    assert score["wrong_matched"] == score["correct"] == 0


def test_saved_replay_preserves_scene_and_timing_boundaries():
    d = json.loads((OUT / "results.json").read_text())
    assert sum(len(s["refs"]) for s in d["scenes"]) == 18
    for method, score in d["box_metrics"].items():
        assert summarize_boxes(d["scenes"], method) == score
    assert d["box_metrics"]["qwen"]["withheld_matched"] == 1
    qwen_hits = [(s["id"], m) for s in d["scenes"] for m in pair(s["qwen"], s["refs"])]
    assert [scene for scene, _ in qwen_hits] == ["scene04"]
    assert {s["scene"] for s in d["sim"]} == {
        "scene02",
        "scene03",
        "scene04",
        "scene05",
    }
    for s in d["sim"]:
        assert s["simulated_ms"] == pytest.approx(
            s["capture_ms"] + s["compute_ms"] + s["submit_ack_ms"]
        )
    rows = list(csv.DictReader((OUT / "row-localization.csv").open()))
    assert len(rows) == 2 * 2 * 20
    c = [
        r
        for r in rows
        if r["method"] == "nanodet"
        and r["rule"] == "phone"
        and r["identifiable"] == "True"
    ]
    assert len(c) == 8 and sum(r["focal_hit"] == "True" for r in c) == 4
