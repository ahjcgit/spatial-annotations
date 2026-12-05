# When should the glasses show a drive label?

This experiment tests whether extra reference views help a vision model attach the correct database label to the correct object, and leave physically empty positions unlabeled. Each model sees the same unmarked target photos. Each request starts a fresh conversation. Every visible drive requires a best-match identity and its corresponding note, including when the model is uncertain.

## Inputs and conditions

The plan builds a frozen SQLite research catalog from the four entries in the archived drive registry. It stores each object key, archived description, assigned one-word note and the three original enrollment JPEG crops. The notes are experiment assignments; they do not describe verified drive health or contents. The app database inspected during the original run had zero drive entries. This replay looks up a proposed display key in the research catalog. Its output is a simulated label on the saved frame.

| Drive key | Registered drive | Note shown when this key is selected |
|---|---|---|
| A | Blue WD | Backup |
| B | Black Seagate 2 TB | Archive |
| C | White Seagate 250 GB | Dead |
| D | White Seagate 500 GB | Formatted |

The [note assignments](display-notes.json) populate each new catalog. The model sees the drive descriptions and chooses a display key. The runner retrieves the one-word note for that key. An omitted note on a present drive earns zero.

| Condition | Catalog description supplied for each drive | Reference images | Target |
|---|---|---|---|
| Names only | All four names, including “Blue WD” and “Black Seagate 2 TB” | None | Original scene photo |
| Front only | Same names | One sheet with one labeled front crop per drive | Same photo |
| All views | Same names | Identical front sheet plus angled and back sheets, 12 crops in total | Same photo |

Each reference sheet uses the same dimensions and tile layout. Each model receives the same target JPEG bytes, last in the message. Every request contains the same instruction text. The runner keeps the scene ID, focal box, condition, operator confirmation and earlier answers out of the request. It interleaves conditions in a seeded, rotated order. One complete repeat uses **75 requests per model** across 25 images and three conditions. The five practice takes are available separately for developing prompts.

## How a decision earns credit

1. The model returns a box for every visible drive, its best identity key from A through D, the same key for its database note, an observable cue and a brief explanation of its choice. The scorer records both keys even when they disagree. The display string comes from the database lookup.
2. **Five random scenes, 18 confirmed positions.** The scorer matches predicted and reference boxes one-to-one, highest overlap first, at intersection-over-union ≥ 0.50. It reports box precision and recall, correct identity, correct displayed label per confirmed position, wrong displays on matched drives, labels on unmatched boxes, and withheld labels. Correct display precision divides correct displays by every displayed label. These scores describe correct physical placement; the operator did not independently rate the visual evidence at all 18 positions.
3. **Twenty held-out rows, one annotated region each.** Sixteen positions contain drives, including the covered and angled examples. Four are empty. The model sees the full unmarked image. For a present drive, the best-overlapping detection must reach 0.50 IoU, give the ground-truth physical identity, and show its database note. An extra displayed note at the same position, a missing detection, a wrong ID or note, and withholding all miss the target. At an empty position, a valid response with no overlapping detection at the scoring threshold earns one point. Empty-position detections are counted separately. Predictions outside the annotated region remain in the record.
4. **Report occupied and empty positions separately.** Failed calls earn zero credit. A model that always returns a valid empty detections array scores 0/16 on present drives and 4/4 on empty positions, for 4/20 overall. The archived visibility judgment can describe difficult photos; it has no effect on correctness.

## Run on the saved captures

To run without the repository, download the [standalone experiment](artifacts/drive-vlm-portable.zip) and follow the [portable runner guide](PORTABLE.md).

From the application checkout on Linux, use the environment described in the adjacent README. The existing `archive`, `run`, `prepare`, `import` and `compare` commands still reproduce the five-scene front-gallery protocol. The matrix is a new protocol with a richer output contract.

```bash
PY=.venv/bin/python
LOOP=scripts/drive_vlm_loop.py
RUNS=artifacts/drive-vlm

# New folders only. Use the same prepared plan for every model.
"$PY" "$LOOP" matrix-plan --out "$RUNS/paired-plan" --seed 42 --repeats 1

# A two-case smoke plan uses six calls and covers both scoring splits.
"$PY" "$LOOP" matrix-plan --out "$RUNS/smoke-plan" --cases scene04 t01
```

Set `VLM_ENDPOINT` to the OpenAI-compatible chat-completions base URL ending in `/v1`, `VLM_MODEL` to the selected vision model ID, and optionally `DRIVE_VLM_API_KEY` in the environment. The endpoint must accept multiple images for the profile conditions. For privately hosted models supply `--setup path/to/setup.json` with known server details. Example setup file structure:

```json
{"revision":null,"runtime":null,"hardware":null,"quantization":null,"threads":null,"context_window":null,"cache_policy":null}
```

```bash
"$PY" "$LOOP" matrix-run --plan "$RUNS/smoke-plan" --model "$VLM_MODEL" \
  --endpoint "$VLM_ENDPOINT" --out "$RUNS/smoke-model-a"

"$PY" "$LOOP" matrix-run --plan "$RUNS/paired-plan" --model "$VLM_MODEL" \
  --endpoint "$VLM_ENDPOINT" --out "$RUNS/model-a"

# Run a second model into model-b with the same paired-plan, then compare.
"$PY" "$LOOP" matrix-compare "$RUNS/model-a" "$RUNS/model-b" > "$RUNS/models.csv"
```

Default decoding requests temperature 0, seed 42, JSON mode and a 1,536-token output cap. If a server rejects those options, use `--minimal-request` and record its defaults in the setup file. Use `--resume` with the original arguments after interruption. The runner checks the plan files and run configuration, skips recorded attempts and marks an interrupted in-flight call as outcome unknown. For a deliberate replicate, use a new run folder. A missing server measurement stays unknown.

For the December 5 Astra and Sol comparison, `--codex` replaces `--endpoint`. Each request launches a fresh ephemeral, read-only Codex CLI session in an empty temporary directory. Only the protocol prompt and numbered image attachments are supplied as user inputs. Both models use low reasoning effort and Codex-managed decoding. The CLI reports whole-turn token counts, including session instructions. Its elapsed time includes client startup and model response. Session startup notices are recorded separately from model predictions.

The December 5 recordings used an earlier prompt that allowed withholding when the model was uncertain. Their published scores now apply physical ID and note matching to those same replies. Newly prepared plans instruct the model to supply the identity and note for every enrolled drive it sees. For an existing completed run, use its original frozen plan to recalculate scores offline:

```bash
"$PY" "$LOOP" matrix-rescore --plan "$ORIGINAL_PLAN" --run "$SAVED_RUN" --out "$RUNS/rescored-model"
```

## What to inspect

| File | Contents |
|---|---|
| Plan: `catalog.sqlite`, reference JPEGs, `targets/`, `prompt.txt`, `plan.json` | Database snapshot, exact input assets, file hashes, ordered requests, seed and repeats. `truth.json` contains scoring-only truth. |
| Plan: `historical.json` | Original archive revision and locations, device and model setup, per-scene timing, original tokens and scores, and the interrupted Qwen request. The linked archive includes the original requests, replies, screenshots, overlay labels, HTTP timings, model checksums and collection records. |
| Run: `run.json`, `requests/`, `events/` | Requested model and endpoint, operator-reported server setup, client platform and software, decoding settings, exact request JSON including images, raw response body, returned model and fingerprint, timestamps, HTTP elapsed time, client CPU time, usage and provider timing fields when supplied, normalized predictions, resolved display text, matches and failures. |
| Run: `decisions.csv`, `summary.json`, `paired.csv` | Per-case scores and usage; totals, rates and median successful request time by condition, split and repeat; within-photo differences between conditions, with both-call validity and elapsed-time differences. |

The visible cue and decision explanation are model outputs. The event also retains reasoning fields that the provider returns. A missing reasoning trace is recorded as unavailable. Cached and reasoning-token details can be inspected in the original usage object when supplied. Token totals in the summary include the number of requests reporting tokens. Client CPU time refers to the process sending the request. The original glasses capture-to-display timings are historical measurements; the new replay measures request-to-response elapsed time.

## What the existing answer key covers

The five random scenes already have operator-confirmed identities at all 18 reported positions. For example, the operator confirmed drive C (white 250 GB) at upper right in scene 04 even though circuit boards covered its label. C is the correct physical ID there. The conversational reviewer estimated the pixel boundaries of each drive; the loop uses those saved rectangles to match predictions. The 20 held-out rows separately record whether the designated region had enough visible evidence to show a label. These existing records suffice to run all three conditions now.

## Future collection and interpretation

- **For tighter localization estimates**, collect independent box outlines on future whole scenes and record whether each visible drive can be identified from that photo. The current identity answer key remains usable.
- **For open-set testing**, add an unregistered lookalike in a later collection. The current plan uses the four enrolled drives and the existing photographs.

- **Check image use and prompt sensitivity.** Before the held-out pass, use practice-only positive controls and deliberately blank or swapped target images. Inspect whether boxes and cues follow the pixels. Freeze the prompt afterward. For a gallery-specific follow-up, permute the profile-to-key mapping as a separate control. A plausible explanation alone cannot establish what influenced a prediction.
- **Pair accuracy with cost and abstention.** Present extra correct labels alongside extra unsupported labels, elapsed time and tokens. Pair comparisons by photo and keep repeats within photo. Repeats estimate run variability; independent drives, locations, wearers and sessions are needed to estimate generalization. Record server caching, image resizing and decoding defaults because the extra views change the input size.
- **Keep deployment timing separate.** To claim wearer-visible latency, instrument camera capture, file transfer, inference, overlay submission and actual display onset on the deployed path. The archived display acknowledgements stop before optical onset. The replay cannot measure it.
