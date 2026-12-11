# Four hard drives on RayNeo

[Analysis of note placement, reference sheets, and unfamiliar drives](ANALYSIS.md)

Open [the dashboard](index.html) for the scene overlays, the identity comparison and the latency simulator. The single HTML file embeds all five photos and results and works offline. The adjacent CSV and JSON files are the underlying measurements. [Original experiment](https://github.com/ahjcgit/spatial-annotations/tree/734cbae/experiments/context-labels/viewpoint-study/2026-12-03-four-drives/README.md)

## Run your own vision model

Download and unzip the [portable experiment](artifacts/drive-vlm-portable.zip). It includes the photos, reference sheets, catalog, answer key and Python runner. Start with six requests, then run all 75 with the same settings. Every occupied position requires the correct drive and database note, even when the model is uncertain. [Commands for local endpoints, Codex and other agents](PORTABLE.md)

## December 5 paired Codex replay

Astra 6.2 and Sol 6.2 each returned 75 valid responses. The three gallery conditions used the same 25 photos and operator answer keys. The [dashboard comparison](index.html#codex) includes positions and decisions for each capture. With all views, Astra placed 14 correct notes across the 18 whole-scene drive appearances and Sol placed 13. Against the physical answer key for the separate rows, Astra matched the drive ID and note on 8/16 present drives and Sol on 7/16. Each left 4/4 empty positions unlabeled, for totals of 12/20 and 11/20. These scores use the saved replies to the original prompt, which allowed withholding when uncertain. The original reviewer identified 17 of 18 positions and supplied the comparison boxes. The archived review used drive names and predates the one-word note task. The 20 original focal regions have operator truth and no archived reviewer predictions.

The measured median Codex session time across 75 requests was 11.75 s for Astra and 9.84 s for Sol. This includes CLI startup. Both used low reasoning effort. Each fresh session reported its input and output tokens; input includes instructions used by Codex. An ignored CLI configuration setting emitted a startup notice. The adapter accepts completed image replies with this notice and rejects tool use. Preliminary connection checks are excluded from the scored repeat.

[Summary CSV](codex-replay-summary.csv) · [Per-capture comparison data](codex-replay.json) · [Exact requests, responses, plan, scoring code and run metadata](artifacts/codex-replay-evidence.zip)

## What the evidence supports

The five original conversational reviews produced 17 assigned identities, all confirmed by the operator, in 18 reported drive positions. They withheld the covered C in scene 04. The tentative D in scene 05 was counted as assigned. By body the counts were A 5/5, B 5/5, C 4/5 and D 3/3. The operator confirmed identities at the reported positions. Independent scene-wide box annotations are missing. One gallery, one operator and five scenes make these descriptive results.

| Full-frame system | Correct ID / 18 | Matched boxes / proposals | Missed reference boxes | Wrong aliases on matched boxes | Unmatched proposals |
|---|---:|---:|---:|---:|---:|
| NanoDet + SqueezeNet | 9 | 17/40 | 1 | 8 | 23 |
| YOLOX-S + SqueezeNet | 6 | 13/23 | 5 | 7 | 10 |
| SIFT reference matching | 5 | 5/6 | 13 | 0 | 1 |
| Archived Qwen3-VL-2B | 0 | 1/27 | 17 | 0 | 26 |

The single overlapping Qwen proposal returned `unknown` in its raw response. It did not identify the target. The original summary called this a wrong identity. The remaining 26 proposals missed the comparison boxes at the chosen overlap threshold. Scene 05 had an interrupted request followed by a successful cached retry. Model times and tokens describe the five successful requests. [Raw scene 04 response](https://github.com/ahjcgit/spatial-annotations/tree/734cbae/experiments/context-labels/viewpoint-study/2026-12-03-four-drives/random-placement/raw/scene04-EtZCIR/response.json)

## Methods

The runner checks all archived SHA-256 entries and reproduces the original five-row CSV before inference. The full-frame path reads original JPEG bytes without reference coordinates. OpenCV runs on CPU with two threads. NanoDet Plus 416 and YOLOX-S 640 use the project's pinned weights, preprocessing and 0.35 score cutoff. Neither COCO vocabulary contains a hard drive class. Every valid proposal, including furniture and phone boxes, goes to the same four-way drive matcher. This exposes the risk of assigning identities to background objects. No class filter or test-derived threshold was used.

The SqueezeNet 1.1 matcher compares globally averaged fire9 features from 224 × 224 RGB crops normalized with ImageNet statistics. It returns the alias with highest cosine similarity to any of the 12 enrollment crops (three per physical body). No fine-tuning. Source and checksum are in results.json. [ONNX model card and license information](https://github.com/onnx/models/tree/c5cae0f1942c8d7727372c7b1f6b485aa39e4421/validated/vision/classification/squeezenet)

SIFT uses the same gallery, up to 1,500 features, a 0.75 nearest-neighbor ratio, 3-pixel RANSAC tolerance and at least six unique inliers comprising half the surviving matches. It accepts convex in-frame projected reference rectangles with quadrilateral area at least 45% of their enclosing box, then suppresses duplicate aliases and overlap ≥ 0.50. These are fixed engineering settings. SIFT needs resolvable, repeatable texture.

One-to-one predicted and review boxes are paired by descending IoU ≥ 0.50, following the archive. Box precision = pairs/proposals, recall = pairs/18. Correct-ID coverage = matched pairs with the confirmed alias/18. Misses and unmatched predictions stay in the report. The conversational reviewer supplied the box edges and only has a position-based identity score. In scene 01 the archived Qwen replay delivered operator-confirmed overlay labels; scenes 02–05 displayed the conversational proposals. No new VLM inference was run.

**Exploratory proposal filter.** After inspecting the five scenes, we checked the COCO “cell phone” class as a proxy for these drives. NanoDet retained 17 hits and dropped from 23 extra boxes to three. On the separate rows it hit 4/8 identifiable focal drives, against 5/8 for all classes. YOLOX-S hit 4/8 with either rule. Row truth covers one region per image, so these rows cannot estimate whole-scene precision. [Filter counts](proposal-filter.csv) · [Row-level localization checks](row-localization.csv)

**Known-region replay.** We compared ColorGrid and SqueezeNet using the 18 review regions and, separately, the 20 held-out row regions. The nearest-reference variant always chooses an alias. A second policy only emits that alias if its lead over the runner-up exceeds every unsafe lead observed in five practice rows. Unsafe here means an incorrect identity or any proposal on an operator-marked unidentifiable target. Each method uses its own practice threshold. The practice set has only one identifiable focal target, so the resulting conservative gate can have poor coverage. Rows and random scenes are never pooled. The updated scores compare each saved choice with the recorded physical identity, including drives whose labels were covered. Only physically empty positions call for withholding.

**Timing.** Six warm repetitions were taken per random scene and local method, rotating scene order. Pipeline wall time starts with in-memory JPEG bytes and ends with all box and ID outputs. CPU time is process-wide and can exceed elapsed time with multiple threads. The detector column includes its decode/preprocess/postprocess stage. Crop-only timing excludes JPEG decode and localization. Model loading, file I/O and gallery preparation are outside steady-state measurements. Linux high-water RSS describes the entire benchmark process. P95 over 30 timings describes repeat variation, not 30 independent scenes. The archive did not expose standalone conversational model timings, provider usage, device energy or optical display onset.

The compact learned pair uses 3.80 MB of NanoDet or 35.86 MB of YOLOX-S weights plus the 4.96 MB SqueezeNet encoder (decimal units). SIFT uses no learned weights. The archived Qwen replay used about 1.93 GB of model and vision projection files. These are on-disk sizes. Its logged thread pool had six threads. Runtime hardware differs between the field replay and this CPU benchmark.

**Latency simulation.** For each of scenes 02–05, sum that scene’s Android camera command-to-file interval, the median measured local pipeline interval on that image (or archived Qwen HTTP round trip), and its observed host submit-to-ack interval. Durations are added without subtracting timestamps from different clocks. Host queueing, file transfer before inference, overlay construction and optical latency remain unmeasured. This conditional scenario reuses observed stages; it is not a measured alternate deployment. The dashboard’s deadline control counts correct outputs on timely scenes out of the 14 confirmed positions. The conversational arm uses the measured whole-path duration with the same hypothetical deadlines. Scene 01 is saved-image replay and is excluded.

## Reproduce

From the application root on Linux, with Python 3.11:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements-identity.txt
.venv/bin/python scripts/setup_vision.py --yolox
OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/drive_comparison.py --out artifacts/drive-recheck
.venv/bin/python scripts/drive_proposal_check.py --out artifacts/drive-recheck
.venv/bin/python scripts/build_drive_report.py --out artifacts/drive-recheck
```

The first run retrieves the verified 4.96 MB SqueezeNet model if needed. Serve the prepared report folder, or open its index.html.

[Per-crop decisions](crop-decisions.csv) · [Raw repeat timings](timings.csv) · [Simulation inputs](simulation.csv) · [Source-pixel predictions and model metadata](results.json)

## Compare another vision model on the saved scenes

For the paired three-condition study, use the [label attribution experiment](LABEL_EXPERIMENT.md). It runs full profiles, front views and names alone across both the five full scenes and the 20 held-out rows. The commands below reproduce the original front-gallery task.

Run these commands from the application checkout with the Python environment above. Each run uses the same enrollment gallery, prompt and five full-resolution target photos used by the archived Qwen replay. The runner makes one independent request per scene and scores all 18 operator-confirmed positions. Images from the separate held-out row study use a different task and scoring guide in [the label-judge instructions](../../docs/LABEL_JUDGE_RUN.md).

```bash
PY=.venv/bin/python
LOOP=scripts/drive_vlm_loop.py
RUNS=artifacts/drive-vlm

# Re-score the original five replies without contacting a model.
"$PY" "$LOOP" archive --out "$RUNS/qwen-reference"

# Supply your vision endpoint's /v1 URL and exact model ID via these variables.
# Set DRIVE_VLM_API_KEY in your environment if the endpoint requires a bearer token.
"$PY" "$LOOP" run --endpoint "$VLM_ENDPOINT" --model "$VLM_MODEL" --out "$RUNS/candidate-01"
"$PY" "$LOOP" compare "$RUNS/qwen-reference" "$RUNS/candidate-01" > "$RUNS/comparison.csv"
```

The API receives the prompt, gallery and target photo. Operators can switch models or endpoints and use a new output directory for every repeat. The default decoding settings match the archived request (temperature 0, seed 42, 650 output tokens, JSON mode). For endpoints that reject these fields, add `--minimal-request` to send only model and messages. Actual request settings are saved in `run.json`; compare decoding conditions alongside model IDs.

**For a model available through chat**, run `"$PY" "$LOOP" prepare --out "$RUNS/blind"`. For each scene, start a fresh chat in the selected model with no project or study history. Attach only `gallery.jpg` first and the corresponding `sceneNN.jpg` second, then send the exact contents of `prompt.txt`. Save the returned JSON verbatim as `sceneNN.json` beside the input files. Score all five with `"$PY" "$LOOP" import --responses "$RUNS/blind" --model "$VLM_MODEL" --out "$RUNS/chat-01"`. The import records the operator-supplied model ID; record the exact version shown by the interface when available. Use a separate bundle per model or repeat.

**Reading the data.** Start with `summary.json` and `scenes.csv`. Each scene JSON preserves status, reply and parsed boxes; API runs also record the provider-reported model, usage when available and elapsed request time. A correct ID requires a one-to-one box match at IoU ≥ 0.50 and the confirmed drive name. Unmatched boxes, missed drives, wrong names and withheld names are counted separately. A failed scene earns zero correct IDs, stays in the denominator and makes the command exit nonzero. Compare valid-scene counts before interpreting accuracy. Chat imports have no instrumented timing. The earlier 17/18 conversational review used confirmed positions and supplied the reference box edges, so its score has a different meaning.
