"""Generate a standalone dashboard from the December 8 study's scored replies."""
import base64
import csv
import hashlib
from html import escape

from report import OUT, LABELS, REFERENCE, table
from run import PLAN, STUDY

MODELS = ["gpt-6.2-astra", "gpt-6.2-sol", "gemma3:4b", "gemma3:12b"]
ARMS = ["original", "capacity"]


def read_scores(name):
    with (OUT / name).open() as source:
        return list(csv.DictReader(source))


def call_label(row):
    if row["request_status"] != "ok":
        return {"failed": "Unscorable", "transport_failed": "Request failed",
                "pending": "Pending"}[row["request_status"]]
    if row["outcome"] == "missed":
        return "Drive missed"
    if row["outcome"] == "correct_unknown":
        return "Unknown (correct)"
    return row["note"] + " (incorrect)"


def photo_detail(case, scores, target):
    case_id = case["case"]
    photo = (STUDY / case["image"]).read_bytes()
    if hashlib.sha256(photo).hexdigest() != case["sha256"]:
        raise ValueError(f"Photo differs from the scored input for {case_id}")
    image = base64.b64encode(photo).decode("ascii")
    left, top, right, bottom = target["box"]
    w, h = case["width"], case["height"]
    box = f"left:{100*left/w:.3f}%;top:{100*top/h:.3f}%;width:{100*(right-left)/w:.3f}%;height:{100*(bottom-top)/h:.3f}%"
    rows = [[LABELS[m], *(call_label(scores[m, a, case_id]) for a in ARMS)] for m in MODELS]
    return f'''<details><summary>Photo {escape(case_id)}</summary><div class="inspection">
    <figure><div class="photo"><img width="{w}" height="{h}" alt="Photo {escape(case_id)} with the unfamiliar blue drive outlined" src="data:image/jpeg;base64,{image}"><span aria-hidden="true" style="{box}"></span></div>
    <figcaption>The outline marks the operator’s annotation of the 250 GB WD.</figcaption></figure>
    {table(["Model", "Blue WD", "Blue WD 1 TB"], rows)}</div></details>'''


def build():
    summary = {(r["model"], r["catalog"], r["split"]): r for r in read_scores("gemma-summary.csv")}
    decisions = read_scores("gemma-decisions.csv")
    target_scores = {(r["model"], r["catalog"], r["case"]): r for r in decisions if r["physical_drive"] == "W"}
    sections = []
    photos = []
    for split, heading in [("planned", "Scheduled photos"), ("extra", "Additional multi-drive photos")]:
        cases = [c for c in PLAN if c["split"] == split]
        targets = [(c, r) for c in cases for r in REFERENCE[c["case"]] if r["truth"] == "W"]
        rows = []
        for model in MODELS:
            before, after = [summary[model, arm, split] for arm in ARMS]
            denom = int(before["paired_W"])
            assert denom == int(after["paired_W"])
            counts = [f"{r['paired_backup_on_W']} / {denom}" for r in (before, after)] if denom else ["No pairs", "No pairs"]
            rows.append([LABELS[model], *counts])
        sections.append(f'<section><h2>{heading}</h2><p>The unfamiliar drive appeared in {len(targets)} of {len(cases)} photos. Each fraction counts false Backup labels among appearances scorable under both descriptions.</p>{table(["Model","Blue WD","Blue WD 1 TB"],rows)}</section>')
        photos.append(f'<h3>{heading}</h3>' + ''.join(photo_detail(c, target_scores, r) for c,r in targets))

    coverage = []
    for model in MODELS[2:]:
        conditions = [r for (m, _, _), r in summary.items() if m == model]
        valid = sum(int(r["valid"]) for r in conditions)
        total = sum(int(r["planned"]) for r in conditions)
        drives = [r for r in decisions if r["model"] == model and r["request_status"] == "ok" and r["physical_drive"]]
        located = sum(r["outcome"] != "missed" for r in drives)
        coverage.append([LABELS[model], f"{valid} / {total}", f"{located} / {len(drives)}" if drives else "No valid replies"])
    title = 'Did adding “1 TB” prevent a false Backup label?'
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>
:root{{color-scheme:dark;background:#161819;color:#eceeee;font:1rem/1.48 system-ui,sans-serif;font-variant-numeric:tabular-nums}}
body{{max-width:75ch;margin:auto;padding:1rem clamp(.85rem,3vw,2rem) 3rem}}h1{{font-size:1.65rem;line-height:1.15}}h2{{font-size:1.2rem;margin:1.6rem 0 .3rem}}h3{{font-size:1rem}}p{{margin:.5rem 0}}table{{width:100%;border-collapse:collapse}}th,td{{padding:.45rem .15rem;text-align:right;border-bottom:1px solid #515659}}th:first-child{{text-align:left}}thead th{{font-weight:550}}.scrolltable{{overflow-x:auto}}summary{{cursor:pointer;padding:.4rem 0}}a{{color:#a6dbff}}:focus-visible{{outline:2px solid #a6dbff;outline-offset:2px}}
.inspection{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:1rem;align-items:start;margin:.6rem 0}}figure{{margin:0}}.photo{{position:relative}}img{{width:100%;height:auto;display:block}}.photo span{{position:absolute;box-sizing:border-box;border:3px dashed #ffeb72;outline:1px solid black}}figcaption{{font-size:.85rem}}@media(max-width:540px){{.inspection{{grid-template-columns:1fr}}figure{{max-width:15rem}}}}
</style></head><body><main><h1>{title}</h1>
<p><strong>On the scheduled photos, Astra and Sol each went from 7 false labels in 8 appearances to 0 in 8. Neither Gemma model had a scorable pair.</strong></p>
<p>Each model saw the same 27 photos twice. Only the catalog description changed, from “Blue WD” to “Blue WD 1 TB.” Backup belonged to that 1 TB drive. A similar-looking 250 GB drive was absent from the catalog. A correct reply drew a box around it and labeled it “unknown.”</p>
{''.join(sections)}
<section><h2>Why Gemma has no paired result</h2>
{table(["Model","Scorable replies","Drives located in those replies"], coverage)}
<p>Of the 108 local replies, 104 contained an invalid box and one hit the output limit. The remaining three missed all six annotated drive appearances. A failed reply leaves the label outcome unknown.</p></section>
<section><h2>Check an individual photo</h2><p>Open a photo to see the unfamiliar drive and both calls from each model.</p>{''.join(photos)}</section>
<footer><h2>Evidence</h2><p><a href="vlm-all-runs.csv" download>All VLM runs and parameters (CSV)</a> · <a href="vlm-observations.csv" download>All VLM observations (CSV)</a> · <a href="vlm-csv-guide.txt">CSV guide</a></p><p><a href="gemma-summary.csv">Summary CSV</a> · <a href="gemma-decisions.csv">Per-drive decisions</a> · <a href="gemma-failures.csv">Failed requests</a> · <a href="gemma.html">Previous Gemma report</a></p></footer>
</main></body></html>'''
    output = OUT / "drive-comparison.html"
    temp = output.with_suffix(".tmp")
    temp.write_text(page)
    temp.replace(output)


if __name__ == "__main__":
    build()
