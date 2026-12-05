"""Publish completed paired VLM runs with reference labels for the drive dashboard."""

import argparse
import statistics
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from drive_vlm_loop import digest, read, save
from drive_vlm_matrix import ARMS


def build(plan, runs, out, recorded_source=None):
    spec = read(plan / "plan.json")
    truth = read(plan / "truth.json")
    original = read(plan / "historical.json")["scenes"]
    data = {
        "models": [],
        "cases": spec["cases"],
        "truth": truth,
        "original": {k: v["measurements"] for k, v in original.items()},
        "results": {},
    }
    manifest_hash = digest((plan / "plan.json").read_bytes())
    paths = [
        (p, "plan/" + str(p.relative_to(plan)))
        for p in sorted(plan.rglob("*"))
        if p.is_file()
    ]
    for folder in runs:
        meta = read(folder / "run.json")
        if meta["plan_sha256"] != manifest_hash:
            raise ValueError("Run does not match supplied plan")
        model = meta["model"]
        if model in data["models"]:
            raise ValueError("Provide one run per model")
        sources = {
            "runner_sha256": "drive_vlm_matrix.py",
            "adapter_sha256": "drive_codex_vision.py",
            "overlap_sha256": "drive_features.py",
            "legacy_scorer_sha256": "drive_comparison.py",
            "parser_sha256": "drive_vlm_loop.py",
        }
        if "common_sha256" in meta:
            sources = {
                "runner_sha256": "drive_vlm_matrix.py",
                "common_sha256": "drive_vlm_common.py",
                "adapter_sha256": "drive_codex_vision.py",
            }
        for field, filename in sources.items():
            source = (recorded_source or Path(__file__).parent) / filename
            if digest(source.read_bytes()) != meta[field]:
                raise ValueError(f"Archived runner source changed: {filename}")
            if not data["models"]:
                paths.append((source, "runner/" + filename))
        if meta.get("rescoring_source_sha256"):
            scorer = Path(__file__).with_name("drive_vlm_matrix.py")
            if digest(scorer.read_bytes()) != meta["rescoring_source_sha256"]:
                raise ValueError("Rescoring source changed")
            if not data["models"]:
                paths.append((scorer, "rescoring/drive_vlm_matrix.py"))
                if "rescoring_common_sha256" in meta:
                    common = scorer.with_name("drive_vlm_common.py")
                    if digest(common.read_bytes()) != meta["rescoring_common_sha256"]:
                        raise ValueError("Rescoring helper changed")
                    paths.append((common, "rescoring/drive_vlm_common.py"))
        data["models"].append(model)
        rows = read(folder / "summary.json")
        data["results"][model] = {"conditions": {}, "cases": {}}
        jobs = []
        for job in spec["jobs"]:
            if job["repeat"] != 1:
                raise ValueError("This dashboard shows a single paired repeat")
            e = read(folder / "events" / (job["id"] + ".json"))
            if e["status"] == "started":
                raise ValueError("Run has a pending request")
            jobs.append(e)
            data["results"][model]["cases"].setdefault(e["case"], {})[e["arm"]] = {
                k: e.get(k)
                for k in (
                    "status",
                    "scores",
                    "matches",
                    "request_ms",
                    "usage",
                    "predictions",
                    "error",
                )
            }
        for arm in ARMS:
            sample = [e for e in jobs if e["arm"] == arm]
            times = [e["request_ms"] for e in sample if e["status"] == "ok"]
            data["results"][model]["conditions"][arm] = {
                **{r["split"]: r for r in rows if r["arm"] == arm},
                "completed": dict(Counter(e["status"] for e in sample)),
                "median_ms": statistics.median(times) if times else None,
            }
        paths.extend(
            (p, model + "/" + str(p.relative_to(folder)))
            for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name != ".lock"
        )
    save(out / "codex-replay.json", data)
    package = out / "artifacts/codex-replay-evidence.zip"
    with ZipFile(package.with_suffix(".tmp"), "w", ZIP_DEFLATED, compresslevel=3) as z:
        for path, name in paths:
            z.write(path, name)
        z.write(out / "codex-replay.json", "comparison.json")
    package.with_suffix(".tmp").replace(package)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument(
        "--recorded-source", type=Path, help="Source snapshot used during inference"
    )
    a = p.parse_args()
    build(a.plan, a.runs, a.out, a.recorded_source)
