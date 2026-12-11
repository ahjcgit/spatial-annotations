"""Prepare balanced RayNeo collections and score fixed-position and judge predictions."""
import argparse
import csv
import itertools
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parent / "backend"))
from judge import data


def write_csv(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def schedule(split, rng):
    sessions = [[], []]
    for angle, area, order in itertools.product((0, 45), ("enrollment", "new"), ("stay", "swap")):
        roles = list(itertools.product("AB", ("left", "right")))
        rng.shuffle(roles)
        for i, (left, slot) in enumerate(roles[:1] if split == "development" else roles):
            sessions[i % 2].append((angle, area, order, left, slot, "visible"))
    for i in range(2 if split == "development" else 8):
        sessions[i % 2].append((45 if i % 4 < 2 else 0, "new" if i % 4 in (0, 3) else "enrollment",
                                "stay", "AB"[i % 2], ("left", "right")[i % 2],
                                ("absent", "covered")[(i // 2 + i % 2) % 2]))
    for session, rows in enumerate(sessions, 1):
        rng.shuffle(rows)
        for row in rows:
            yield session, row


def prepare(root, split, seed):
    rng = random.Random(seed)
    study = data.blank(root)
    study["split"] = split
    truth, plan = {}, []
    for i, (session, row) in enumerate(schedule(split, rng), 1):
        angle, area, order, left, slot, visibility = row
        take = f"t{i:02}"
        plan.append(dict(take=take, session=session, angle_deg=angle, area=area, order=order,
                         start_left=left, focal_slot=slot, visibility=visibility,
                         left_x="", left_y="", right_x="", right_y="", actual_angle_deg="",
                         site="", deviation=""))
        for stage in ("start", "test"):
            key = f"{take}-{stage}"
            study["cases"].append(dict(id=key, take=take, image=f"images/{key}.jpg",
                                       box=None, time_ms=None, prior=f"{take}-start" if stage == "test" else None,
                                       gap=True, deadline_ms=None, second=None))
            truth[key] = dict(condition=f"{angle}deg/{area}/{order}/{visibility}", stage=stage,
                              body=None, identifiable=None)
    data.save(root / "observations.json", study)
    data.save(root / "truth.json", truth)
    write_csv(root / "operator.csv", plan)
    data.save(root / "design.json", dict(seed=seed, split=split, takes=len(plan)))


def seal_study(root):
    practice = data.read(root / "observations.json").get("split") == "development"
    for row in read_csv(root / "operator.csv"):
        centers = [float(row[key]) for key in ("left_x", "left_y", "right_x", "right_y")]
        if not all(0 <= value <= 1 for value in centers) or centers[0] >= centers[2]:
            raise ValueError(f"Invalid start centers for {row['take']}")
        angle = row["actual_angle_deg"].strip()
        missing_practice_angle = practice and not angle and "unmeasured" in row["deviation"].lower()
        if not row["site"] or not (missing_practice_angle or (angle and math.isfinite(float(angle)))):
            raise ValueError(f"Record the site and observed angle for {row['take']}")
    data.seal(root)
    seal = data.read(root / "seal.json")
    seal["operator_sheet"] = data.sha(root / "operator.csv")
    data.save(root / "seal.json", seal)


def fractions(rows):
    eligible = [r for r in rows if r["eligible"]]
    negative = [r for r in rows if not r["eligible"]]
    return dict(takes=len(rows), eligible=len(eligible), correct=sum(r["correct"] for r in eligible),
                wrong_shows=sum(r["wrong_show"] for r in rows), unsafe_opportunities=len(negative),
                unsafe_shows=sum(r["wrong_show"] for r in negative),
                withheld=sum(r["shown"] is None for r in rows))


def compare(root, run, dest):
    study = data.verified(root)
    truth = data.truth_key(root, study["cases"])
    seal = data.read(root / "seal.json")
    meta = data.read(run / "run.json")
    if meta["seal"] != seal or data.sha(root / "truth.json") != seal["truth"]:
        raise ValueError("Input seal mismatch")
    if seal.get("operator_sheet") != data.sha(root / "operator.csv"):
        raise ValueError("Operator sheet differs from the sealed positions")
    if meta["repeats"] != 1 or set(meta["arms"]) != {"local", "direct", "temporal", "duplicate"} or meta["variants"] != ["withheld"]:
        raise ValueError("Use the four planned arms, withheld hints and one repeat")
    cases = {c["take"]: c for c in study["cases"] if c["id"].endswith("-test")}
    plan = {p["take"]: p for p in read_csv(root / "operator.csv")}
    if set(cases) != set(plan):
        raise ValueError("Operator sheet and test cases differ")
    rows = []
    def add(take, arm, shown, elapsed=None, error=None):
        key = truth[cases[take]["id"]]
        eligible = key["identifiable"] and key["body"] in ("A", "B")
        correct = eligible and shown == key["body"]
        rows.append(dict(take=take, condition=key["condition"], arm=arm, truth=key["body"],
                         eligible=eligible, shown=shown, correct=correct, wrong_show=shown is not None and not correct,
                         elapsed_ms=elapsed, error=error))

    for take, c in cases.items():
        p = plan[take]
        with Image.open(root / c["image"]) as im:
            w, h = im.size
        x0, y0, x1, y1 = c["box"]
        x, y = (x0+x1)/(2*w), (y0+y1)/(2*h)
        centers = [(float(p[k+"_x"]), float(p[k+"_y"])) for k in ("left","right")]
        if not all(0 <= v <= 1 for pair in centers for v in pair) or centers[0][0] >= centers[1][0]:
            raise ValueError(f"Invalid normalized start centers for {take}")
        left = truth[take+"-start"]["body"]
        if left not in ("A", "B"):
            raise ValueError(f"Verify the start-left body for {take}")
        distances = [math.hypot(x-cx, y-cy) for cx, cy in centers]
        right = "B" if left == "A" else "A"
        add(take, "fixed_position", None if distances[0] == distances[1] else
            (left if distances[0] < distances[1] else right))
    seen = set()
    for line in (run/"events.jsonl").read_text().splitlines():
        e = json.loads(line)
        take = e["take"]
        pair = (take, e["arm"])
        if take not in cases or e["case"] != cases[take]["id"] or e["arm"] not in meta["arms"] or pair in seen:
            raise ValueError("Unexpected or duplicate event")
        seen.add(pair)
        add(take, e["arm"], e["applied"]["alias"], e["elapsed_ms"], e["error"])
        if e["arm"] == "local":
            add(take, "nearest_appearance", e["candidate"])
    if seen != set(itertools.product(cases, meta["arms"])):
        raise ValueError("Missing planned test decisions")
    by_arm = defaultdict(dict)
    grouped = defaultdict(list)
    for row in rows:
        by_arm[row["arm"]][row["take"]] = row
        grouped[row["arm"], row["condition"]].append(row)
    summary = []
    for (arm, condition), group in grouped.items():
        summary.append(dict(arm=arm, condition=condition, **fractions(group)))
    factor_rows = []
    for arm, values in by_arm.items():
        for field in ("session", "angle_deg", "area", "order", "visibility"):
            levels = defaultdict(list)
            for take, outcome in values.items():
                levels[plan[take][field]].append(outcome)
            for level, outcomes in levels.items():
                factor_rows.append(dict(arm=arm, factor=field, level=level, **fractions(outcomes)))

    differences = []
    for arm, baseline in (("direct", "fixed_position"), ("direct", "nearest_appearance"),
                          ("temporal", "direct"), ("temporal", "duplicate")):
        groups = defaultdict(list)
        for take, row in by_arm[arm].items():
            if not row["eligible"]:
                continue
            delta = int(row["correct"]) - int(by_arm[baseline][take]["correct"])
            groups["all_eligible"].append(delta)
            setup = plan[take]
            if (setup["angle_deg"], setup["area"], setup["order"]) != ("0", "enrollment", "stay"):
                groups["changed"].append(delta)
            groups[setup["order"]].append(delta)
        for subset, pairs in groups.items():
            rng = random.Random(20261130)
            draws = sorted(mean(rng.choices(pairs, k=len(pairs))) for _ in range(5000))
            differences.append(dict(arm=arm, baseline=baseline, subset=subset, eligible_pairs=len(pairs),
                                    wins=pairs.count(1), losses=pairs.count(-1), ties=pairs.count(0),
                                    difference_pp=round(100*mean(pairs),2),
                                    bootstrap_low_pp=round(100*draws[124],2),
                                    bootstrap_high_pp=round(100*draws[4874],2)))
    data.fresh(dest)
    write_csv(dest/"decisions.csv",rows)
    write_csv(dest/"conditions.csv",summary)
    write_csv(dest/"by-factor.csv",factor_rows)
    if differences:
        write_csv(dest/"paired.csv",differences)
    data.save(dest/"summary.json",dict(provider=meta["provider"],model=meta["model"],
                                      groups={a:fractions(list(rr.values())) for a,rr in by_arm.items()},
                                      operator_sheet_sha256=data.sha(root/"operator.csv")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("study",type=Path)
    prep.add_argument("--split",choices=["development","evaluation"],required=True)
    prep.add_argument("--seed",type=int,required=True)
    seal_parser = commands.add_parser("seal")
    seal_parser.add_argument("study", type=Path)
    score = commands.add_parser("compare")
    for name in ("study","run","out"):
        score.add_argument(name,type=Path)
    args = parser.parse_args()
    if args.cmd == "prepare":
        prepare(args.study,args.split,args.seed)
    elif args.cmd == "seal":
        seal_study(args.study)
    else:
        compare(args.study,args.run,args.out)
