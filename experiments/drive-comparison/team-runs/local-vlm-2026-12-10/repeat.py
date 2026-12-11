"""Replay two paired drive experiments using the local Ollama API (Python 3.11, httpx)."""
import argparse
import base64
import hashlib
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRIVE = HERE.parents[1]
STUDY = DRIVE.parent / 'context-labels/viewpoint-study/2026-12-08-unregistered-drives'
KIT = DRIVE / 'artifacts/drive-vlm-portable.zip'
sys.path.insert(0, str(KIT))
import drive_vlm_matrix as matrix
sys.path.insert(0, str(STUDY/'gemma'))
import report
from run import ARMS, PLAN, predictions

API_URL = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
MODELS = ('gemma3:latest','qwen3.5:4b')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def api(route, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API_URL+route,data=data,headers={'Content-Type':'application/json'})
    with OPENER.open(req,timeout=300) as response:
        return json.load(response)

def save(path, obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2)+'\n')
    tmp.replace(path)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def jobs(plan):
    cases=[c for c in PLAN if c['split']=='planned' and any(x['truth']=='W' for x in report.REFERENCE[c['case']])]
    work=[('capacity',c['case'],arm) for c in cases for arm in ARMS]
    work.extend(('sheets',c['id'],arm) for c in plan['cases'] if c['split']=='scenes' for arm in ('names-only','all-views'))
    random.Random(20261210).shuffle(work)
    assert len(work)==26
    return work

def inputs(task, case, arm, kit, plan):
    if task=='capacity':
        c=next(c for c in PLAN if c['case']==case)
        img=(STUDY/c['image']).read_bytes()
        assert digest(img)==c['sha256']
        return ARMS[arm],[img],4096
    paths=(['front.jpg','angled.jpg','back.jpg'] if arm=='all-views' else [])+[f'targets/{case}.jpg']
    images=[(kit/p).read_bytes() for p in paths]
    assert all(digest(img)==plan['files'][p] for img,p in zip(images,paths))
    return (kit/'prompt.txt').read_text(),images,8192

def grade(event, truth):
    c=event['case']; reply=event['reply']
    if not reply.get('done') or reply.get('done_reason')=='length':
        raise ValueError('Incomplete model reply')
    if event['task']=='capacity':
        case=next(x for x in PLAN if x['case']==c)
        ds=predictions(reply,case)
        decisions=list(report.score.decisions(case,report.REFERENCE[c],dict(status='ok',detections=ds)))
        return dict(detections=ds,decisions=decisions)
    ds=matrix.parse(reply['message']['content'],(480,640),report.score.NOTES)
    scores,matches=matrix.score(dict(split='scenes'),truth[c],ds,True)
    return dict(detections=ds,scores=scores,matches=matches)

def output_folder():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=HERE,help="Directory for run evidence")
    return parser.parse_args().output.resolve()


def run():
    output=output_folder()
    tags={m['name']:m for m in api('/api/tags')['models']}
    version=api('/api/version')['version']
    with zipfile.ZipFile(KIT) as z:
        kit=zipfile.Path(z)/'plan'
        plan=json.loads((kit/'plan.json').read_text())
        truth=json.loads((kit/'truth.json').read_text())
        for model in MODELS:
            tag=tags[model]
            assert 'vision' in tag['capabilities'] and tag['size']<16*1024**3
            folder=output/'events'/model.replace(':','-')
            for task,case,arm in jobs(plan):
                path=folder/task/arm/(case+'.json')
                prompt,images,ctx=inputs(task,case,arm,kit,plan)
                options=dict(temperature=0,seed=42,num_predict=1536,num_ctx=ctx)
                body=dict(model=model,stream=False,format='json',options=options,messages=[
                    dict(role='user',content=prompt,images=[base64.b64encode(x).decode() for x in images])])
                if 'thinking' in tag['capabilities']: body['think']=False
                request=dict(model=model,digest=tag['digest'],task=task,case=case,arm=arm,prompt=prompt,
                             image_sha256=[digest(x) for x in images],options=options,think=body.get('think'),
                             execution="local_vlm",ollama_version=version,quantization=tag['details']['quantization_level'])
                if path.exists():
                    old=json.loads(path.read_text())
                    old.setdefault('execution', 'local_vlm')
                    assert all(old[k]==v for k,v in request.items())
                    continue
                e=dict(request,started_utc=datetime.now(timezone.utc).isoformat())
                start=time.monotonic()
                try:
                    reply=api('/api/chat',body)
                except urllib.error.HTTPError as exc:
                    e.update(status='request_error',error=exc.read().decode()[:500],http_status=exc.code)
                    if exc.code>=500: raise RuntimeError(e['error']) from exc
                else:
                    e['reply']=reply
                    if reply['model']!=model: raise ValueError('Unexpected served model')
                    try: e.update(**grade(e,truth),status='ok')
                    except (KeyError,ValueError,TypeError) as exc:e.update(status='invalid',error=str(exc))
                e['elapsed_s']=round(time.monotonic()-start,3)
                save(path,e)
                print(model,task,case,arm,e['status'],e['elapsed_s'],flush=True)
                hardware=output/(model.replace(':','-')+'-runtime.json')
                if not hardware.exists() and 'reply' in e:
                    live=next(x for x in api('/api/ps')['models'] if x['digest']==tag['digest'])
                    save(hardware,dict(model=model,version=version,tag=tag,loaded=live))
if __name__=='__main__':run()
