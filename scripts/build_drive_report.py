"""Build a portable report from saved measurements. Does not rerun inference."""

import argparse
import base64
import csv
import json
from pathlib import Path

from drive_comparison import FIELD, pair

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/drive-comparison"


def build(folder):
    if folder.resolve() != OUT.resolve():
        (folder / "README.md").write_bytes((OUT / "README.md").read_bytes())
    d = json.loads((folder / "results.json").read_text())
    comparison = folder / "codex-replay.json"
    if comparison.is_file():
        d["codex"] = json.loads(comparison.read_text())
    d["gallery"] = {
        alias: "data:image/jpeg;base64,"
        + base64.b64encode(
            (FIELD / "evaluation/refs" / f"{alias}-1.jpg").read_bytes()
        ).decode()
        for alias in "ABCD"
    }
    for scene in d["scenes"]:
        data = (ROOT / scene["path"]).read_bytes()
        scene["photo"] = "data:image/jpeg;base64," + base64.b64encode(data).decode()
        scene["pairs"] = {}
        for method in d["box_metrics"]:
            scene["pairs"][method] = [
                [m["pred"], m["ref"], round(m["iou"], 3)]
                for m in pair(scene[method], scene["refs"])
            ]
    d["crops"] = list(csv.DictReader((folder / "crop-decisions.csv").open()))
    d["rowDetection"] = list(csv.DictReader((folder / "row-localization.csv").open()))
    template = (Path(__file__).parent / "drive_report.html").read_text()
    (folder / "index.html").write_text(
        template.replace(
            "__DRIVE_DATA__",
            json.dumps(d, separators=(",", ":")).replace("<", "\\u003c"),
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    build(p.parse_args().out)
