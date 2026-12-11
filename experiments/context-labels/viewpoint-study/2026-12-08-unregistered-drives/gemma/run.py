"""Run two locally installed Gemma models against the frozen unregistered-drive photos."""
import base64
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STUDY = ROOT.parent
API = "http://127.0.0.1:11439"
MODELS = ["gemma3:4b", "gemma3:12b"]
OPTIONS = {"temperature":0, "seed":42, "num_ctx":4096, "num_predict":1536, "num_thread":8}
PLAN = json.loads((STUDY/"codex-replay/plan.json").read_text())
PROMPT = (STUDY/"prompt.txt").read_text()
ARMS = {"original":PROMPT, "capacity":PROMPT.replace("A: Blue WD\n","A: Blue WD 1 TB\n")}
UTC = timezone.utc

def save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,indent=2)+"\n")
    tmp.replace(path)

def http(route, payload=None, timeout=300):
    body=json.dumps(payload).encode() if payload is not None else None
    req=urllib.request.Request(API+route,data=body,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return json.load(r)

def predictions(reply,c):
    if not reply.get("done") or reply.get("done_reason")=="length":
        raise ValueError("Incomplete model reply")
    answer=json.loads(reply["message"]["content"])
    ds=answer["detections"]
    if not isinstance(ds,list):raise ValueError("Expected an array of detections")
    for d in ds:
        b=d["box"]
        if not isinstance(b,list) or len(b)!=4 or not all(type(v) in (float,int) for v in b):
            raise ValueError("Invalid pixel box")
        if not (0<=b[0]<b[2]<=c["width"] and 0<=b[1]<b[3]<=c["height"]):
            raise ValueError("Box outside source image or degenerate")
        if d["key"] not in ("A","B","C","D","unknown"):raise ValueError("Invalid identity key")
    return ds

def main():
    tags={m["name"]:m for m in http("/api/tags")["models"]}
    assert len(PLAN)==27 and ARMS["original"]!=ARMS["capacity"]
    meta={"endpoint":API,"version":http("/api/version")["version"],"hardware":"Intel Core i7-10700 CPU",
          "models":{m:{"digest":tags[m]["digest"],"details":tags[m]["details"]} for m in MODELS},
          "options":OPTIONS,"format":"json","seed_for_job_order":20261208,
          "study_commit":"0930054393acf07ce2417901eb7d30552bb4d204"}
    path=ROOT/"setup.json"
    if path.exists():assert json.loads(path.read_text())==meta
    else:save(path,meta)
    for m in MODELS:
        jobs=[(c,a) for c in PLAN for a in ARMS]
        random.Random(20261208).shuffle(jobs)
        for c,arm in jobs:
            img=(STUDY/c['image']).read_bytes()
            assert hashlib.sha256(img).hexdigest()==c["sha256"]
            event={"model":m,"catalog":arm,"case":c["case"],"source_sha256":c["sha256"],"prompt":ARMS[arm]}
            path=ROOT/"events"/m.replace(":","-")/arm/(c['case']+".json")
            if path.exists():
                prior=json.loads(path.read_text());assert all(prior[k]==v for k,v in event.items())
                continue
            body={"model":m,"stream":False,"format":"json","options":OPTIONS,"messages":[
                {"role":"user","content":ARMS[arm],"images":[base64.b64encode(img).decode()]}]}
            event["attempts"]=[]
            for attempt in range(3):
                start=time.monotonic()
                at=datetime.now(UTC).isoformat()
                try:
                    reply=http("/api/chat",body,timeout=420)
                except (OSError,ValueError) as exc:
                    error=str(exc)
                    if isinstance(exc,urllib.error.HTTPError):error+=" "+exc.read().decode(errors="replace")[:450]
                    event["attempts"].append({"start":at,"seconds":time.monotonic()-start,"error":error})
                    if attempt<2:time.sleep(5*(attempt+1));continue
                    event.update(status="transport_failed",error=error,detections=[])
                else:
                    event["attempts"].append({"start":at,"seconds":time.monotonic()-start})
                    event["reply"]=reply
                    try:
                        if reply["model"]!=m:raise ValueError("Returned model differs")
                        ds=predictions(reply,c)
                    except (ValueError,KeyError,TypeError) as exc:
                        event.update(status="failed",error=str(exc),detections=[])
                    else:event.update(status="ok",detections=ds)
                break
            save(path,event)
            print(m,arm,c["case"],event["status"],flush=True)
            if event["status"]=="transport_failed":
                raise RuntimeError("Transport unavailable after three attempts; check local server before resuming")
if __name__=="__main__":
    main()
