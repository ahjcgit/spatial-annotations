"""Adapt a vision CLI that reads a prompt on stdin and emits JSON on stdout."""

import argparse
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-flag", help="Optional flag to repeat before each JPEG")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if len(command) < 2 or command.count("{images}") != 1:
        parser.error("Supply a command with one {images} argument for the pictures")
    body = json.load(sys.stdin)
    content = body["messages"][0]["content"]
    with tempfile.TemporaryDirectory() as tmp:
        images = []
        for number, item in enumerate(content[1:], 1):
            path = Path(tmp) / f"image-{number}.jpg"
            data = item["image_url"]["url"].split(",", 1)[1]
            path.write_bytes(base64.b64decode(data, validate=True))
            if args.image_flag:
                images.append(args.image_flag)
            images.append(str(path))
        argv = []
        for arg in command:
            if arg == "{images}":
                argv.extend(images)
            else:
                argv.append(body["model"] if arg == "{model}" else arg)
        return subprocess.run(
            argv, check=False, input=content[0]["text"].encode("utf-8")
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
