"""Build a portable HTML record from completed object-note captures."""
import base64
import hashlib
import json
from html import escape
from pathlib import Path

root = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text())

def picture(path, caption):
    mime = "png" if path.suffix == ".png" else "jpeg"
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<figure><img alt="{escape(caption)}" src="data:image/{mime};base64,{data}"><figcaption>{escape(caption)}</figcaption></figure>'

def details(name, obj):
    return f"<details><summary>{escape(name)}</summary><pre>{escape(json.dumps(obj, indent=2))}</pre></details>"

registry = read(root / "registry.json")
sections = []
for stage in sorted(root.glob("[0-9][0-9]-*")):
    if not (stage / "display.png").exists():
        continue
    matches = read(stage / "matches.json")
    labels = read(stage / "snapshot-labels.json")
    device = read(stage / "device-status.json")
    capture = read(stage / "capture.json")
    digest = hashlib.sha256((stage / "source.jpg").read_bytes()).hexdigest()
    assert digest == matches["source_sha256"] == labels["sourceSha256"] == capture["sourceSha256"] == device["sourceSha256"]
    assert device["phase"] == "snapshot" and labels["regions"] == device["regions"]
    pilot_stages = {"00-baseline", "01-rearranged-avZxeJ", "02-rearranged-egjEST"}
    stage_registry = read(root / "registry-pilot.json") if stage.name in pilot_stages else registry
    expected = []
    records = []
    for match in sorted(matches["matches"], key=lambda m: m["box"][0] + m["box"][2]):
        alias = match["identity"]
        obj = stage_registry["objects"][alias]
        expected.append((obj["assigned_note"], match["box"]))
        records.append(f'<li><b>{escape(obj["object"])} → {escape(obj["assigned_note"])}</b><p>{escape(match["visible_evidence"])}</p></li>')
    assert sorted(expected) == sorted((r["label"], r["box"]) for r in labels["regions"])
    number = int(stage.name.split("-")[0])
    title = f"Rearrangement {number}" if number else "Original arrangement"
    visual = picture(stage / "source.jpg", "Original glasses camera frame") + picture(stage / "display.png", "Glasses screenshot · left and right eyes")
    raw = details("Capture and image hash", capture) + details("Identity decisions and coordinates", matches) + details("Submitted labels", labels) + details("Glasses acknowledgement", device)
    feedback = stage / "wearer-feedback.json"
    if feedback.exists():
        raw += "<p>Wearer feedback — “" + escape(read(feedback)["wearer_response"]) + "”</p>" + details("Wearer observation", read(feedback))
    sections.append(f'<section><h2>{title}</h2><div class="row"><div>{visual}</div><article><h3>Matches from left to right</h3><ol>{"".join(records)}</ol>{raw}</article></div></section>')

style = """
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;color:#192e34;background:#faf9f5;max-width:1080px;margin:auto;padding:24px}h1,h2,h3{line-height:1.15}h1{font-size:2.2rem}section{border-top:2px solid #57767a;margin-top:28px}.row{display:grid;grid-template-columns:1.25fr 1fr;gap:28px}figure{margin:0 0 12px}img{display:block;width:100%;height:auto;max-height:320px;object-fit:contain;background:#101718}figcaption{font-size:.9rem;color:#45595b}article p{margin:.2em 0 1em}ol{padding-left:1.4em}summary{cursor:pointer;padding:.35em 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef1ed;padding:.8em}@media(max-width:720px){.row{grid-template-columns:1fr}}@media print{section{break-before:page}.row{grid-template-columns:1fr 1fr}details{display:none}}
"""
body = '<h1>Do the labels follow the objects?</h1><p>RayNeo X3 Pro · 30 November 2026</p><p>Each object has a fixed test value. Codex reviewed each snapshot, recorded the visible identifying features and box, and used the object registry to retrieve the value for display. The screenshots record the rendered placements. The wearer reported readability in rearrangement 2. An independent timed selection remains unmeasured.</p>'
(root / "record.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Object-label rearrangement record</title><style>'+style+'</style><main>'+body+"".join(sections)+details("Original pilot assignments", read(root / "registry-pilot.json"))+details("Current assignments", registry)+'</main></html>')
