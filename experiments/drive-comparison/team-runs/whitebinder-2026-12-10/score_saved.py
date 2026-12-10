"""Validate the saved requests and recompute case scores offline without contacting Ollama."""
import csv
import json
import zipfile
from pathlib import Path

from repeat import KIT, MODELS, grade, inputs, jobs, digest, report, output_folder


def main():
    output=output_folder()
    rows=[]
    with zipfile.ZipFile(KIT) as z:
        kit=zipfile.Path(z)/'plan'
        plan=json.loads((kit/'plan.json').read_text())
        truth=json.loads((kit/'truth.json').read_text())
        for model in MODELS:
            runtime=json.loads((output/(model.replace(':','-')+'-runtime.json')).read_text())
            for task,case,arm in jobs(plan):
                path=Path('events')/model.replace(':','-')/task/arm/(case+'.json')
                e=json.loads((output/path).read_text())
                prompt,images,ctx=inputs(task,case,arm,kit,plan)
                assert (e['task'],e['case'],e['arm'],e['model'],e['digest'])==(task,case,arm,model,runtime['tag']['digest'])
                assert e['prompt']==prompt and e['image_sha256']==[digest(img) for img in images]
                assert e['options']==dict(temperature=0,seed=42,num_predict=1536,num_ctx=ctx)
                if 'reply' in e:
                    assert e['reply']['model']==model
                    try:
                        scored=grade(e,truth)
                    except (KeyError,ValueError,TypeError) as exc:
                        assert e['status']=='invalid' and str(exc)==e['error']
                    else:
                        assert e['status']=='ok'
                        for k,v in scored.items():assert json.dumps(e[k])==json.dumps(v)
                else: assert e['status']=='request_error'
                row=dict(model=model,task=task,case=case,arm=arm,status=e['status'],error=e.get('error'),
                         reference_sheets=len(images)-1,elapsed_s=e['elapsed_s'],event=path.as_posix(),
                         annotated_drives=len(truth[case]['refs'] if task=='sheets' else report.REFERENCE[case]),
                         located=None,correct_id_and_note=None,wd_outcome=None,wd_predicted_key=None)
                if e['status']=='ok' and task=='sheets':
                    row.update(located=e['scores']['matched'],correct_id_and_note=e['scores']['correct_id_and_note'])
                if e['status']=='ok' and task=='capacity':
                    wd,=[d for d in e['decisions'] if d[0]=='W']
                    row.update(wd_outcome=wd[4],wd_predicted_key=wd[2],located=sum(bool(d[0]) and d[4]!='missed' for d in e['decisions']))
                rows.append(row)
    rows.sort(key=lambda r:(r['model'],r['task'],r['case'],r['arm']))
    with (output/'scores.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':main()
