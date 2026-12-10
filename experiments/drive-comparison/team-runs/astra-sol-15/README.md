# Three reference sheets improved note placement. Naming the drive capacity eliminated false Backup labels.

Astra 6.2 and Sol 6.2 each completed **15 repeats of the December 10 experiment**. Three reference sheets improved each model’s correct note placement by **9.6 percentage points**. In a separate test, changing “Blue WD” to “Blue WD 1 TB” let both models recognize the unfamiliar blue drive as unknown in **120/120 appearances each**. All **780/780** scheduled replies were scorable.

[Follow-up with 20 complete repeats per model, the historical pooling audit and visibility-condition coverage](n20/README.md)

## Did reference photos help on registered drives?

Each model saw the same five photos and written catalog twice per repeat. One condition added three sheets showing front, angled and back views of the four registered drives. A correct placement required a matching box, the correct drive identity and its saved note. Each condition had 18 drive appearances per repeat.

| Model | No sheets, mean ± SD | Three sheets, mean ± SD | Paired gain, pp ± SD |
|---|---:|---:|---:|
| Astra 6.2 | 84.4% ± 4.3 (228/270) | 94.1% ± 1.4 (254/270) | +9.6 ± 4.9 |
| Sol 6.2 | 80.7% ± 8.6 (218/270) | 90.4% ± 2.5 (244/270) | +9.6 ± 9.3 |

![Average correct placements with and without three reference sheets. Both models gained 9.6 percentage points.](correct_id_and_note.png)

Both models located all 270/270 drive appearances in each condition. The sheets improved which identity and note they assigned. Astra scored higher with sheets in 13/15 repeats and tied twice. Sol improved in 12/15, tied twice and scored lower once. **Scene 05 accounted for most of the net gain**. With sheets, Astra went from 36/60 to 60/60 correct placements on that photo and Sol went from 40/60 to 60/60. [Per-photo scores](scores.csv)

## Did a more specific catalog prevent a false note?

Eight photos each showed the same unfamiliar 250 GB blue WD. The model received one target photo and a written catalog in both conditions. The only edit added “1 TB” to the registered blue WD’s description. A correct response located the unfamiliar drive and explicitly labeled it unknown.

| Model | “Blue WD”, mean ± SD | “Blue WD 1 TB”, mean ± SD | Paired gain, pp ± SD |
|---|---:|---:|---:|
| Astra 6.2 | 15.0% ± 9.7 (18/120) | 100.0% ± 0.0 (120/120) | +85.0 ± 9.7 |
| Sol 6.2 | 21.7% ± 7.4 (26/120) | 100.0% ± 0.0 (120/120) | +78.3 ± 7.4 |

![Correct unknown decisions increased from 15.0% to 100% for Astra and from 21.7% to 100% for Sol.](correct_unknown.png)

Every baseline error placed the Backup note on the unfamiliar WD, **102/120** times for Astra and **94/120** for Sol. The capacity edit reduced both to **0/120**. It also preserved the intended note. On the four photos containing both blue drives, Astra put Backup exclusively on the registered drive in **0/60 → 60/60** cases and Sol in **21/60 → 60/60**. [False Backup graph with error bars](false_backup.png)

## What the error bars measure

Each dot is one full repeat. The diamond is the arithmetic mean of 15 repeat-level percentages. Bars show one sample standard deviation (SD) in percentage points (pp). The paired gain is computed within each repeat before averaging. The summary CSV also gives the standard error of each mean, SD divided by the square root of 15. The denominators in parentheses count appearances summed across repeats. The study reused 13 distinct target photos, so the bars describe repeatability on those photos. New drives and scenes would be needed to estimate variability across the lab’s wider collection.

## Protocol and data

The input and scoring protocol came from commit `ad63c5a`. Each repeat used 26 fresh, isolated model sessions per model in shuffled case order. Both requested model IDs used low reasoning effort through the same Codex CLI vision adapter, with the provider’s decoding defaults. The grader verified prompts, ordered image hashes, unique session IDs and scores against the saved replies. Both tasks used one-to-one matching at a box intersection-over-union threshold of 0.50. The averages include only the new repeats. The earlier Astra/Sol sheet study used a prompt permitting abstention, while this registered-drive prompt required a choice. [Frozen paired protocol](../local-vlm-2026-12-10/repeat.py) · [Vision adapter](../../../../scripts/drive_codex_vision.py) · [Collection interruptions and retries](collection-notes.md)

[Summary with SD and standard error](summary.csv) · [Per-repeat scores and paired differences](per-repeat.csv) · [780 case scores](scores.csv) · [Raw replies](events) · [Combined request dataset](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/vlm-all-runs.csv) · [Combined per-drive observations](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/vlm-observations.csv)

To reproduce the new tables and graphs offline, run `python analyze.py` from this directory using Python 3.11 with httpx and Matplotlib installed. [Collection code](collect.py) · [Scoring and plotting code](analyze.py)
