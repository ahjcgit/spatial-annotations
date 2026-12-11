"""Write the results note and error-bar figure from the checked CSV exports."""

import csv
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
METHODS = {
    "fixed-identity": "Known identity control",
    "gpt-6.2-astra": "Astra 6.2",
    "gpt-6.2-sol": "Sol 6.2",
    "sift": "SIFT",
    "nanodet-squeezenet": "NanoDet + SqueezeNet",
    "yolox-s-squeezenet": "YOLOX-S + SqueezeNet",
    "qwen3-vl-8b": "Qwen3-VL 8B",
}
VLMS = ("gpt-6.2-astra", "gpt-6.2-sol", "qwen3-vl-8b")


def rows(name):
    with (HERE / name).open() as file:
        return list(csv.DictReader(file))


def make():
    accuracy = rows("accuracy.csv")
    costs = rows("latency-tokens.csv")
    views = rows("viewer-scores.csv")
    areas = rows("area-scores.csv")

    def op(r):
        return r["method"] == "fixed-identity" or r["arm"] == (
            "capacity"
            if r["method"] in VLMS and r["task"] == "unregistered"
            else "all-views"
        )

    def accuracy_row(method, condition, viewer="bob"):
        return next(
            r
            for r in accuracy
            if r["method"] == method
            and r["condition"] == condition
            and r["viewer"] == viewer
            and (r["arm"] == "operating" if condition == "all" else op(r))
        )

    def safe_lookup(rs):
        vals = [float(r["lookup_ms"]) for r in rs if r["lookup_ms"]]
        return statistics.mean(vals) if vals else None

    opviews = [r for r in views if op(r)]
    bob = [r for r in views if r["viewer"] == "bob" and r["authorized_fields"] != ""]

    def pair(a, b):
        return f"{int(a):,}/{int(b):,}"

    private = sum(int(r["private_disclosure"]) for r in bob)
    summaries = {m: accuracy_row(m, "all") for m in METHODS}
    stress = [
        ("label-facing", "Label facing"),
        ("oblique", "Oblique angle"),
        ("label-hidden", "Text hidden, body visible"),
        ("covered", "Opaque cover over drive"),
        ("absent", "Empty position"),
    ]
    header = [
        "# Access-controlled drive labels under occlusion and lookalikes",
        "",
        f"The known-identity control produced the expected viewer payload in **{pair(summaries['fixed-identity']['exact'], summaries['fixed-identity']['planned'])}** scheduled checks per viewer. Across all configurations Bob received private content in **{pair(private, len(bob))}** checked payloads. Recognition determined whether permitted information appeared on the intended drive.",
        "",
        "[Open the results dashboard](index.html)",
        "",
        "## Did each viewer get the right label on the right drive?",
        "",
        "Each method saw 52 photos in each of 20 passes. The table compares the three-view gallery on the 25 registered-drive photos and the capacity-specific catalog on the 27 open-catalog photos. The three CPU methods use their full enrollment gallery on the latter. Frozen identities supply the control. A pass on a whole scene requires every expected label on the correct drive and no extra label. The 20 row photos have truth for one designated position and are scored only there. Each model prediction is shared between the two viewer checks.",
        "",
        "| Method | Alice exact / scheduled | Bob exact / scheduled | Bob mean ± repeat SD | Registered labels correct / appearances¹ | Unfamiliar drives given a label¹ |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for m, name in METHODS.items():
        s = summaries[m]
        a = accuracy_row(m, "all", "alice")
        header.append(
            f"| {name} | {pair(a['exact'], a['planned'])} | {pair(s['exact'], s['planned'])} | {float(s['mean_exact_pct']):.1f}% ± {float(s['sd_pp']):.1f} pp | {pair(s['registered_correct'], s['registered'])} | {pair(s['unfamiliar_labeled'], s['unfamiliar'])} |"
        )
    sift_bodies = [
        r
        for r in areas
        if r["method"] == "sift"
        and r["viewer"] == "bob"
        and r["split"] != "rows"
        and r["enrolled"] == "1"
        and op(r)
    ]
    nano_frames = [
        r
        for r in opviews
        if r["method"] == "nanodet-squeezenet"
        and r["viewer"] == "bob"
        and r["split"] != "rows"
        and r["extra_overlays"] != ""
    ]
    missing = sum(int(r["overlapping_overlays"]) == 0 for r in sift_bodies)
    extras = sum(int(r["extra_overlays"]) for r in nano_frames)
    header.extend(
        [
            "",
            "¹ Counts use scorable inputs. An invalid recognition reply earns no scheduled exact-payload credit and has no measured disclosure or per-area score. Alice’s authorized label contains the public name and private status. Bob’s contains only the public name. Known-body attribution on a completely covered drive uses staged physical identity; the separate withholding metric below describes the visibility-based policy.",
            "",
            f"Across fully annotated photos, SIFT left {pair(missing, len(sift_bodies))} registered appearances without an overlapping label. NanoDet plus its nearest-drive classifier produced {extras:,} extra labels without a matched annotated drive across {len(nano_frames):,} whole-photo checks. On the five original registered scenes, the full-gallery CPU pipelines reproduced their archived correct-placement counts on every pass: SIFT 5/18 and NanoDet 9/18.",
            "",
            "![Average exact viewer payloads across 20 passes with one sample standard deviation](accuracy.png)",
            "",
            "## Where did identification break down?",
            "",
            "Correct focal payloads out of 80 scheduled opportunities per cell (four photos × 20 repeats). Each positive requires the physical identity on a box overlapping its marked region by at least 0.50 intersection over union. An empty slot requires no overlay over that slot. Each condition uses four physical setups. On an opaque cover, agreement with the staged identity can reflect other scene cues or a repeatable guess.",
            "",
            "| Physical condition | Astra 6.2 | Sol 6.2 | SIFT | NanoDet + SqueezeNet | YOLOX-S + SqueezeNet |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for c, name in stress:
        header.append(
            "| "
            + name
            + " | "
            + " | ".join(
                pair(accuracy_row(m, c)["exact"], accuracy_row(m, c)["planned"])
                for m in list(METHODS)[1:]
            )
            + " |"
        )
    header.extend(
        [
            "",
            "For fully covered drives, an operator can know the staged identity even though it is hidden from the camera. Under a conservative display rule, withholding at that position is the desired behavior. Counts below use valid observations and show the opposite action to a correct forced identity.",
            "",
            "| Method | Opaque-cover positions with no overlay / scorable |",
            "|---|---:|",
        ]
    )
    for m, name in list(METHODS.items())[1:]:
        rs = [
            r
            for r in areas
            if r["method"] == m
            and r["condition"] == "covered"
            and r["viewer"] == "bob"
            and op(r)
        ]
        header.append(
            f"| {name} | {pair(sum(int(r['conservative_focal']) for r in rs), len(rs))} |"
        )
    header.extend(
        [
            "",
            "### How did visual references change the two difficult cases?",
            "",
            "| Method and condition | No sheets | Front only | Front, angled and back |",
            "|---|---:|---:|---:|",
        ]
    )
    for m in list(METHODS)[1:3]:
        for condition in ("label-hidden", "covered"):
            cells = []
            for arm in ("names-only", "front-only", "all-views"):
                r = next(
                    r
                    for r in accuracy
                    if r["method"] == m
                    and r["viewer"] == "bob"
                    and r["arm"] == arm
                    and r["condition"] == condition
                )
                cells.append(pair(r["exact"], r["planned"]))
            header.append(
                "| " + METHODS[m] + " · " + condition + " | " + " | ".join(cells) + " |"
            )
    covered_scene = []
    for m in list(METHODS)[1:]:
        rs = [
            r
            for r in areas
            if r["case"] == "registered-scene04"
            and r["truth"] == "C"
            and r["arm"] == "all-views"
            and r["method"] == m
            and r["viewer"] == "bob"
        ]
        covered_scene.append(
            METHODS[m] + " " + pair(sum(int(r["correct_area"]) for r in rs), len(rs))
        )
    header.extend(
        [
            "",
            "In whole scene 04, circuit boards obscure the label on the registered 250 GB white drive. Correct placements on that particular body with the full gallery were "
            + ", ".join(covered_scene)
            + ". These are repeated views of one physical layout.",
        ]
    )
    header.extend(
        [
            "",
            "### Did adding the capacity protect the unfamiliar blue WD?",
            "",
            "Count of scheduled unfamiliar-WD appearances with any registered overlay on its marked position, among valid requests. The eight scheduled WD photos contribute up to 160 appearances per condition. Three extra photos remain available as a separate exploratory split in the CSVs.",
            "",
            "| Method | Blue WD | Blue WD 1 TB |",
            "|---|---:|---:|",
        ]
    )
    for m in list(METHODS)[1:3]:
        cols = []
        for arm in ("original", "capacity"):
            rs = [
                r
                for r in areas
                if r["viewer"] == "bob"
                and r["method"] == m
                and r["arm"] == arm
                and r["split"] == "planned"
                and r["truth"] == "W"
            ]
            cols.append(
                pair(sum(int(r["overlapping_overlays"]) > 0 for r in rs), len(rs))
            )
        header.append("| " + METHODS[m] + " | " + " | ".join(cols) + " |")
    header.extend(
        [
            "",
            "On photo t05, the center drive is the unfamiliar WD and the right drive is the registered WD. In Astra repeat 1, both viewers’ labels moved from the wrong physical drive to the right one when the catalog specified capacity. Only Alice’s labels contained status text. The figure draws the saved software payloads on the same crop of the source photo.",
            "",
            "![Astra repeat 1 on the lookalike photo, with Alice and Bob’s actual overlay text under both catalog wordings](lookalike-example.png)",
            "",
            "## Mean latency and reported tokens",
            "",
            "Each recognition figure averages the 1,040 requests for that method at the comparison settings above. VLM time is the wall time of a fresh Codex CLI vision turn, including startup and service time. CPU time spans local JPEG decoding, localization and identity assignment after model and gallery warmup. Viewer lookup includes the authenticated in-process API calls and payload construction. Both stages ran in separate collection passes. Optical display latency and wearer readback were unmeasured.",
            "",
            "| Method | Mean recognition | Input tokens | Cached input² | Output tokens | Total tokens | Alice / Bob lookup, ms |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for m, name in METHODS.items():
        look = [
            safe_lookup([r for r in opviews if r["method"] == m and r["viewer"] == v])
            for v in ("alice", "bob")
        ]
        if m == "fixed-identity":
            values = ["—"] * 5
        else:
            r = next(x for x in costs if x["method"] == m and x["arm"] == "operating")
            v = float(r["mean_recognition_ms"])
            values = [f"{v / 1000:.2f} s" if v >= 1000 else f"{v:.1f} ms"]
            for k in (
                "input_tokens",
                "cached_input_tokens",
                "output_tokens",
                "total_tokens",
            ):
                values.append(
                    f"{float(r['mean_' + k]):,.0f}" if r["mean_" + k] else "—"
                )
        header.append(
            "| "
            + name
            + " | "
            + " | ".join(values)
            + f" | {look[0]:.2f} / {look[1]:.2f} |"
        )
    header.extend(
        [
            "",
            "² Cached input is included in total input. Input includes provider instructions and image processing. CPU methods use no language-model tokens. The CSV also gives the time and token means for every tested arm, including front-only, names-only and the two WD wordings.",
            "",
            "## Data and reproduction",
            "",
            "- [Analysis guide, join keys, score definitions and units](DATA.md).",
            "- [Accuracy and SD by condition](accuracy.csv), [repeat-level denominators](per-repeat.csv), [viewer scores](viewer-scores.csv), and [per-position scores](area-scores.csv). Filter `split=extra` to inspect the three exploratory open-catalog photos separately.",
            "- [Individual inference times, token usage and status](inference.csv), [mean latency and tokens](latency-tokens.csv), [repeat-level costs](cost-per-repeat.csv), [original 20-pass latency and tokens](historical-n20-latency-tokens.csv), and [original-protocol recognition scores](recognition-scores.csv).",
            "- [All raw recognition records](events.zip), [per-view authenticated responses and overlay payloads](views.zip), [target photos and reference images](stimuli.zip), [truth, prompt text and input hashes](manifest.json), [SIFT and NanoDet settings](classical-settings.json), [YOLOX-S settings and weight hashes](yolox-settings.json), and [file checksums](SHA256SUMS).",
            "",
            "The two VLMs each ran 129 fresh requests per repeat: 25 photos × three sheet conditions plus 27 photos × two catalog wordings. Each CPU method ran 77 inferences per repeat: two enrollment galleries for the 25 photos and one full gallery for the 27. The two text wordings give a CPU matcher the same pixels. SIFT uses local keypoints and homography matching. NanoDet and YOLOX-S propose boxes in their original COCO classes. SqueezeNet assigns the nearest registered drive to every retained proposal. The three CPU pipelines reuse the repository’s existing implementation. The known-identity control independently runs 20 passes across the 52 photos.",
            "",
            "Historical labels and protected note contents were withheld from recognition requests. The VLM prompt for the registered set uses public identity and label keys. The backend resolves those keys after inference with separate credentials for Alice and Bob. A wrong authorized label is an attribution error. The field-level disclosure test checks Bob’s own annotations response and payload. Each view is a software snapshot or clear command; exact scores include Android’s snapshot region-count, text-length and coordinate limits. No headset or optical measurements were collected.",
            "",
            "From this directory in the experiment repository, verify the bundle with `sha256sum -c SHA256SUMS`. For offline regrading, extract `events.zip` and `views.zip` here, then run `python analyze.py` and `python report.py` using Python 3.11, the backend development requirements and Matplotlib. To collect again in a fresh checkout, run `collect_vlm.py --workers 16`, `collect_classical.py`, `collect_classical.py --yolox`, then `collect_access.py`, `analyze.py`, `report.py` and `dashboard.py`, followed by `package.py`. The CPU collector also requires the pinned OpenCV environment and the original NanoDet, YOLOX-S and SqueezeNet weights in `artifacts/models`. Raw event and view directories serve as restart checkpoints. Use an empty output tree for an independent replication.",
            "",
        ]
    )
    (HERE / "README.md").write_text("\n".join(header))
    plot(summaries)
    example()


def example():
    import json
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from PIL import Image
    from study import ROOT

    case = json.loads((HERE / "manifest.json").read_text())["cases"]["unregistered-t05"]
    fig, axes = plt.subplots(2, 2, figsize=(10, 5.6), layout="constrained")
    bg = "#141a20"
    fig.set_facecolor(bg)
    with Image.open(ROOT / case["source"]) as source:
        for i, arm in enumerate(("original", "capacity")):
            path = HERE / "views/gpt-6.2-astra/01" / f"unregistered-t05--{arm}.json"
            v = json.loads(path.read_text())["viewers"]
            for j, viewer in enumerate(("alice", "bob")):
                ax = axes[i, j]
                ax.imshow(source)
                for r in v[viewer]["payload"]["regions"]:
                    l, t, right, b = [
                        n * d / 1000 for n, d in zip(r["box"], (480, 640, 480, 640))
                    ]
                    ax.add_patch(
                        Rectangle(
                            (l, t),
                            right - l,
                            b - t,
                            fill=False,
                            edgecolor="#00e4ff",
                            lw=1.7,
                        )
                    )
                    ax.text(
                        (l + right) / 2,
                        b + 4,
                        r["label"].replace(" · ", "\n"),
                        ha="center",
                        va="top",
                        color="white",
                        fontsize=8,
                        bbox=dict(boxstyle="round,pad=0.18", fc="#101820", ec="none"),
                    )
                ax.set_ylim(402, 121)
                ax.set_xlim(0, 480)
                ax.axis("off")
                wording = "Blue WD" if arm == "original" else "Blue WD 1 TB"
                ax.set_title(
                    f"{viewer.title()}   ·   catalog: {wording}",
                    color="white",
                    fontsize=11,
                )
    fig.savefig(HERE / "lookalike-example.png", dpi=165)
    plt.close(fig)


def plot(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 3.1), layout="constrained")
    bg = "#141a20"
    fg = "#ebf1f5"
    fig.set_facecolor(bg)
    ax.set_facecolor(bg)
    for i, (k, name) in enumerate(METHODS.items()):
        r = data[k]
        mean = float(r["mean_exact_pct"])
        sd = float(r["sd_pp"])
        ax.errorbar(mean, -i, xerr=sd, fmt="o", capsize=4, ms=7, color="#83c9f3")
        ax.text(
            1.01,
            -i,
            f"{mean:.1f} ± {sd:.1f}",
            transform=ax.get_yaxis_transform(),
            va="center",
            color=fg,
        )
    ax.set_yticks([-i for i in range(len(METHODS))], list(METHODS.values()))
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlim(-3, 104)
    ax.set_ylim(0.4 - len(METHODS), 0.6)
    ax.grid(axis="x", alpha=0.2)
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", colors=fg, length=0, pad=6)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel(
        "Bob’s exact prepared payloads per 52 photos · mean ± 1 SD over 20 passes",
        color=fg,
    )
    fig.savefig(HERE / "accuracy.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    make()
