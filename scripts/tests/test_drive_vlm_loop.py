"""Check blinded inputs, archive equivalence and failure accounting for the replay CLI."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import drive_vlm_loop as loop


def test_archive_matches_field_measurements(tmp_path):
    out = tmp_path / "archive"
    assert loop.run(Namespace(command="archive", model=None, out=out))
    result = loop.read(out / "summary.json")
    assert [
        result[k]
        for k in ("targets", "proposals", "matched", "withheld_matched", "correct")
    ] == [18, 27, 1, 1, 0]
    with pytest.raises(FileExistsError):
        loop.run(Namespace(command="archive", model=None, out=out))


def test_endpoint_preserves_blinding_and_includes_failures(tmp_path, monkeypatch):
    prompt, gallery, cases, _ = loop.study()
    requests = []

    def respond(req):
        index = len(requests)
        body = json.loads(req.content)
        requests.append(body)
        assert body["model"] == "requested-vision"
        assert body["messages"] == loop.inputs(prompt, gallery, cases[index]["photo"])
        assert str(req.url) == "http://localhost:8888/v1/chat/completions"
        if index == 0:
            return httpx.Response(429)
        reply = loop.read(cases[index]["record"] / "response.json")
        reply["model"] = "reported-version"
        if index == 1:
            reply["choices"][0]["message"]["content"] = "broken"
        return httpx.Response(200, json=reply)

    client = httpx.Client
    monkeypatch.setattr(
        loop.httpx,
        "Client",
        lambda **opts: client(transport=httpx.MockTransport(respond), **opts),
    )
    out = tmp_path / "endpoint"
    args = Namespace(
        command="run",
        out=out,
        model="requested-vision",
        endpoint="http://localhost:8888/v1",
        timeout=20,
    )
    assert not loop.run(args)
    summary = loop.read(out / "summary.json")
    assert (
        len(requests) == 5 and summary["valid_scenes"] == 3 and summary["targets"] == 18
    )
    assert loop.read(out / "scene01.json")["error"] == "HTTP 429"
    assert loop.read(out / "scene02.json")["content"] == "broken"
    assert loop.read(out / "scene03.json")["reported_model"] == "reported-version"


def test_import_checks_bundle_and_scores_known_boxes(tmp_path):
    bundle = tmp_path / "blind"
    prompt, gallery, cases, manifest = loop.study()
    loop.prepare(bundle, prompt, gallery, cases, manifest)
    for case in cases:
        boxes = [
            {
                "alias": r["truth"],
                "bbox_1000": [
                    1000 * x / size for x, size in zip(r["box"], case["size"] * 2)
                ],
            }
            for r in case["refs"]
        ]
        loop.save(bundle / (case["id"] + ".json"), {"detections": boxes})
    args = Namespace(
        command="import", responses=bundle, out=tmp_path / "score", model="test-fixture"
    )
    assert loop.run(args)
    result = loop.read(args.out / "summary.json")
    assert result["correct"] == 18 and result["median_successful_request_ms"] is None
    (bundle / "scene01.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        loop.run(args)


@pytest.mark.parametrize(
    "box", [[-1, 3, 100, 90], [10, 30, 20, 29], [10, 10, 10.01, 50]]
)
def test_invalid_boxes_fail_the_scene(box):
    with pytest.raises(ValueError, match="bounding box"):
        loop.detections(
            json.dumps({"detections": [{"alias": "A", "bbox_1000": box}]}), (480, 640)
        )
