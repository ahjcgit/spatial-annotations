# Reference sheets helped overall, but the obscured drive remained difficult

Twenty complete repeats on the same 13 photos gave Astra 6.2 **39 additional correct note placements in 360 appearances** with three reference sheets. Sol 6.2 gained **32/360**. On the drive whose printed label was obscured by circuit boards, the corresponding three-sheet results were **0/20** and **1/20**. Performance on that one drive is descriptive.

| Correct identity and note on the matched drive | No sheets, mean ± SD | Three sheets, mean ± SD | Paired gain, percentage points ± SD |
|---|---:|---:|---:|
| Astra 6.2 | 83.3% ± 5.7 (300/360) | 94.2% ± 1.2 (339/360) | +10.8 ± 6.1 |
| Sol 6.2 | 81.9% ± 9.3 (295/360) | 90.8% ± 2.7 (327/360) | +8.9 ± 9.1 |

![Correct note on registered drive, mean and one sample standard deviation over 20 repeats](correct_id_and_note.png)

On the eight separate photos of an unfamiliar 250 GB WD, adding “1 TB” to the registered drive’s catalog entry increased correct “unknown” decisions from **21/160 to 160/160** for Astra and **35/160 to 160/160** for Sol. The registered drive alone received Backup on **80/80** co-present appearances per model with capacity specified. [Correct unknown graph](correct_unknown.png) · [False Backup graph](false_backup.png)

## Why collect five more?

The archived Astra/Sol sheet experiment had **five distinct whole-scene photos and one repeat per condition**. Its other 20 photos scored a designated position. Each model made 75 calls across three gallery conditions. Comparing shared whole-scene arms across both models, **20/20** ordered image lists matched the later experiment, but **0/20** prompts and scorer versions matched. The original allowed abstention. The later closed-set prompt required a choice. Five photos therefore supply neither five additional iterations nor an equivalent sheet experiment.

The original capacity study does supply **one historical pass** on the same eight-photo subset. All **32/32** shared model–photo–wording combinations match in prompt, ordered images, scorer, CLI version and reasoning effort. The earlier CLI timeout was 180 seconds versus 240 seconds in the repeated protocol. This subset is a historical cross-check for the capacity task. Counting it as five full repeats of both tasks would give the wrong denominator. [Reproducible comparison](audit.py) · [Historical sheet evidence](../../../artifacts/codex-replay-evidence.zip) · [Historical capacity evidence](../../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/codex-replay)

Repeats 16–20 added **260/260 scorable fresh replies**. Alongside the first 15 there are **1,040/1,040** scorable replies under the repeated protocol. A repeat consists of 26 isolated calls per model (five registered scenes and eight unfamiliar-drive photos, each under two conditions). Error bars are one sample SD over 20 repeat-level percentages on the same captures. Standard errors are in the CSV. [Original 15-repeat release](../README.md) · [Updated summary](summary.csv) · [Per-repeat measurements](per-repeat.csv) · [Case scores with trace paths](scores.csv)

## Which visibility conditions actually ran?

| Condition | Historical Astra/Sol data | Repeated 15- and 20-run protocol |
|---|---|---|
| Mixed whole scenes | Five photos, including the obscured drive C in scene 04 | Same five photos, no sheets versus three. No front-only arm. |
| Identifying text hidden, body visible | Four designated-position photos with text covered by a plain slip, each under three gallery conditions | Zero of these four photos |
| Entire drive beneath an opaque cover | Four designated-position photos, each under three gallery conditions | Zero of these four photos |
| Label-facing, oblique, physically absent | Four designated-position photos per condition under three gallery conditions | Zero of these 12 designated-position photos |
| Unfamiliar WD and catalog wording | Original December 8 study used 27 photos, including three exploratory scenes | Eight scheduled unfamiliar-WD photos. No sheet manipulation on these photos. |

The archive documents physical occlusion. The repeated protocol has no synthetic label-opacity sweep, and repeated calls on the same partly obscured scene give no estimate of performance across new occlusions. For scene 04’s obscured drive, no sheets → three sheets gave Astra **2/15 → 0/15** and Sol **0/15 → 1/15** in the original 15 repeats, then **2/20 → 0/20** and **0/20 → 1/20** after extension. No viewer permissions were applied in these VLM runs. [Operator staging instructions](../../../../context-labels/viewpoint-study/FOUR_DRIVES.md) · [Held-out schedule](../../../../context-labels/viewpoint-study/2026-12-03-four-drives/evaluation/operator.csv) · [Scene 04 operator confirmation](../../../../context-labels/viewpoint-study/2026-12-03-four-drives/random-placement/raw/scene04-EtZCIR/operator-confirmation.json) · [Paired job selection](../../local-vlm-2026-12-10/repeat.py)

From the parent run directory, `python analyze.py --through 20` regrades all 1,040 replies and recreates the tables and graphs. Run `python n20/audit.py` against the combined dataset to reproduce the pooling and occlusion checks.
