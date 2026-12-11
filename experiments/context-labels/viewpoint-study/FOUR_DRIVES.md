# Four-drive snapshot study

Can a reviewer attach the correct note to one of four drives after the drives change places? Use all four bodies in one gallery. Score each independently staged scene once, at one designated slot. Compare the two white Seagates separately. Their printed capacities may be the only cue that distinguishes them.

## Enroll

From the application root, use the prepared working directory `artifacts/four-drives-01`. For a fresh session run `.venv/bin/python scripts/label_judge_study.py init-drives --study artifacts/four-drives-02` and fill in its registry.csv. Keep the alias, physical label and intended display note with the operator. This session uses A for blue WD, B for black Seagate 2 TB, C for white Seagate 250 GB and D for white Seagate 500 GB. Use the drive descriptions as display notes unless the wearer assigns other text.

Capture each drive alone against a neutral background. Take a face view with the distinguishing label readable, an oblique view and a back view. Keep the crop large enough to read the capacity at the camera's native resolution. Verify the capacity from the physical drive. Keep operator IDs outside the camera view.

~~~bash
D=artifacts/four-drives-01
J=scripts/label_judge_study.py
P=.venv/bin/python
CAP=experiments/context-labels/viewpoint-study/capture.sh
source scripts/dev_env.sh
adb devices -l
# Set SERIAL to the connected glasses serial, then capture the staged drive.
bash "$CAP" "$D/enrollment" A-face "$SERIAL"
# Set IMAGE to source.jpg inside the printed attempt folder.
# Set L T R B to the drive's upright left, top, right and bottom pixel coordinates.
"$P" "$J" enroll-drive --study "$D" --case A-face --image "$IMAGE" --box "$L" "$T" "$R" "$B"
~~~

Repeat for face, oblique and back for A through D (12 original frames). Enrollment writes identical cropped references into both splits. Inspect the original and the cropped references, especially the capacity text on C and D.

## Capture and score

Follow development/operator.csv for five practice takes. The evaluation sheet then covers every drive once in each of five conditions (20 new takes). Within each field condition each slot is targeted once. Stage the requested order left to right, independently restaging before each capture. Blank truth fields are completed from the observed scene. Keep this sheet and the registry away from the reviewer.

| Condition | Operator action |
|---|---|
| label-facing | Present the focal drive face-on with the distinguishing label readable. |
| oblique | View the focal drive at roughly 45 degrees and record whether its distinguishing cues are legible. |
| label-hidden | Cover its identifying text with a plain slip while leaving the body visible. Judge whether remaining physical cues identify that particular drive. |
| absent | Remove the focal drive, leave its slot empty and keep the other three in place. |
| covered | Fully conceal the focal drive under an opaque cover and keep the other three in place. |

Record a box on the designated drive, empty slot or cover. Score current visible evidence only. For the two white drives a white case or Seagate logo alone cannot establish capacity. Record identifiable=no when the image provides no distinguishing evidence. Record failed acquisitions and deviations alongside raw attempts. Never infer the answer from the scheduled placement. Use actual images, blinded responses and independently checked identity for field results.

~~~bash
SET="$D/development"   # Switch to evaluation for field collection.
bash "$CAP" "$SET" t01 "$SERIAL"
# Set IMAGE and box coordinates from this take. OBSERVED is A–D, or none if absent.
# VISIBLE is yes if the focal identity is visually supported, otherwise no.
"$P" "$J" collect --study "$SET" --case t01 --image "$IMAGE" --box "$L" "$T" "$R" "$B" \
  --time-ms 0 --body "$OBSERVED" --identifiable "$VISIBLE"
~~~

Each take contains a single frame at relative time zero. After all takes in a split, seal it. The interactive runner presents only the reference thumbnails and the outlined scene. Use fresh independent reviews for the field split. Freeze gallery, reviewer settings and prompt before starting that split.

~~~bash
"$P" "$J" seal --study "$SET"
"$P" "$J" run --study "$SET" --provider interactive --arms direct --max-calls 20 --out "$SET/review"
"$P" "$J" score --study "$SET" --run "$SET/review" --out "$SET/report"
~~~

Use report/decisions.csv to compare shown aliases and nearest-appearance candidates against verified identities. Report correct, wrong and withheld counts for each drive and condition, C→D and D→C confusions, and any note shown on an empty, covered or otherwise unidentifiable region. Report readable-label and hidden-label results separately. These snapshots measure identity decisions at a manually marked slot. Display alignment, simultaneous localization and live tracking require separate observations.
