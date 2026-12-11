import json, subprocess, sys, time, urllib.request
# usage: make_setup.py MODEL [BASE_URL] [OUT_JSON]
model = sys.argv[1]
base = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:11434"
out = sys.argv[3] if len(sys.argv) > 3 else "setup.json"

def api(path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)

def ps(cmd):
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=60)
        return res.stdout.strip() or None
    except Exception as exc:
        return f"error: {exc}"

# Unload any other model on this server so only the model under test holds RAM.
for m in api("/api/ps").get("models", []):
    if m.get("name") != model:
        api("/api/generate", {"model": m.get("name"), "keep_alive": 0})
        print("Unloaded", m.get("name"), flush=True)

cpu = ps("(Get-CimInstance Win32_Processor).Name")
gpu = ps("(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + ' (driver ' + $_.DriverVersion + ')' }) -join '; '")
ram = ps("[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB)")
hardware = f"CPU: {cpu} | GPU: {gpu} | RAM: {ram} GB"
print(hardware, flush=True)

print("Warm-up: loading model...", flush=True)
t = time.time()
warm = api("/api/generate", {"model": model, "prompt": "Reply with OK.", "stream": False, "options": {"temperature": 0}}, timeout=900)
print(f"Warm-up reply {warm.get('response','')[:40]!r} in {time.time()-t:.1f}s", flush=True)

loaded = api("/api/ps").get("models", [])
mine = next((m for m in loaded if m.get("name") == model or m.get("model") == model), {})
size, vram = mine.get("size") or 0, mine.get("size_vram") or 0
placement = f"{100*vram/size:.0f}% of {size/1e9:.1f} GB in GPU memory" if size else "unknown"
print("Loaded models:", [m.get("name") for m in loaded], "| placement:", placement, flush=True)

version = api("/api/version").get("version")
show = api("/api/show", {"model": model})
digest = next((m.get("digest") for m in api("/api/tags").get("models", []) if m.get("name") == model or m.get("model") == model), None)
details = show.get("details") or {}
setup = {
    "revision": digest,
    "runtime": f"Ollama {version} (Windows)",
    "hardware": hardware,
    "quantization": details.get("quantization_level"),
    "parameter_size": details.get("parameter_size"),
    "family": details.get("family"),
    "capabilities": show.get("capabilities"),
    "threads": None,
    "context_window": mine.get("context_length"),
    "cache_policy": "OLLAMA_KEEP_ALIVE=-1 (model stays loaded)" if base.endswith((":11435", ":11436")) else None,
    "server": base,
    "gpu_placement": placement, "igpu_enabled": base.endswith(":11436"),
}
json.dump(setup, open(out, "w"), indent=2)
print(json.dumps(setup, indent=2))
print("SETUP_JSON_WRITTEN", out)
