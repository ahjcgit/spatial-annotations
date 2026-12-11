"""Regrade raw replies, then summarize paired photos within each complete repeat."""
import argparse
import csv
import json
import statistics
from collections import defaultdict

from collect import HERE, MODELS, REPEATS, load_protocol, path_for, protocol, score

TASKS = {"sheets": ("names-only", "all-views"), "capacity": ("original", "capacity")}
METRICS = {"sheets": ("correct_id_and_note", "located"),
           "capacity": ("correct_unknown", "false_backup", "missed_wd", "exclusive_backup")}
LABELS = {"gpt-6.2-astra": "Astra 6.2", "gpt-6.2-sol": "Sol 6.2"}


def write_csv(filename, rows, output=HERE):
    with (output / filename).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_scores(numbers):
    inputs, truth = load_protocol()
    seen = set()
    rows = []
    for number in numbers:
        for model in MODELS:
            for (task, case, arm), (prompt, images) in inputs.items():
                path = path_for(number, model, task, case, arm)
                event = json.loads(path.read_text())
                assert [event[k] for k in ("repeat", "model", "task", "case", "arm")] == [number, model, task, case, arm]
                assert event["prompt"] == prompt and event["reasoning_effort"] == "low"
                assert event["image_sha256"] == [protocol.digest(img) for img in images]
                assert event["cli_exit_code"] == 0 and event["provider_request_id"] not in seen
                seen.add(event["provider_request_id"])
                row = dict(repeat=number, model=model, task=task, case=case, arm=arm, status=event["status"],
                           error=event.get("error"), target_units=len(truth[case]["refs"]) if task=="sheets" else 1,
                           correct_id_and_note=None, located=None, correct_unknown=None, false_backup=None,
                           missed_wd=None, both_blue_drives=task=="capacity" and any(
                               d["truth"]=="A" for d in protocol.report.REFERENCE[case]),
                           exclusive_backup=None, wd_outcome=None, wd_predicted_key=None, source=str(path.relative_to(HERE)))
                try:
                    result = score(event, truth)
                except (ValueError, KeyError, TypeError) as exc:
                    assert event["status"] == "invalid" and str(exc) == event["error"]
                else:
                    assert event["status"] == "ok"
                    assert all(event[k] == json.loads(json.dumps(v)) for k,v in result.items())
                    if task == "sheets":
                        row.update(correct_id_and_note=result["scores"]["correct_id_and_note"],
                                   located=result["scores"]["matched"])
                    else:
                        wd, = [d for d in result["decisions"] if d[0] == "W"]
                        if row["both_blue_drives"]:
                            assigned = [d for d in result["decisions"] if d[2]=="A"]
                            row["exclusive_backup"] = int(len(assigned)==1 and assigned[0][0]=="A")
                        row.update(correct_unknown=int(wd[4]=="correct_unknown"),
                                   false_backup=int(wd[4]=="false_note" and wd[2]=="A"),
                                   missed_wd=int(wd[4]=="missed"), wd_outcome=wd[4], wd_predicted_key=wd[2])
                rows.append(row)
    return rows


def roll_up(rows):
    groups = defaultdict(dict)
    for row in rows:
        groups[row["repeat"], row["model"], row["task"]][row["case"], row["arm"]] = row
    rates = []
    for (number, model, task), by_case in sorted(groups.items()):
        arms = TASKS[task]
        cases = sorted({case for case, _ in by_case})
        for metric in METRICS[task]:
            eligible = [c for c in cases if metric!="exclusive_backup" or by_case[c,arms[0]]["both_blue_drives"]]
            paired = [c for c in eligible if all(by_case[c,a]["status"] == "ok" for a in arms)]
            arm_rows = []
            for arm in arms:
                num = sum(by_case[c,arm][metric] for c in paired)
                den = sum(by_case[c,arm]["target_units"] for c in paired)
                arm_rows.append(dict(repeat=number, model=model, task=task, metric=metric, condition=arm,
                    valid_calls=sum(by_case[c,arm]["status"]=="ok" for c in eligible), planned_calls=len(eligible),
                    paired_photos=len(paired), numerator=num, denominator=den,
                    planned_units=sum(by_case[c,arm]["target_units"] for c in eligible),
                    percent=100*num/den if den else None))
            rates.extend(arm_rows)
            a,b = arm_rows
            rates.append({**b, "condition":"paired_change", "valid_calls":None, "planned_calls":None,
                          "numerator":b["numerator"]-a["numerator"],
                          "percent":b["percent"]-a["percent"] if b["denominator"] else None})
    return rates


def summarize(rates):
    groups = defaultdict(list)
    for r in rates:
        groups[r["model"],r["task"],r["metric"],r["condition"]].append(r)
    out = []
    for (model,task,metric,condition), items in groups.items():
        xs = [r["percent"] for r in items if r["percent"] is not None]
        sd = statistics.stdev(xs) if len(xs)>1 else None
        out.append(dict(model=model,task=task,metric=metric,condition=condition,scorable_repeats=len(xs),
                        mean_pct=statistics.mean(xs) if xs else None,sd_pp=sd,
                        se_pp=sd/len(xs)**0.5 if sd is not None else None,
                        numerator=sum(r["numerator"] for r in items),denominator=sum(r["denominator"] for r in items),
                        planned_units=sum(r["planned_units"] for r in items)))
    return out


def plot(rates, summary, output=HERE):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    bg,fg,muted = "#13191f", "#f3f5f6", "#bbc6ce"
    plt.rcParams.update({"font.size":11,"text.color":fg,"axes.labelcolor":muted,"xtick.color":muted,
                         "ytick.color":fg,"figure.facecolor":bg,"axes.facecolor":bg,"svg.fonttype":"none"})
    panels = [
        ("sheets","correct_id_and_note","Correct note on the right registered drive",["No sheets","Three sheets"]),
        ("capacity","correct_unknown","Unfamiliar WD correctly marked unknown",["Blue WD","Blue WD 1 TB"]),
        ("capacity","false_backup","Unfamiliar WD incorrectly given the Backup note",["Blue WD","Blue WD 1 TB"]),
    ]
    for task,metric,title,labels in panels:
        fig,ax=plt.subplots(figsize=(8.1,3.2),layout="constrained")
        ticks=[]
        for model_idx,model in enumerate(MODELS):
            for idx,arm in enumerate(TASKS[task]):
                y=3-model_idx*2.25-idx
                ticks.append((y,f"{LABELS[model]}   ·   {labels[idx]}"))
                color=("#8fc9fb","#f2ba77")[idx]
                points=[r["percent"] for r in rates if (r["model"],r["metric"],r["condition"])==(model,metric,arm)
                        and r["percent"] is not None]
                offsets=defaultdict(int)
                for x in sorted(points):
                    step=offsets[x]
                    ax.plot(x,y+(step-(points.count(x)-1)/2)*0.026,marker=".",color=color,alpha=.52,ms=4)
                    offsets[x]+=1
                s=next(s for s in summary if (s["model"],s["metric"],s["condition"])==(model,metric,arm))
                if points:
                    ax.errorbar(s["mean_pct"],y,xerr=s["sd_pp"],color=color,fmt="D",ms=6,lw=2,capsize=5)
                    spread = f" ± {s['sd_pp']:.1f}" if s["sd_pp"] is not None else ""
                    ax.text(1.01,y,f"{s['mean_pct']:.1f}{spread}",transform=ax.get_yaxis_transform(),
                            ha="left",va="center",color=fg,fontsize=10)
        ax.set_yticks([v for v,_ in ticks],labels=[v for _,v in ticks])
        ax.set_ylim(-.8,3.7)
        ax.set_xlim(-12,112)
        ax.set_xticks([0,25,50,75,100],labels=["0%","25%","50%","75%","100%"])
        ax.grid(axis="x",alpha=.17)
        for spine in ax.spines.values(): spine.set_visible(False)
        ax.tick_params(length=0,pad=7)
        ax.set_axisbelow(True)
        fig.suptitle(title,fontsize=15,weight="bold")
        ax.set_xlabel("Dots show individual repeats     ◆ Mean (%) ± 1 sample SD (pp)",labelpad=12)
        fig.savefig(output/(metric+".png"),dpi=180)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, choices=(15,20), default=15)
    through = parser.parse_args().through
    output = HERE if through==15 else HERE/"n20"
    output.mkdir(exist_ok=True)
    rows=read_scores(range(1,through+1))
    if through != 15:
        for row in rows:
            row["source"] = "../"+row["source"]
    rates=roll_up(rows)
    summary=summarize(rates)
    write_csv("scores.csv",rows,output)
    write_csv("per-repeat.csv",rates,output)
    write_csv("summary.csv",summary,output)
    plot(rates,summary,output)

if __name__ == "__main__":
    main()
