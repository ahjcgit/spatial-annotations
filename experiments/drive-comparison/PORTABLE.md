# Portable drive identification experiment

Download [drive-vlm-portable.zip from GitHub](https://raw.githubusercontent.com/ahjcgit/spatial-annotations/refs/heads/analysis/codex-glasses-results/experiments/drive-comparison/artifacts/drive-vlm-portable.zip). Extract it into a new folder and open a terminal in the folder containing `drive_vlm_matrix.py`. Use Python 3.11 or newer. Install the one runtime dependency in your preferred Python environment.

```sh
python -m pip install -r requirements.txt
```

The package includes the exact JPEGs, labeled reference sheets, note database, answer key and a fixed schedule. The full plan runs 25 photos in three conditions (all views, front views and names only). The smoke plan runs two real photos in the same three conditions. Every request includes the prompt followed by zero to three reference sheets and the unmarked target image, always last.

### Run a local or hosted model

Start a vision model that accepts multiple images on an OpenAI-compatible chat completions endpoint. Substitute its actual model ID and base URL. This example uses a local server on port 8000.

```sh
python drive_vlm_matrix.py matrix-run --plan smoke-plan --out smoke-local --model MY_MODEL --endpoint http://localhost:8000/v1 --minimal-request
```

Check the terminal for `6/6 valid` and inspect `smoke-local/summary.json` to see how the model scored. For an invalid reply, the matching file under `smoke-local/events/` contains the error. Once the integration works, use the same model and settings for all 75 requests. Replace `MY_MODEL` and the URL in both commands.

```sh
python drive_vlm_matrix.py matrix-run --plan plan --out full-local --model MY_MODEL --endpoint http://localhost:8000/v1 --minimal-request
```

Use a fresh output folder for each new run. The minimal request sends the model ID and messages. Omitting the flag also requests temperature 0, seed 42, JSON mode and a 1,536-token limit. For an endpoint using bearer authentication, set `DRIVE_VLM_API_KEY` in the environment. A hosted endpoint receives the photos.

### Run a VLM agent

For a configured Codex CLI, replace `MY_MODEL` with the vision model ID available to your account. Run the smoke test first, then the full plan.

```sh
python drive_vlm_matrix.py matrix-run --plan smoke-plan --out smoke-codex --model MY_MODEL --codex
python drive_vlm_matrix.py matrix-run --plan plan --out full-codex --model MY_MODEL --codex
```

For a CLI that accepts a text prompt on stdin, image paths as arguments and JSON output on stdout, the included bridge handles the images. For example, if your agent executable is called `vision-cli` and accepts a repeated `--image` flag, use this command. Replace the executable and flags with the ones your agent expects. The bridge substitutes the model ID and image paths. Omit `--image-flag=--image` if the CLI takes positional image paths.

```sh
python drive_vlm_matrix.py matrix-run --plan smoke-plan --out smoke-cli --model MY_AGENT --agent-command python drive_image_cli.py --image-flag=--image -- vision-cli --model "{model}" "{images}"
```

For an SDK or an agent with a different interface, use a custom executable adapter. Put the command and its arguments last. This example assumes your adapter is a Python file in the current directory.

```sh
python drive_vlm_matrix.py matrix-run --plan smoke-plan --out smoke-agent --model MY_AGENT --agent-command python my_agent_adapter.py
```

The runner starts the command once per request, with an empty working directory. It sends a single UTF-8 JSON object on stdin with `model` and a single user message in `messages`. The first content item has the prompt in `text`. Each following item contains a JPEG data URL in `image_url.url`. A wrapper for a file-oriented agent can decode the data after the comma with Python's `base64.b64decode`, write numbered JPEGs in the working directory, and attach them in order. Forward the prompt to a fresh agent session. The runner supplies only public input data on stdin; run the agent without other study context or access to the answer key.

Write exactly one JSON object on stdout, send diagnostic logs to stderr, and exit zero for a completed response. The simplest output shape is:

```json
{"detections":[{"bbox_1000":[120,150,480,550],"alias":"B","label_key":"B","cue":"visible identifying detail","decision_reason":"why this drive was chosen"}]}
```

Use the model's actual boxes and choices. Coordinates are normalized independently on each axis, in left, top, right, bottom order. For a model SDK that returns a chat completions envelope, the command can emit the entire object containing `choices[0].message.content` (a JSON string), `finish_reason: "stop"`, and optional `model`, `usage` and `timings`. That preserves provider telemetry. Unknown token counts stay missing. A nonzero exit, timeout, refusal or malformed reply records a failed request.

### How scoring works

Every occupied position requires a matching box (intersection over union ≥ 0.50), the correct physical identity and the corresponding note. A covered drive has the same weight as a clearly visible one. The prompt asks for a forced choice among A, B, C and D. If a model nevertheless returns `unknown` or a null note, that matched drive counts as an abstention and a failure. Other correctly identified drives in the same response can still earn credit. Omitting a present drive is also a failure. A refusal of the whole request scores zero. Only a genuinely empty position earns credit for no detection there; an empty response on a photo containing drives misses those drives.

Five full scenes have 18 confirmed positions. The 20 row photos have one scored region each (16 occupied, four empty). Report the two sets separately. In particular, `valid` counts parseable replies. For accuracy read `correct_id_and_note / targets` on scenes and `present_correct_id_and_note / present` on rows. `present_failures` includes misses, wrong answers and abstentions. `present_abstentions` counts matched drives explicitly left unidentified or unlabeled.

### Inspect and compare

Each run writes a per-condition `summary.json`, per-case `decisions.csv`, paired condition differences in `paired.csv`, and exact inputs and outputs in `requests/` and `events/`. `run.json` records the model, transport, client environment, settings and input-plan hash. Add `--setup setup.json` to record server hardware or a model revision you know. Elapsed time for the command adapter includes process startup. Add `--resume` to the original command to continue an interrupted run. Completed attempts are retained.

```sh
python drive_vlm_matrix.py matrix-compare smoke-agent smoke-local > comparison.csv
```

Use identical plans for comparisons. The historical Astra and Sol runs used an earlier prompt that explicitly allowed withholding. A test with this forced-choice prompt generates a new experiment.


### What to send back to the team

Zip the full output folder (for example, `full-local` or `full-codex`) and share it with the team. Keep the folder structure intact so others can compare summaries and trace a result to the exact image request and reply. Include the model ID and revision, runtime, and hardware if known. You can record these at run time with `--setup setup.json`. For example, fill in the values you know and leave others null:

```json
{"revision": null, "runtime": null, "hardware": null, "quantization": null}
```

To compare two teammates' extracted full runs from this package, use:

```sh
python drive_vlm_matrix.py matrix-compare full-local full-codex > team-comparison.csv
```
