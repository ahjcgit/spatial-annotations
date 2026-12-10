import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drive_codex_vision import infer


@pytest.mark.parametrize("item_type", ["agent_message", "command_execution"])
def test_codex_notices_and_tool_use(monkeypatch, item_type):
    body = {
        "model": "selected",
        "messages": [
            {
                "content": [
                    {"type": "text", "text": "prompt"},
                    {"image_url": {"url": "data:image/jpeg;base64,YWJj"}},
                ]
            }
        ],
    }
    output = [
        {
            "type": "item.completed",
            "item": {"type": "error", "message": "configuration notice"},
        },
        {
            "type": "item.completed",
            "item": {"type": item_type, "text": '{"detections":[]}'},
        },
        {"type": "turn.completed", "usage": {"input_tokens": 99, "output_tokens": 4}},
    ]

    def fake(cmd, **kw):
        assert cmd[cmd.index("--model") + 1] == "selected"
        assert kw["input"] == "prompt"
        assert Path(cmd[cmd.index("-i") + 1]).read_bytes() == b"abc"
        return SimpleNamespace(
            stdout="\n".join(json.dumps(v) for v in output), returncode=0, stderr=""
        )

    monkeypatch.setattr("drive_codex_vision.subprocess.run", fake)
    event = {}
    if item_type == "command_execution":
        with pytest.raises(ValueError, match="Unexpected tool use"):
            infer(body, event, 10)
    else:
        assert json.loads(infer(body, event, 10)) == {"detections": []}
        assert event["usage"]["prompt_tokens"] == 99 and event["cli_notices"] == [
            "configuration notice"
        ]
