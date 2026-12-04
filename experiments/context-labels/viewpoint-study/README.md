# Do object notes survive a change of viewpoint and place?

**Primary question.** After an independently staged change, does a pinned frontier vision-language model assign the saved note to the correct physical body more often than reusing its old image position? Measure re-identification at discrete snapshots. A later video experiment is needed for trajectories, identity switches during motion, or live world alignment.

The November 30 demonstration supplies a feasibility example. Three distinct household objects carried readable notes through two rearranged snapshots. Relative order changed in the first. The second mainly changed viewpoint and visibility. The wearer confirmed readability on the last snapshot. Independent selection accuracy and response time were unmeasured. Preserve these images as development material.

The completed practice results, raw captures, match evidence and field resume instructions are in the [November 30 checkpoint](2026-11-30/README.md).

[December 3 four-drive results, captures and measured model replays](2026-12-03-four-drives/README.md)

For testing four similar hard drives, use the [four-drive collection and scoring guide](FOUR_DRIVES.md).

## Design and first session

Use the existing grey bottle (A, Water) and orange bottle (B, Tea) for the first cohort. Keep the paper cup and its Soda note in the three-object demonstration. The formal judge scores one prespecified region per test and has two enrolled aliases. The cup can appear as background. Later repeat the entire protocol with two bottles of the same model, finish and color that differ in stable body details. Give them new reference photos and hidden underside IDs. Keep results separate by pair. A difference between these two pairs is descriptive evidence about these particular objects.

Mark a starting table, a second area, two object positions and wearer positions at 0° and 45° to the pair. Measure angle from the start viewing direction. Maintain distance, lighting and bottle orientation as closely as practical. A new area should change background and placement. Photograph or sketch the station, record distance and lighting in the session log, and record actual site, angle and deviations per take. For session two choose a different second area. Avoid reference photos from either test area by using a neutral enrollment background.

| Factor | Levels | Question |
|---|---|---|
| Viewpoint | Frontal or 45° oblique | Does an oblique camera view reduce correct placements? |
| Area | Start table or second area | Does an unfamiliar background or position matter? |
| Object order | Keep or exchange left/right | Does a note follow the body into a formerly wrong slot? |

Per cohort, prepare **10 practice takes** (one per factorial cell plus two controls) and **40 held-out takes** (eight cells × four independent restagings plus eight controls). In each evaluation cell, A starts on each side twice and each test slot is probed twice. Each of two sessions contains two takes from every visible cell and four controls. Seeded order is fixed within each session. Eight controls comprise four absent and four fully covered focal bodies. They probe false or unsupported displays. Use a new restaging for every take. The two captures within one take are paired observations.

1. Enroll each body once from front, side and back, cropped to the body. Use identical gallery files in practice and field for that cohort. Keep hidden IDs, assignment words, operator sheet and manipulations out of the model inputs. Never use a rendered glasses screenshot as a recognition input.
2. Follow the prepared operator CSV. At the start, place the two bodies as assigned and capture a clean RayNeo frame. Confirm the **left** body with the operator log or underside ID. Mark its upright pixel box for the start case. Enter both start box centers in the operator CSV as x/width and y/height, measured on the uncropped frame.
3. Perform the scheduled manipulation with the camera looking away. Restage even a stay control. In an absent trial remove the specified body's entire visible form and outline its former slot. In a covered trial hide its identifying cues and outline the cover at that slot. Preserve evidence of which body was moved under cover. Record “none” for an absent body and the hidden alias with identifiable=no for a covered one.
4. Capture the test frame. Mark the scheduled left/right focal slot in the physical layout, verify which body occupies it, and judge cue visibility before inference. Have another observer verify the hidden ID and box when available. For each take retain original JPEGs, actual acquisition times, private witness log, reviewed boxes and any failed attempts. Preserve missing captures and reasons in a session log, disclose attrition out of 40 planned takes. Replace a failed acquisition only as a separately identified repeat. Unrecovered missing takes preclude a complete balanced run.
5. Collect the 10 practice takes first. Check reference quality, camera exposure, cup/bottle overlap, prompt format, readback and usable device timing. Freeze the gallery, acquisition protocol, model revision, settings, prompt hash, call cap and local gate before evaluation. The model operator should never receive the schedule or answer key. Use one fresh stateless request per decision. Keep the current chat pilot separate from this replication.

## Paired comparisons

Every method receives the same designated test region. Each method gets the same opportunity even when a body is absent. Fixed position predicts the initially confirmed alias nearest the current region center in normalized camera coordinates; exact ties abstain. Nearest appearance chooses the existing ColorGrid gallery candidate. The local arm applies its practice-calibrated acceptance gate. If calibration fails, report the forced candidate and the disabled-gate result separately.

Compare **direct VLM** (gallery and current frame), **temporal VLM** (adds the start image and the observation gap), and **duplicate control** (repeats current image at matching panel dimensions). Withhold tracker hints in this experiment. Temporal and duplicate conditions also differ in their explicit history captions. Judge observable use of evidence by paired behavior under swaps, coverage, and removal. A short cited visual cue can be independently checked against the image. It cannot establish a model's internal reasoning process.

## Operator commands

Work from the application checkout. Collections already exist under the path below. For another replication use a fresh directory, repeat for each cohort and split, and retain the seed and setup details.

~~~bash
PY=.venv/bin/python
S=experiments/context-labels/viewpoint-study/study.py
J=scripts/label_judge_study.py
D=artifacts/viewpoint-study-2026-11-30
P="$D/distinct-practice"
F="$D/distinct-field"
# New replication example
# "$PY" "$S" prepare artifacts/replication-02/distinct-field --split evaluation --seed 1131
head -2 "$P/operator.csv"
~~~

With the practice scene staged, run `source scripts/dev_env.sh` and find the glasses serial using `adb devices -l`. Run `bash experiments/context-labels/viewpoint-study/capture.sh "$P" t01-start "$SERIAL"`, rearrange as scheduled, then repeat with `t01-test`. Each invocation prints a fresh raw attempt directory and verifies the returned JPEG hash. Compute ELAPSED_MS from the difference between the two device frameCallbackReceivedNs fields divided by 1,000,000 on the same device boot. Save the full-resolution raw source before applying the note overlay. Place the three enrollment crops for each alias in refs/A-1.jpg through refs/B-3.jpg in both collections. Use the existing collect command twice per take. Substitute the observed body, box and elapsed time below. The box format is upright source pixels (left, top, right, bottom). Set start time to zero and use the measured interval from the start for test time. The collect command creates a JPEG derivative, so keep original files separately.

~~~bash
"$PY" "$J" collect --study "$P" --case t01-start --image "$START_IMAGE" \
  --time-ms 0 --box "$L" "$T" "$R" "$B" --body "$START_LEFT_ALIAS" --identifiable yes
"$PY" "$J" collect --study "$P" --case t01-test --image "$TEST_IMAGE" \
  --time-ms "$ELAPSED_MS" --box "$TEST_L" "$TEST_T" "$TEST_R" "$TEST_B" \
  --body "$VERIFIED_BODY" --identifiable "$CUES_VISIBLE"
~~~

Use the same procedure for field collection. Set the deadline only when there is an independently observed scene-change interval. For the primary offline accuracy comparison keep deadlines unset across arms and evaluate timing separately. Complete operator.csv, including normalized start anchors, actual angle and site. Seal each completed collection with the study wrapper. It also binds the operator geometry to the run. Changing inputs requires a new collection revision.

~~~bash
"$PY" "$S" seal "$P"
"$PY" "$J" calibrate --study "$P" --out "$D/distinct-gates.json"
"$PY" "$S" seal "$F"
mapfile -t tests < <(jq -r '.cases[].id | select(endswith("-test"))' "$F/observations.json")
gate=()
if [[ -f "$D/distinct-gates.json" ]]; then gate=(--calibration "$D/distinct-gates.json"); fi
"$PY" "$J" run --study "$F" --cases "${tests[@]}" --provider frontier \
  --arms local direct temporal duplicate --variants withheld --repeats 1 \
  "${gate[@]}" --max-calls 120 --out "$D/distinct-run"
"$PY" "$J" score --study "$F" --run "$D/distinct-run" --out "$D/distinct-report"
"$PY" "$S" compare "$F" "$D/distinct-run" "$D/distinct-comparison"
~~~

The existing [judge run guide](../../../docs/LABEL_JUDGE_RUN.md) gives opt-in provider settings. Record the exact endpoint model revision and configured token prices. One cohort uses up to 120 frontier calls (40 tests × three model arms); two use up to 240, before any separately budgeted practice runs. A mock-provider run exercises the pipeline without measuring model performance.

## Readout and decision

| Measure | Calculation and unit |
|---|---|
| Primary identity coverage | Correct shown alias / all independently identifiable enrolled test opportunities, per arm and cohort. Eligible abstentions, invalid replies and timeouts earn zero. |
| Increment over position | Within each eligible take subtract fixed-position correctness from direct-VLM correctness. Report wins, losses, ties and percentage-point difference. Also compare to nearest appearance. |
| Value of history | Paired temporal minus direct and temporal minus duplicate. Show the stay/swap split because stale history may induce errors. |
| Wrong or unsupported notes | Wrong-body or unsupported shows / all focal opportunities. Separately report any show / absent or fully covered opportunities, with numerator and denominator. |
| Robustness | Inspect conditions.csv by angle, area, order and visibility. Report each cell's counts, camera deviations and missing takes. Four replicates per visible cell support descriptive comparisons. |
| Time and cost | Use request_ms from events.jsonl for provider round-trip median and range, log timeouts separately. Use elapsed_ms for the offline pipeline. Report calls per take, input bytes, and reported tokens and cost when available. |
| Wearer usefulness | Replay a balanced sample on the annotated-still display with arm identity hidden. Ask which physical body carries a prompted note before revealing truth. Record selection, readable/unclear, correctness and elapsed time. Counterbalance which arm is shown first across takes. |

Use the changed subset in paired.csv as the primary comparison and the stay and swap subsets to diagnose position dependence. Use by-factor.csv for angle, area, order, visibility and session breakdowns. The 95% take-level bootstrap interval is conditional on this pair and these sessions. Report raw per-cell counts and repeat with new pairs, locations and wearers before a population claim. Score the two sessions separately as a sensitivity check. Evidence for feasibility is a positive paired gain over position on changed conditions with few wrong-body displays. Evidence for added value beyond simple appearance also requires an advantage on the lookalike cohort. Promote temporal review only if its gain over direct and duplicate is reproducible and the error and latency tradeoffs are acceptable. Treat wide intervals or persistent ties as unresolved.

Manual focal boxes isolate identity. For localization, run the documented cached-detector pass on the same captures and include detector misses. For simultaneous overlays, independently annotate all visible bodies, then join predicted boxes to ground truth one-to-one at IoU ≥ 0.50 and count correct box **and** correct note, spurious labels, missed bodies and duplicate assignments. This requires separate full-scene annotation and evaluation; the focal-region score alone measures one decision per take. For continuous tracking, record timestamped uninterrupted video and score identity switches per trajectory and recovery time after reappearance. The persistent screenshot is suitable for wearer readback. Measure capture-to-render and selection times only with real timestamps for that overlay mode.

## Follow-up experiment with moving objects

Once snapshot decisions are reliable enough for the wearer, record continuous first-person video with verified frame timestamps. Begin with twelve independently staged clips per pair across two sessions. Record three clips each of camera-only movement, object-only crossing, a crossing with occlusion, and exit followed by re-entry. Alternate starting sides. Keep start and end poses comparable across conditions. Retain any dropped intervals and exclude those intervals from claims about uninterrupted tracking.

Annotate both bodies at a fixed 5 Hz and at crossing, disappearance and first identifiable reappearance. Freeze this grid before running a method. Compare the same local tracker alone, the tracker with a fixed-cadence VLM review, and the tracker with a VLM review triggered by loss or ambiguous reassociation. Give the two VLM policies the same maximum reviews per clip and log actual calls. Play frames in timestamp order with no access to future frames. Apply a returned answer only to the matching track generation and record late answers.

Report correct visible body-seconds divided by annotated identifiable body-seconds, wrong-note seconds after each crossing, identity switches per visible body-minute, time from first identifiable reappearance to restored correct note, and unrecovered events out of all reappearances. Treat clips as the independent units. For wearer testing, freeze one controller and compare it with the local baseline in a counterbalanced readback session. This follow-up needs a validated continuous capture path and timestamped controller output. The prepared runner implements the snapshot phase.
