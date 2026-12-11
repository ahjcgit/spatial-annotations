"""Verify saved model responses and publish the recognition comparisons and source traces."""

import argparse
import csv
import json
import os
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime
from html import escape
from zipfile import ZipFile

from collect import CLOUD, HERE, STRESS, grade
from drive_vlm_common import intersect_over_union
from PIL import Image, ImageDraw

PUBLIC = HERE / "public"
MODELS = {CLOUD[0]: "Astra 6.2", CLOUD[1]: "Sol 6.2"}
ARMS = {
    "names-only": "No sheets",
    "front-only": "Front sheet",
    "all-views": "Three sheets",
}
CATALOG = {
    "A": "blue WD",
    "B": "black Seagate 2 TB",
    "C": "white Seagate 250 GB",
    "D": "white Seagate 500 GB",
}
PHOTOS = (
    HERE.parents[2]
    / "context-labels/viewpoint-study/2026-12-03-four-drives/evaluation/images"
)
STYLE = """*{box-sizing:border-box}body{background:#11171b;color:#edf2f5;font:1rem/1.55 system-ui,sans-serif;margin:auto;max-width:60rem;padding:1.1rem;font-variant-numeric:tabular-nums}a{color:#94e5cf}h1{line-height:1.15}h2{margin-top:2rem}h3{margin:1.25rem 0 .4rem}p{max-width:78ch}th,td{padding:.4rem .6rem;text-align:right;border-bottom:1px solid #455259}th:first-child,td:first-child{text-align:left}table{border-collapse:collapse}.scroll{overflow-x:auto}.muted,figcaption{color:#c2cdd3}.examples{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr));gap:1.4rem}.examples figure{margin:0}.examples img{height:auto;width:100%;max-width:24rem}.examples p{margin:.4rem 0}.comparison img{width:46%;max-width:15rem}"""


def atomic(path, content):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content)
    temp.replace(path)


def link(name, target):
    path = PUBLIC / name
    if not path.is_symlink():
        path.symlink_to(os.path.relpath(target, path.parent))


def examples():
    manifest = json.loads((STRESS / "manifest.json").read_text())
    cards = []
    for cid in ("t17", "t15", "t08", "t20"):
        key = "registered-" + cid
        c = manifest["cases"][key]
        t = c["truth"]["body"]
        box = c["truth"]["box"]
        photo = PHOTOS / (cid + ".jpg")
        im = Image.open(photo).convert("RGB")
        draw = ImageDraw.Draw(im)
        draw.rectangle(box, outline="#00f0c4", width=3)
        label = PUBLIC / (cid + "-outlined.jpg")
        im.save(label, quality=94)
        link(cid + "-original.jpg", photo)
        card = f'<figure><h3>{cid} · {escape(CATALOG[t])} ({t})</h3><a href="{cid}-original.jpg"><img loading="lazy" src="{label.name}" width="480" height="640" alt="Row of drives in {cid}. Green outline marks the operator-confirmed drive."></a><figcaption>Outline added for this report. Open the photo for the unmarked input.</figcaption>'
        for model in CLOUD:
            member = f"events/{model}/01/{key}--all-views.json"
            with ZipFile(STRESS / "events.zip") as archive:
                raw = archive.read(member)
            e = json.loads(raw)
            best = max(
                e["predictions"], key=lambda p: intersect_over_union(p["box"], box)
            )
            iou = intersect_over_union(best["box"], box)
            assert iou >= 0.5 and best["alias"] == best["label_key"] == t
            trace = f"{cid}-{model}.json"
            atomic(PUBLIC / trace, raw.decode("utf-8"))
            card += f'<p><strong>{MODELS[model]} · {t} · overlap {iou:.2f}.</strong> “{escape(best["cue"])}” “{escape(best["decision_reason"])}” <a href="{trace}">Raw response</a></p>'
        cards.append(card + "</figure>")
    return "".join(cards)


def table(head, rows):
    cols = "".join("<th scope='col'>" + escape(v) + "</th>" for v in head)

    def row(vals):
        return (
            "<tr>" + "".join("<td>" + escape(str(x)) + "</td>" for x in vals) + "</tr>"
        )

    return (
        "<div class='scroll'><table><thead><tr>"
        + cols
        + "</tr></thead><tbody>"
        + "".join(row(r) for r in rows)
        + "</tbody></table></div>"
    )


def write_csv(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def snapshot(cards):
    groups = defaultdict(dict)
    by_id = set()
    progress = {}
    for kind, folder, expected in [
        ("Physical", HERE, 480),
        ("Matched", HERE / "paired", 960),
    ]:
        manifest = json.loads((folder / "manifest-cloud.json").read_text())
        for file in (folder / "events").glob("*/*/*.json"):
            e = json.loads(file.read_text())
            m, c, a, r = e["model"], e["case"], e["arm"], e["repeat"]
            spec = manifest["inputs"][c + "/" + a]
            assert (
                m in MODELS
                and 1 <= r <= 20
                and all(e[k] == spec[k] for k in ("images_sha256", "prompt_sha256"))
            )
            assert e["provider_request_id"] not in by_id
            by_id.add(e["provider_request_id"])
            g = grade(
                {"truth": manifest["truth"][c], "task": "registered"},
                e["response_body"],
            )
            assert all(e[k] == v for k, v in g.items())
            gallery, _, pair = a.partition("--")
            arm = pair or "physical"
            pool = groups[kind, m, gallery, arm]
            assert (c, r) not in pool
            pool[c, r] = e
        progress[kind] = sum(len(v) for k, v in groups.items() if k[0] == kind)
        assert progress[kind] <= expected
    completed = sum(progress.values())
    final = completed == 1440 and all(
        (p / "scores-cloud.csv").exists() for p in [HERE, HERE / "paired"]
    )
    stats = []
    for (kind, m, gallery, arm), group in sorted(groups.items()):
        vals = list(group.values())
        n = len(vals)
        correct = sum(e["correct_guess"] for e in vals)
        repeats = defaultdict(list)
        for e in vals:
            repeats[e["repeat"]].append(e["correct_guess"])
        rates = [
            100 * statistics.mean(arr) for arr in repeats.values() if len(arr) == 4
        ]
        stats.append(
            {
                "study": kind,
                "model": m,
                "gallery": gallery,
                "condition": arm,
                "returned": n,
                "scheduled": 80,
                "correct": correct,
                "no_guess": sum(e["guess"] is None for e in vals),
                "localized_id": sum(e["localized_correct_id"] for e in vals),
                "full_repeats": len(rates),
                "sd_repeat_accuracy_pp": round(statistics.stdev(rates), 2)
                if len(rates) >= 2
                else "",
                "mean_seconds": round(
                    statistics.mean(e["request_ms"] for e in vals) / 1000, 2
                ),
                "mean_input_tokens": round(
                    statistics.mean(e["usage"]["prompt_tokens"] for e in vals), 1
                ),
                "mean_output_tokens": round(
                    statistics.mean(e["usage"]["completion_tokens"] for e in vals), 1
                ),
            }
        )
    pairs = []
    physical_rows = []
    paired_rows = []
    for m in CLOUD:
        for a, arm_label in ARMS.items():
            phys = groups["Physical", m, a, "physical"]
            physical_rows.append(
                [
                    MODELS[m],
                    arm_label,
                    sum(e["correct_guess"] for e in phys.values()),
                    len(phys),
                    80,
                ]
            )
            controls = groups["Matched", m, a, "target-only"]
            before = groups["Matched", m, a, "before"]
            keys = controls.keys() & before.keys()
            wins = sum(
                before[k]["correct_guess"] > controls[k]["correct_guess"] for k in keys
            )
            losses = sum(
                before[k]["correct_guess"] < controls[k]["correct_guess"] for k in keys
            )
            wo = sum(controls[k]["correct_guess"] for k in keys)
            wi = sum(before[k]["correct_guess"] for k in keys)
            pairs.append(
                {
                    "model": m,
                    "gallery": a,
                    "matched": len(keys),
                    "target_only_correct": wo,
                    "before_correct": wi,
                    "gained": wins,
                    "lost": losses,
                    "net_pp": round(100 * (wi - wo) / len(keys), 2) if keys else "",
                }
            )
            paired_rows.append(
                [
                    MODELS[m],
                    arm_label,
                    len(keys),
                    wo if keys else "—",
                    wi if keys else "—",
                    f"{wins} / {losses}" if keys else "—",
                ]
            )
    photo_pairs = []
    for model in CLOUD:
        by_photo = defaultdict(lambda: [0, 0, 0])
        for gallery in ARMS:
            before = groups["Matched", model, gallery, "before"]
            control = groups["Matched", model, gallery, "target-only"]
            for case, rep in before.keys() & control.keys():
                cell = by_photo[case]
                cell[0] += control[case, rep]["correct_guess"]
                cell[1] += before[case, rep]["correct_guess"]
                cell[2] += 1
        for case, (without, with_prior, n) in sorted(by_photo.items()):
            photo_pairs.append(
                {
                    "model": model,
                    "source": case,
                    "pairs": n,
                    "without_correct": without,
                    "with_correct": with_prior,
                }
            )
    if photo_pairs:
        write_csv(PUBLIC / "paired-by-photo.csv", photo_pairs)
    if stats:
        write_csv(PUBLIC / "conditions.csv", stats)
    write_csv(PUBLIC / "paired-comparisons.csv", pairs)
    if final:
        assert len(groups) == 18 and all(len(v) == 80 for v in groups.values())
        assert all(x["matched"] == 80 for x in pairs)
    refresh = "" if final else '<meta http-equiv="refresh" content="45">'
    lead = (
        "All 1,440 fresh replies are saved."
        if final
        else f"{completed:,} / 1,440 fresh replies saved."
    )
    summary = ""
    if final:
        totals = []
        for m in CLOUD:
            physical = sum(
                sum(
                    e["correct_guess"]
                    for e in groups["Physical", m, a, "physical"].values()
                )
                for a in ARMS
            )
            both = [p for p in pairs if p["model"] == m]
            control = sum(p["target_only_correct"] for p in both)
            with_before = sum(p["before_correct"] for p in both)
            totals.append(
                [
                    MODELS[m],
                    f"{physical} / 240",
                    f"{control} / 240",
                    f"{with_before} / 240",
                    f"{100 * (with_before - control) / 240:+.1f} pp",
                ]
            )
        summary = table(
            [
                "Model",
                "Physical cover",
                "Digital cover",
                "Digital + before",
                "Change with before",
            ],
            totals,
        )
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{refresh}<meta name="color-scheme" content="dark"><title>Covered-drive identity · Astra and Sol</title><style>{STYLE}</style></head><body>
<h1>Can the model identify the covered drive?</h1><p><strong>{lead}</strong> Physical covers: {progress["Physical"]} / 480. Matched digital covers: {progress["Matched"]} / 960. Updated {datetime.now(UTC):%Y-%m-%d %H:%M UTC}.</p>
<p>One point for the explicitly guessed identity (A–D) matching the operator’s ground truth. Wrong, missing or withheld answers earn zero. Box placement is scored separately in the CSV. Each cell repeats the same four photos 20 times.</p>
{summary}<h2>Physical covers</h2><p>Four original covered photos, one for each registered identity. The capture protocol restaged the drives between takes. None of the four has a verified unobscured before photo.</p>
{table(["Model", "References", "Correct guesses", "Replies", "Planned"], physical_rows)}
<h2>Does seeing the before photo help?</h2><p>Each target is a copy of a real label-facing photo with an opaque grey rectangle over the drive. All pixels outside that rectangle match the decoded original. The model saw the identical target either alone or preceded by its uncovered photo, under the same gallery condition. Each row compares completed pairs with the same model, photo and repetition. Gained / lost counts changes from wrong to right and right to wrong.</p>
{table(["Model", "References", "Pairs", "Correct without", "Correct with", "Gained / lost"], paired_rows)}
<figure class="comparison"><a href="images/registered-t04-before.jpg"><img alt="Actual uncovered drive row" src="images/registered-t04-before.jpg"></a> <a href="images/registered-t04-target.png"><img alt="Same row with a grey rectangle completely covering the blue WD" src="images/registered-t04-target.png"></a><figcaption>t04 · original photo and matched digital target. The model always predicts the covered target.</figcaption></figure>
<p><a href="conditions.csv">Condition scores, repeat SD, timing and token counts</a> · <a href="paired-comparisons.csv">Paired effects by gallery</a> · <a href="paired-by-photo.csv">Paired effects by source photo</a> · <a href="physical-manifest.json">Physical inputs</a> · <a href="paired-manifest.json">Matched inputs</a></p>
<h2 id="traces">How did the models identify drives with hidden text?</h2><p>In the earlier full-gallery experiment, both models correctly localized and identified the focal drive on 80/80 trials. Below is pass 1 for all four photos. The models saw the entire row and three reference sheets. These are their submitted visual explanations; a correct answer can also come from identifying neighboring drives by elimination.</p>
<div class="examples">{cards}</div></body></html>"""
    atomic(PUBLIC / "index.html", html)
    return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    PUBLIC.mkdir(exist_ok=True)
    link("physical-manifest.json", HERE / "manifest-cloud.json")
    link("paired-manifest.json", HERE / "paired/manifest-cloud.json")
    link("images", HERE / "paired/images")
    cards = examples()
    while True:
        if snapshot(cards) or not args.watch:
            break
        time.sleep(30)
