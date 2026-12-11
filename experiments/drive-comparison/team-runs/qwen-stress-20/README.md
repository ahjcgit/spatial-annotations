# Local Qwen drive recognition · 17 matched passes

**One front reference sheet helped Qwen3-VL 8B identify registered drives. Both smaller models scored highest with the written catalog alone. Three sheets reduced the score for every model relative to the catalog alone.**

The dataset includes all 6,747 returned Qwen replies at this snapshot. Each of the three models completed the same first 17 passes over 52 target photos, with 129 requests per pass (6,579 balanced replies). Pass 18 contributed another 129 replies from Qwen3-VL 8B and 39 from Qwen3.5 4B. These 168 replies remain searchable in the exports and are excluded from the comparisons below. At the snapshot 993 of the 7,740 planned requests had no saved reply. [Pass coverage](snapshot-17/coverage.csv) · [Complete request dataset](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/vlm-all-runs.csv) · [Per-observation dataset](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/vlm-observations.csv)

## What changed when the model saw the reference photos?

Five whole-scene photos contain 18 registered-drive appearances per pass. Each request supplied the same written catalog and target photo. Gallery conditions added either a front reference sheet or front, angled and back sheets. A success requires a matching bounding box (intersection over union ≥ 0.50), the correct drive identity, and the corresponding label key. All 765 whole-scene replies were scorable.

| Model | Catalog only | One front sheet | Three sheets | Three-sheet change vs. catalog |
|---|---:|---:|---:|---:|
| Qwen3-VL 2B | 187/306 (61.1%) | 0/306 | 0/306 | −61.1 percentage points |
| Qwen3.5 4B | 204/306 (66.7%) | 68/306 (22.2%) | 17/306 (5.6%) | −61.1 points |
| Qwen3-VL 8B | 170/306 (55.6%) | **221/306 (72.2%)** | 68/306 (22.2%) | −33.3 points |

For 8B, one sheet added 51 correct labels (+16.7 percentage points) while the number of localized drives stayed at 306/306. With three sheets, localized drives fell to 170/306. The 2B model fell from 306 matched boxes with the catalog alone to 34 with three sheets; 4B fell from 272 to 68. The failures therefore include changes in **where** the models placed boxes. The data do not establish why the extra images changed those predictions.

Each model produced the same count of correct placements for each photo and gallery on every pass. Sample SD across pass-level whole-scene scores was zero in all nine cells. The five distinct scenes limit what these repeated, fixed-seed measurements can tell us about new layouts. [Scores and repeat SD by condition](snapshot-17/conditions.csv)

## Designated positions and unfamiliar drives

On 20 separate focal-position photos, correct actions out of 340 scheduled opportunities (catalog / front / three sheets) were **136 / 68 / 68** for 2B, **238 / 68 / 85** for 4B and **221 / 170 / 204** for 8B. An occupied position required a correctly identified, labeled drive at its marked location. A genuinely empty position required no detection there. These are delivered successes; an invalid reply delivers no correct action. The condition CSV also gives the number of valid replies.

**No Qwen reply on a photo containing an unfamiliar drive was scorable (0/1,938).** The 27 open-catalog photos were tested under two wordings, with and without “1 TB” in the registered WD description. Each model returned 918 replies. Only 34/2,754 passed the published pixel-box validator, all from 4B on the same registered-only control photo, t09, under both wordings. All 918 replies each from 2B and 8B failed with out-of-bounds or degenerate boxes. Among 4B's failures, missing `box` fields and invalid coordinates were common. These replies cannot estimate how often Qwen labels an unfamiliar WD as registered or whether adding capacity helps. Raw outputs are retained without changing their coordinate convention. [Invalid-reply counts and causes](snapshot-17/invalid-replies.csv)

## Request cost and reproduction

Across the 2,193 balanced calls per model, mean end-to-end request time was **3.16 s** for 2B, **5.38 s** for 4B, and **7.14 s** for 8B, including invalid replies and model loading where applicable. Mean generated tokens were 319, 223 and 250 respectively. All three used local Ollama, Q4_K_M weights, temperature 0, seed 42 and a 1,536-token generation cap. These results apply to the Phase 2 recognition protocol. There was no Alice/Bob permission or covered-drive forced-guess evaluation in this run. [Settings and model digests](settings.json) · [Cost and coverage CSV](snapshot-17/runtime.csv)

The [raw snapshot](snapshot-17/traces.jsonl.gz) stores one original SQLite event per line, ordered by repeat, model, photo and condition. The [frozen input manifest](../../../access-controlled-drives/stress-20/manifest.json) supplies prompts, ordered image hashes and operator truth. Filter the combined CSVs to `phase=qwen-stress` and `repeat <= 17` for this analysis. From the repository root run `python3 experiments/drive-comparison/team-runs/qwen-stress-20/snapshot-17/summarize.py` for the comparison tables. The [combined exporter](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/gemma/export_runs.py) revalidates the raw responses and rebuilds both integrated CSVs using the project Python environment. A later complete export should replace this snapshot's request IDs when combining datasets.
