# RayNeo object-note checkpoint · 30 November 2026

Ten distinct-bottle practice takes are complete and sealed. **Resume at distinct-bottle field take 1, starting frame.** Field collection is at 0/40 for each pair. Lookalike enrollment and practice are pending. The practice review used the ongoing Codex conversation, with the schedule known. A pinned, stateless frontier model has yet to be evaluated on held-out data.

## What the pilot measured

One independently staged take contributed one prespecified test region. Eight regions contained an identifiable enrolled body. One region was empty after removal, and one held an opaque cover over the enrolled grey bottle. The saved note assignments are grey = Water, orange = Tea, and paper cup = Soda. The cup is a demonstration object outside the two-alias judge. Earlier demonstration records retain the original assignments in effect when those screenshots were captured.

| Method | Correct shows on visible bodies | Notes withheld on unsupported regions |
|---|---:|---:|
| Conversational visual review | 8/8 | 2/2 |
| Nearest starting image position | 5/8 | 0/2 |
| Nearest color-grid appearance candidate | 8/8 | 0/2 |

Visual review gained three correct assignments over position (37.5 percentage points). Takes 5 and 7 swapped the objects. In take 6 the order stayed the same, but the new viewpoint moved the grey bottle toward the orange bottle's previous image position. Position succeeded in two other swaps because the camera framing placed the scored target closer to its own old coordinates. This makes the recorded image coordinates important even when the physical order is known.

The forced nearest-appearance rule matched visual review on all eight visible objects. For the covered bottle it selected the physically present grey alias even though the image offered no visible body evidence. Both forced baselines produced an unsupported note on both controls. The current calibration routine found overlapping development scores, so local automatic acceptance remains disabled. The nearest-candidate results above describe identity guesses before an acceptance gate.

The results establish feasibility for this pair and operator-assisted snapshot workflow. One pair, unblinded review, one focal target per take, six extra framing or setup attempts, unmeasured angles, and variations in distance and occlusion limit generalization. Both the viewer and scorer use still images. Elapsed time between start and test frames includes physical restaging. Inference latency, continuous tracking accuracy and practice wearer-selection times remain unmeasured.

[Per-take decisions and appearance scores](practice-decisions.csv) · [Portable practice record with frames, overlays and match evidence](distinct-practice/practice-record.html) · [Operator deviations](distinct-practice/operator.csv)

## Evidence inventory

- The sealed practice set includes 20 checkpoint images and six reference crops. The raw collection contains 26 original camera frames including six extra attempts, 10 starting-position records, 10 practice reviews, and 10 verified display screenshots. Each scored test has its capture status, visual evidence, submitted overlay and device acknowledgement.
- Enrollment retains the six original photos, their crop coordinates and hashes. The field gallery contains the same six cropped references as practice. [Enrollment](distinct-enrollment/raw) · [Practice evidence](distinct-practice/raw)
- The initial three-object demonstration includes its historical and current registries, the baseline and two rearrangements, wearer readability feedback, and the updated overlay. The initial timed bench capture and first object-aligned snapshot are also archived. [Demonstration record](setup/object-notes-01/record.html) · [Current note registry](setup/object-notes-01/registry.json)

## Resume

On the collection laptop, continue in the existing application checkout and use the working collection at `artifacts/viewpoint-study-2026-11-30`. The dated directory under experiments is the saved checkpoint. On another machine, from the application root, restore a **fresh** working copy with the following commands. Git omits empty directories, so recreate the empty collection folders.

~~~bash
S=experiments/context-labels/viewpoint-study
C="$S/2026-11-30"
D=artifacts/viewpoint-study-2026-11-30
mkdir -p artifacts
if mkdir "$D"; then
  cp -a "$C"/{distinct-enrollment,distinct-practice,distinct-field,lookalike-practice,lookalike-field} "$D/"
  mkdir -p "$D"/{distinct-field,lookalike-practice,lookalike-field}/{images,refs}
fi
~~~

Use the existing debug capture app or build and install the branch's presentation debug APK. Connect the glasses, run `source scripts/dev_env.sh` and identify the device with `adb devices -l`. Before the held-out session, freeze the actual provider revision, settings and call cap, and arrange to record viewing angles and hidden-ID ground truth. Keep the sheet and answer key with the operator. Evaluation uses fresh, stateless requests. Field take 1 starts at the enrollment table, straight on, **orange on the left and grey on the right**. After the operator is ready, capture with:

~~~bash
bash "$S/capture.sh" "$D/distinct-field" t01-start "$SERIAL"
~~~

Use the [full runbook](../README.md) for collection, sealing and scoring. Keep the failed practice calibration in effect for the distinct pair. No paid inference is needed to reproduce the saved practice analysis:

~~~bash
.venv/bin/python "$S/analyze_practice.py" "$C/distinct-practice" --csv /tmp/viewpoint-practice.csv
diff "$C/practice-decisions.csv" /tmp/viewpoint-practice.csv
~~~
