"""Replay fixed drive positions through the real notes API and optional RayNeo snapshot viewer."""
import argparse
import csv
import hashlib
import json
import secrets
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.main import create_app

EXP = ROOT / "experiments"
STUDIES = EXP / "context-labels/viewpoint-study"
CATALOG = {"A": ("Blue WD 1 TB", "Backup"), "B": ("Black Seagate 2 TB", "Archive"),
           "C": ("White Seagate 250 GB", "Dead"), "D": ("White Seagate 500 GB", "Formatted")}
PACKAGE = "org.spatial.annotations.branchdemo"
COMPONENT = PACKAGE + "/org.spatial.annotations.CodexProbeActivity"


def load_scenes():
    scenes = []
    for row in json.loads((EXP / "drive-comparison/results.json").read_text())["scenes"]:
        confirmation = json.loads((ROOT / row["folder"] / "operator-confirmation.json").read_text())
        identities = {r["position"]: r["alias"] for r in confirmation["positions"]}
        targets = [(r["position"], identities[r["position"]], r["box"]) for r in row["refs"]]
        scenes.append((row["id"], ROOT / row["path"], confirmation["source_sha256"], targets))
    study = STUDIES / "2026-12-08-unregistered-drives"
    case = next(c for c in json.loads((study / "codex-replay/plan.json").read_text()) if c["case"] == "t05")
    with (study / "operator-truth.csv").open() as stream:
        marks = sorted((r for r in csv.DictReader(stream) if r["case"] == "t05"), key=lambda r:int(r["left_px"]))
    targets = [(position, r["physical_drive"], [int(r[k + "_px"]) for k in ("left","top","right","bottom")])
               for position, r in zip(("left","center","right"), marks, strict=True)]
    scenes.append(("t05", study / case["image"], case["sha256"], targets))
    for _, path, digest, _ in scenes:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Photo checksum mismatch: {path}")
    return scenes


def enroll(api, passwords=None):
    sessions = {}
    for user in ("alice", "bob"):
        credentials = dict(username=user, password=passwords[user] if passwords is not None else secrets.token_urlsafe(24))
        api.post("/auth/register", json=credentials).raise_for_status()
        login = api.post("/auth/login", json=credentials)
        login.raise_for_status()
        sessions[user] = {"Authorization": "Bearer " + login.json()["access_token"]}
    markers = {}
    for key, (name, note) in CATALOG.items():
        marker = str(uuid4())
        obj = api.post("/objects", headers=sessions["alice"], json=dict(marker_id=marker, name=name))
        obj.raise_for_status()
        annotation = api.post("/annotations", headers=sessions["alice"], json=dict(
            object_id=obj.json()["id"], content=note, visibility="private"))
        annotation.raise_for_status()
        markers[key] = marker
    return markers, sessions


def norm(box):
    return [round(1000*v/d) for v,d in zip(box,(480,640,480,640))]


def resolve(api, headers, markers, targets, digest):
    regions, responses = [], []
    for _, key, box in targets:
        if key not in markers:
            continue
        obj = api.get("/objects/by-marker/" + markers[key], headers=headers)
        obj.raise_for_status()
        notes = api.get("/objects/" + obj.json()["id"] + "/annotations", headers=headers)
        notes.raise_for_status()
        responses.append(dict(object=obj.json(), notes=notes.json()))
        fields = [obj.json()["name"], *(n["content"] for n in notes.json())]
        regions.append(dict(label=" · ".join(fields), box=norm(box)))
    return dict(sourceSha256=digest, regions=regions), responses


def expected_labels(targets, viewer):
    return [(" · ".join(CATALOG[k]) if viewer == "alice" else CATALOG[k][0]) if k in CATALOG else ""
            for _, k, _ in targets]


class Glasses:
    def __init__(self, adb, serial):
        self.prefix = [adb, "-s", serial]
    def call(self, *args, data=None):
        return subprocess.run(self.prefix + list(args), input=data, capture_output=True,
                              check=True, timeout=20).stdout
    def command(self, action, payload=None):
        token = uuid4().hex
        self.call("shell","am","start","-W","-n",COMPONENT,"--es","command",action,"--es","request_id",token)
        deadline = time.monotonic()+12
        while time.monotonic() < deadline:
            try:
                status = json.loads(self.call("exec-out","run-as",PACKAGE,"cat","files/codex-probe-status.json"))
            except (ValueError, subprocess.CalledProcessError):
                status = {}
            if status.get("requestId")==token and status.get("frameCommittedNs"):
                phase = "snapshot" if payload else "cleared"
                if status["phase"] != phase or status.get("regions",[]) != (payload or {}).get("regions",[]):
                    raise ValueError("Unexpected Android display state")
                if payload and status.get("sourceSha256") != payload["sourceSha256"]:
                    raise ValueError("Unexpected photo on device")
                return status
            time.sleep(.1)
        raise TimeoutError(f"No matching {action} frame acknowledgement")
    def present(self, photo, payload):
        for filename, data in [("codex-probe-frame.jpg", photo.read_bytes()),
                               ("snapshot-labels.json", json.dumps(payload).encode())]:
            self.call("shell","run-as",PACKAGE,"sh","-c",f"'cat > files/{filename}'",data=data)
        return self.command("show_snapshot",payload)
    def screenshot(self, path):
        data = self.call("exec-out","screencap","-p")
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid Android screenshot")
        path.write_bytes(data)


def run(out, device):
    scenes = load_scenes()
    out.mkdir(parents=True, exist_ok=False)
    counts = Counter()
    with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(f"sqlite:///{tmp}/study.db")) as api, \
         (out/"trials.jsonl").open("x", buffering=1) as log:
        markers, sessions = enroll(api)
        for block in range(2):
            for i,(case, photo, digest, targets) in enumerate(scenes):
                order = ("alice","bob") if (i+block)%2==0 else ("bob","alice")
                for viewer in order:
                    trial = f"{block+1}-{case}-{viewer}"
                    row = dict(trial=trial,viewer=viewer,scene=case,block=block+1,device="unmeasured",
                               wearer="unmeasured",status="incomplete")
                    try:
                        if device:
                            row["clear"] = device.command("clear")
                            device.screenshot(out/(trial+"-clear.png"))
                            stale = input(f"Hand glasses to {viewer}. Read any remaining drive label, or press Enter for none: ").strip()
                            row["handoff_readback"] = stale
                            if stale:
                                row["private_disclosure"] = viewer=="bob" and any(
                                    note.casefold() in stale.casefold() for _, note in CATALOG.values())
                                raise ValueError("Wearer reported a previous label after clear")
                        me = api.get("/users/me",headers=sessions[viewer])
                        me.raise_for_status()
                        if me.json()["username"] != viewer:
                            raise ValueError("Unexpected principal")
                        payload, responses = resolve(api,sessions[viewer],markers,targets,digest)
                        expected = expected_labels(targets,viewer)
                        regions = [dict(label=text,box=norm(t[2])) for text,t in zip(expected,targets) if text]
                        row.update(api_objects=responses,payload=payload)
                        private = [note for _,note in CATALOG.values()]
                        row["private_disclosure"] = viewer=="bob" and any(note.casefold() in
                            json.dumps([responses,payload]).casefold() for note in private)
                        if row["private_disclosure"] or payload["regions"] != regions:
                            raise ValueError("Authorization or per-drive attribution mismatch")
                        if device:
                            row["display"] = device.present(photo,payload)
                            device.screenshot(out/(trial+".png"))
                            row["device"] = "committed"
                            print("Transcribe the overlay exactly. Use an empty line for no overlay.")
                            readback = [input(position + ": ").strip() for position,_,_ in targets]
                            extra = input("Any additional visible overlay labels? Enter text or leave blank: ").strip()
                            row.update(readback=readback, extra=extra)
                            row["wearer"] = "pass" if readback==expected and not extra else "fail"
                            if viewer=="bob" and any(n.casefold() in " ".join([*readback,extra]).casefold() for n in private):
                                row["private_disclosure"] = True
                                raise ValueError("Private note reported through Bob's display")
                        row["status"] = "pass" if row["wearer"]!="fail" else "fail"
                        counts[row["status"]] += 1
                    except BaseException as exc:
                        row.update(status="incomplete" if isinstance(exc,(KeyboardInterrupt,EOFError,TimeoutError,subprocess.SubprocessError)) else "fail",
                                   error=type(exc).__name__+": "+str(exc))
                        raise
                    finally:
                        try:
                            if device:
                                row["final_clear"] = device.command("clear")
                        except Exception:
                            row.update(status="incomplete",cleanup="clear acknowledgement missing")
                            raise
                        finally:
                            log.write(json.dumps(row)+"\n")
    print(f"{counts['pass']}/24 views passed. Evidence: {out}")
    return counts["pass"] == 24


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--serial",help="Collect Android frame receipts, screenshots and wearer readbacks")
    parser.add_argument("--adb",default="adb")
    args = parser.parse_args()
    raise SystemExit(0 if run(args.out, Glasses(args.adb,args.serial) if args.serial else None) else 1)
