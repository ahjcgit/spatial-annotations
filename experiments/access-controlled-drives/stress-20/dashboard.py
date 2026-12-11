"""Build a standalone, offline-capable dashboard from the scored CSVs."""

from html import escape
from pathlib import Path

from report import METHODS, rows

HERE = Path(__file__).resolve().parent
NAMES = dict(
    METHODS,
    **{
        "fixed-identity": "Known identity",
        "nanodet-squeezenet": "NanoDet",
        "yolox-s-squeezenet": "YOLOX-S",
    },
)
CONDITIONS = {
    "all": "All 52 photos",
    "label-facing": "Printed label facing camera",
    "oblique": "Drive seen at an angle",
    "label-hidden": "Text hidden, body visible",
    "covered": "Whole drive under an opaque cover",
    "absent": "Empty marked position",
    "whole-scene": "Five registered-drive scenes",
    "planned": "24 open-catalog photos",
    "extra": "Three exploratory photos",
}


def gallery(row):
    if row["method"] == "fixed-identity":
        return "oracle"
    if row["task"] == "unregistered" and row["method"].startswith("gpt-"):
        return "capacity"
    return "all-views"


def count(n, d):
    return f"{int(n):,}/{int(d):,}"


def main():
    accuracy = rows("accuracy.csv")
    costs = rows("latency-tokens.csv")
    viewers = rows("viewer-scores.csv")
    positions = rows("area-scores.csv")
    sections = []
    for condition, label in CONDITIONS.items():
        selected = [
            r
            for r in accuracy
            if r["viewer"] == "bob"
            and r["condition"] == condition
            and r["arm"] == ("operating" if condition == "all" else gallery(r))
        ]
        assert {r["method"] for r in selected} == set(METHODS) and len(selected) == len(
            METHODS
        )
        table = []
        for r in sorted(selected, key=lambda r: -float(r["mean_exact_pct"])):
            pct, sd = float(r["mean_exact_pct"]), float(r["sd_pp"])
            table.append(
                f'<tr><th scope="row">{NAMES[r["method"]]}</th><td>{count(r["exact"], r["planned"])}</td>'
                f'<td><span>{pct:.1f}% ± {sd:.1f}</span><span class="track" aria-hidden="true">'
                f'<i style="width:{pct:.4f}%"></i></span></td></tr>'
            )
        sections.append(
            f'<section class="scores" id="scope-{condition}"><h3>{label}</h3>'
            "<table><thead><tr><th>Method</th><th>Correct / trials</th><th>Mean ± SD (pp)</th></tr></thead>"
            "<tbody>" + "".join(table) + "</tbody></table></section>"
        )
    cost_rows = []
    for m, name in NAMES.items():
        if m == "fixed-identity":
            continue
        c = next(r for r in costs if r["method"] == m and r["arm"] == "operating")
        ms = float(c["mean_recognition_ms"])
        tokens = (
            f"{float(c['mean_total_tokens']):,.0f}" if c["mean_total_tokens"] else "—"
        )
        latency = f"{ms / 1000:.2f} s" if ms >= 1000 else f"{ms:.1f} ms"
        cost_rows.append(
            f'<tr><th scope="row">{name}</th><td>{latency}</td><td>{tokens}</td></tr>'
        )
    bob = [v for v in viewers if v["viewer"] == "bob" and v["private_disclosure"] != ""]
    known = next(
        r
        for r in accuracy
        if r["method"] == "fixed-identity"
        and r["viewer"] == "alice"
        and r["arm"] == "operating"
    )

    def operating(method):
        return next(
            r
            for r in accuracy
            if r["method"] == method
            and r["viewer"] == "bob"
            and r["arm"] == "operating"
        )

    compare = []
    for m in ("nanodet-squeezenet", "yolox-s-squeezenet"):
        r = operating(m)
        cover = [
            v
            for v in positions
            if v["method"] == m
            and v["viewer"] == "bob"
            and v["condition"] == "covered"
            and v["arm"] == "all-views"
        ]
        compare.append(
            f'<tr><th scope="row">{NAMES[m]}</th><td>{count(r["registered_correct"], r["registered"])}</td>'
            f"<td>{count(r['unfamiliar_labeled'], r['unfamiliar'])}</td>"
            f"<td>{count(sum(int(v['conservative_focal']) for v in cover), len(cover))}</td></tr>"
        )

    catalog_rows = []
    for m in ("gpt-6.2-astra", "gpt-6.2-sol"):
        counts = []
        for arm in ("original", "capacity"):
            wd = [
                r
                for r in positions
                if r["method"] == m
                and r["viewer"] == "bob"
                and r["split"] == "planned"
                and r["truth"] == "W"
                and r["arm"] == arm
            ]
            counts.append(
                count(sum(int(r["overlapping_overlays"]) > 0 for r in wd), len(wd))
            )
        catalog_rows.append(
            f'<tr><th scope="row">{NAMES[m]}</th><td>{counts[0]}</td><td>{counts[1]}</td></tr>'
        )
    y, n = operating("yolox-s-squeezenet"), operating("nanodet-squeezenet")
    tokens = {
        "SCOPES": "".join(
            f'<option value="{k}">{escape(v)}</option>' for k, v in CONDITIONS.items()
        ),
        "CATALOG": "".join(catalog_rows),
        "SCORES": "".join(sections),
        "COST": "".join(cost_rows),
        "DETECTORS": "".join(compare),
        "CONTROL": count(known["exact"], known["planned"]),
        "PRIVATE": count(sum(int(r["private_disclosure"]) for r in bob), len(bob)),
        "YOLOX": count(y["exact"], y["planned"]),
        "NANO": count(n["exact"], n["planned"]),
    }
    html = (HERE / "dashboard-template.html").read_text()
    for k, v in tokens.items():
        html = html.replace("{{" + k + "}}", v)
    assert "{{" not in html
    (HERE / "index.html").write_text(html)


if __name__ == "__main__":
    main()
