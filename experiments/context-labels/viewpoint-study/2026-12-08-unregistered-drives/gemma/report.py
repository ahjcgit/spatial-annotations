"""Score the new calls with the frozen study scorer, and publish atomic progress snapshots."""
import argparse
from collections import Counter
import csv
import io
import json
from html import escape
import sys
import time
import zipfile
from pathlib import Path

from run import ROOT, STUDY, PLAN, MODELS, ARMS, predictions
sys.path.insert(0,str(STUDY/"codex-replay"))
import score

OUT=STUDY/"results"
REFERENCE=score.ground_truth()
ALL_MODELS=[*MODELS,"gpt-6.2-astra","gpt-6.2-sol"]
LABELS=dict(zip(ALL_MODELS,["Gemma 3 4B","Gemma 3 12B","Astra 6.2","Sol 6.2"]))

def save(name,text):
    path=OUT/name
    temp=path.with_suffix(path.suffix+".new")
    temp.write_text(text)
    temp.replace(path)

def export(rows):
    buf=io.StringIO()
    writer=csv.DictWriter(buf,list(rows[0]),lineterminator="\n")
    writer.writeheader();writer.writerows(rows)
    return buf.getvalue()

def fraction(n,d):
    return f"{n}/{d}" if d else "n/a"

def invalid_coordinate_example(failures):
    for failure in failures:
        if failure['reason'] != "Box outside source image or degenerate":
            continue
        model,arm,case=(failure[k] for k in ("model","catalog","case"))
        path=ROOT/"events"/model.replace(":","-")/arm/(case+".json")
        content=json.loads(path.read_text())["reply"]["message"]["content"]
        for detection in json.loads(content)["detections"]:
            x1,y1,x2,y2=detection["box"]
            if not (0<=x1<x2<=480 and 0<=y1<y2<=640):
                return f' In {case} ({LABELS[model]}, {arm} catalog), the model returned {detection["box"]} in left, top, right, bottom order.'
    return ""

def table(cols,rows):
    head="".join(f'<th scope="col">{escape(x)}</th>' for x in cols)
    body=[]
    for row in rows:
        cells=[f'<th scope="row">{escape(str(row[0]))}</th>']
        cells.extend(f'<td>{escape(str(x))}</td>' for x in row[1:])
        body.append("<tr>"+"".join(cells)+"</tr>")
    return '<div class="scrolltable" tabindex="0"><table><thead><tr>'+head+'</tr></thead><tbody>'+"".join(body)+'</tbody></table></div>'

def collect():
    groups={}; decisions=[]; failures=[]
    for model in ALL_MODELS:
        for arm in ARMS:
            for c in PLAN:
                case=c['case']
                path=(ROOT/"events"/model.replace(":","-") if model in MODELS else STUDY/"codex-replay/events"/model)/arm/(case+".json")
                event=json.loads(path.read_text()) if path.is_file() else None
                if event:
                    assert [event[k] for k in ("model","catalog","case","source_sha256","prompt")]==[model,arm,case,c["sha256"],ARMS[arm]]
                    if model in MODELS and event["status"]=="ok":
                        assert predictions(event["reply"],c)==event["detections"]
                status=event["status"] if event else "pending"
                groups[model,arm,case]=status
                if model in MODELS and status not in ("pending", "ok"):
                    failures.append(dict(model=model,catalog=arm,case=case,split=c["split"],
                                         status=status,reason=event["error"]))
                for drive,legible,key,note,outcome,iou in score.decisions(c,REFERENCE[case],event):
                    decisions.append(dict(model=model,catalog=arm,case=case,split=c["split"],request_status=status,
                                          physical_drive=drive,capacity_legible=legible,predicted_key=key,note=note,outcome=outcome,iou=iou))
    return groups,decisions,failures

def nums(rows):
    valid=[r for r in rows if r['request_status']=='ok']
    new=[r for r in valid if r['physical_drive'] in ('W','H')]
    wd=[r for r in new if r['physical_drive']=='W']
    known=[r for r in valid if r['physical_drive'] in ('A','B','C','D')]
    return dict(wd=len(wd),backup_on_wd=sum(r['predicted_key']=='A' for r in wd),
                unfamiliar=len(new),false_note=sum(r['outcome']=='false_note' for r in new),
                unknown=sum(r['outcome']=='correct_unknown' for r in new),missed=sum(r['outcome']=='missed' for r in new),
                known=len(known),correct_note=sum(r['outcome']=='correct_note' for r in known),
                unmatched=sum(r['outcome']=='unmatched_prediction' for r in valid))

def pack():
    name=OUT/"gemma-evidence.zip";tmp=name.with_suffix(".new")
    with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as z:
        for file in sorted((ROOT/"events").rglob("*.json")):z.write(file,file.relative_to(ROOT))
        for fname in ("setup.json","run.py","report.py"):z.write(ROOT/fname,fname)
        for fname in ("gemma-decisions.csv","gemma-summary.csv","gemma-failures.csv"):
            if (OUT/fname).is_file():z.write(OUT/fname,fname)
        z.writestr("README.txt","Gemma 3 4B and 12B, local Ollama. The event source_sha256 fields identify the exact images in the frozen plan at ahjcgit/spatial-annotations commit 0930054393acf07ce2417901eb7d30552bb4d204. The events contain the literal prompts, unmodified model replies, times, and validation outcomes. setup.json records both model digests and decoding settings. Recreate each native /api/chat payload as shown in run.py. The CSV files include the corresponding earlier Astra and Sol scores for comparison.\n")
    tmp.replace(name)

def publish(groups, decisions, failures):
    local=[v for (m,a,c),v in groups.items() if m in MODELS]
    done=len(local)-local.count("pending"); valid=local.count("ok")
    final=done==len(local)
    totals=[]; paired_rows=[]; sections=[]
    local_pairs=0
    for split in ["planned","extra"]:
        rows=[]
        for m in ALL_MODELS:
            ids=[c['case'] for c in PLAN if c['split']==split]
            matched={c for c in ids if all(groups[m,a,c]=="ok" for a in ARMS)}
            wcounts=[]
            for a in ARMS:
                selected=[r for r in decisions if (r['model'],r['catalog'],r['split'])==(m,a,split)]
                n=nums(selected)
                req=Counter(groups[m,a,c] for c in ids)
                same=nums([r for r in selected if r['case'] in matched])
                wcounts.append(same)
                totals.append(dict(model=m,catalog=a,split=split,planned=len(ids),valid=req["ok"],pending=req["pending"],
                                   failed=len(ids)-req['ok']-req['pending'],**n,
                                   paired_valid_photos=len(matched),paired_W=same['wd'],paired_backup_on_W=same['backup_on_wd']))
                rows.append([LABELS[m], "Blue WD" if a=="original" else "Blue WD 1 TB",
                             fraction(req["ok"],len(ids)),fraction(n['backup_on_wd'],n['wd']),
                             fraction(n['unknown'],n['unfamiliar']),fraction(n['missed'],n['unfamiliar']),
                             fraction(n['correct_note'],n['known']),n['unmatched'] if req["ok"] else "n/a"])
            if split=="planned":
                l,r=wcounts
                if m in MODELS:
                    local_pairs+=l['wd']
                paired_rows.append([LABELS[m],fraction(l['backup_on_wd'],l['wd']),
                                    fraction(r['backup_on_wd'],r['wd'])])
        title="24 scheduled photos" if split=="planned" else "3 additional multi-drive photos"
        sections.append("<h3>"+title+"</h3>"+table(["Model","Catalog entry","Valid replies","False Backup on W","Correct unknown on H/W","Missed H/W","Correct enrolled note","Extra boxes"],rows))
    save("gemma-decisions.csv",export(decisions))
    save("gemma-summary.csv",export(totals))
    failure_details=""
    if failures:
        save("gemma-failures.csv",export(failures))
        reasons=Counter("Transport error" if f["status"]=="transport_failed" else f["reason"] for f in failures)
        labels={"Box outside source image or degenerate":"a box outside the photo or with invalid dimensions",
                "Incomplete model reply":"an incomplete reply"}
        detail="".join(f"<li>{n} with {escape(labels.get(reason,reason))}</li>" for reason,n in reasons.most_common())
        example=escape(invalid_coordinate_example(failures))
        failure_details=f'<p>One invalid box made the entire reply unscorable. Every box had to fit inside the 480 × 640 photo.</p><ul>{detail}</ul><p>{example.strip()}</p><p><a href="gemma-failures.csv">Failed requests and reasons (CSV)</a></p>'
    if final:pack()
    progress=[]
    for m in MODELS:
        stats=Counter(v for (model,a,c),v in groups.items() if model==m)
        drives=[r for r in decisions if r['model']==m and r['request_status']=='ok' and r['physical_drive']]
        located=sum(r['outcome']!='missed' for r in drives)
        finished=sum(stats.values())-stats["pending"]
        progress.append([LABELS[m],fraction(stats["ok"],finished),fraction(located,len(drives))])
    refresh="" if final else '<meta http-equiv="refresh" content="60">'
    evidence=' · <a href="gemma-evidence.zip">Raw Gemma replies (ZIP)</a>' if final else ""
    title="Could Gemma tell the two blue drives apart?"
    finding=("Neither Gemma model produced a usable pair of replies for the unfamiliar blue drive in the scheduled photos. "
             "The effect of adding “1 TB” could not be measured." if final and not local_pairs
             else "The paired counts below show how often the unfamiliar drive received the Backup label under each description.")
    status=(f"{valid} of {done} local replies could be scored." if final else
            f"Run in progress. {done} of {len(local)} requests have finished and {valid} can be scored. Updates every minute.")
    page=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh}<title>{title}</title>
<style>
:root{{font:100%/1.5 system-ui,sans-serif;color:var(--ink);background:var(--paper);color-scheme:dark;--ink:#e8eef3;--paper:#101923;--rule:#506372;--link:#9acfff;font-variant-numeric:tabular-nums}}
main{{max-width:72ch;padding:1.5rem clamp(1rem,4vw,3rem) 3rem;margin:auto}}h1,h2,h3{{line-height:1.2;text-wrap:balance}}h1{{font-size:clamp(1.6rem,4vw,2.15rem)}}h2{{font-size:1.3rem;margin:1.7rem 0 .45rem}}h3{{font-size:1rem}}
p{{margin:.55rem 0}}.scrolltable{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;margin:.35rem 0}}th,td{{text-align:right;padding:.42rem .3rem;border-bottom:1px solid var(--rule);vertical-align:bottom}}th:first-child{{text-align:left}}thead th{{font-size:.9rem}}a{{color:var(--link);text-underline-offset:.17em}}details{{margin:1rem 0}}summary{{cursor:pointer;font-weight:600}}:focus-visible{{outline:2px solid var(--link);outline-offset:2px}}
@media print{{:root{{color-scheme:light;--ink:#222;--paper:white;--rule:#aaa;--link:#105787}}}}
</style></head><body><main><h1>{title}</h1><p><strong>{finding}</strong></p>
<h2>What changed between runs?</h2><p>Each model saw the same 27 photos twice. The catalog described the drive carrying the Backup note as “Blue WD” in one run and “Blue WD 1 TB” in the other. A different blue WD held 250 GB and had no catalog entry. The model had to draw a box around it and label it “unknown.”</p>
<h2>How often did the unfamiliar drive get the Backup label?</h2>
<p>Each fraction counts false Backup labels on the same photos under both descriptions. The unfamiliar drive appeared eight times across the 24 scheduled photos. “n/a” means there were no scorable appearances in both conditions.</p>
{table(["Model","Blue WD","Blue WD 1 TB"],paired_rows)}
<h2>How many Gemma replies could be scored?</h2><p>{status} A drive counted as located when the predicted and annotated boxes overlapped by at least half the area covered by either box (intersection over union).</p>
{table(["Local model","Scorable / finished replies","Located / annotated drives in scorable replies"],progress)}
<details><summary>Why replies failed</summary>{failure_details or '<p>No failures recorded.</p>'}</details>
<details><summary>Detailed scores and run settings</summary><p>W is the unfamiliar blue WD and H is the unfamiliar white HGST. The tables count each drive appearance in a valid reply. An extra box matched no annotated drive. The three additional multi-drive photos are reported separately.</p>{''.join(sections)}
<p>Gemma ran locally through Ollama on an Intel i7-10700 CPU with Q4_K_M weights, temperature 0 and seed 42. The Astra and Sol scores use their saved replies to the same prompts and photos.</p></details>
<p><a href="index.html">Inspect the Astra and Sol photos</a> · <a href="gemma-summary.csv">Summary (CSV)</a> · <a href="gemma-decisions.csv">Per-drive scores (CSV)</a>{evidence}</p></main></body></html>'''
    save("gemma.html",page)
    return final

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--watch",action="store_true");args=parser.parse_args()
    signature=None
    while True:
        current=tuple(sorted((str(p),p.stat().st_mtime_ns) for p in (ROOT/"events").rglob("*.json")))
        if current!=signature:
            finished=publish(*collect())
            if finished:return
            signature=current
        if not args.watch:return
        time.sleep(8)

if __name__=="__main__":main()
