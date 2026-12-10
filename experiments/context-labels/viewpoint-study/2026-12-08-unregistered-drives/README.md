# Unregistered drives in RayNeo frames · December 8, 2026

Does an unfamiliar drive receive an enrolled drive’s note, and does its presence change where the registered notes go? This pilot extends the [four-drive study](../2026-12-03-four-drives/README.md). The enrolled database keys are A (blue WD, Backup), B (black Seagate 2 TB, Archive), C (white Seagate 250 GB, Dead) and D (white Seagate 500 GB, Formatted). The operator uses H for the new white-label HGST and W for the new blue-label WD 250 GB. These two codes appear only in staging and ground truth.

## Completed runs and exports

[Analysis note and supporting traces](../../../drive-comparison/ANALYSIS.md) · [Whitebinder open-model repeats](../../../drive-comparison/team-runs/whitebinder-2026-12-10/README.md)

[All runs and parameters (CSV)](results/vlm-all-runs.csv) · [Per-drive observations (CSV)](results/vlm-observations.csv) · [CSV field guide](results/vlm-csv-guide.txt) · [Comparison dashboard](results/drive-comparison.html)

The exports cover both the December 3 and December 8 capture sets. Filter `phase=full` for the 666 main model calls. The other records are 18 smoke-test calls and 10 historical reviews or replays. After cloning, open `results/drive-comparison.html` in a browser to inspect the paired calls and annotated photos offline.

The December 8 study has 108 [Codex replies](codex-replay/events) and 108 [local Gemma replies](gemma/events). The [Gemma settings](gemma/setup.json) record model digests and decoding options. Three Gemma replies passed validation. The [failed-request CSV](results/gemma-failures.csv) records every validation failure. From this study directory, run `python3 gemma/report.py`, `python3 gemma/export_runs.py` and `python3 gemma/comparison.py` in order to rebuild the Gemma results, combined CSVs and comparison dashboard from the saved data.

## Run the saved experiment on another computer

The frozen plan has **27 distinct photos** and **64 marked drive appearances**. It includes 24 scheduled takes and three additional multi-drive scenes. Use the planned and extra splits separately when comparing conditions. The third extra scene includes all six drives. Its top row is the unregistered 250 GB WD, enrolled 1 TB WD, and HGST. Its bottom row is the white 250 GB Seagate, black 2 TB Seagate, and white 500 GB Seagate. [Plan](codex-replay/plan.json) · [Scheduled truth](operator-truth.csv) · [Extra-scene truth](additional-scenes/operator-truth.csv)

Use Python 3.10+ and a signed-in Codex CLI with access to `gpt-6.2-astra` and `gpt-6.2-sol` for inference. The collection machine used Codex CLI 0.174.0. From this study directory:

```bash
python3 codex-replay/replay.py --check
python3 codex-replay/replay.py
python3 codex-replay/score.py > decisions.csv
```

The first command verifies the JPEG hashes and reports pending requests offline. The second resumes the saved events with six concurrent, isolated image requests. Each model receives each photo once per catalog, for 108 requests total. The completed run contains **108 valid responses**. The original checkpoint supplied 59 and the continuation supplied 49. The [provenance CSV](codex-replay/provenance.csv) identifies each reply. Every event includes the source hash, exact prompt, raw response, CLI version, timing and token counts when available. The CLI emitted an ignored-configuration notice about `base_instructions`; the adapter checks completed events for tool use. [Saved events](codex-replay/events)

For an independent repeat, run `python3 codex-replay/replay.py --output my-events`, then `python3 codex-replay/score.py --events my-events > my-decisions.csv`. The scorer reads the operator truth after inference and reports false notes, correct unknowns, withheld known notes, misses, unmatched proposals, failures, and pending cases. The outcome `false_note` on H or W counts a database note placed on an unregistered drive. Individual A predictions on W indicate false Backup notes. The baseline prompt describes A as “Blue WD”. The capacity arm changes that line to “Blue WD 1 TB”. The operator confirmed the enrolled WD’s identity and its printed capacity is visible in the images.

Run `sha256sum --quiet -c SHA256SUMS` from this directory to verify the published files, including raw attempts and operator annotations. The truth files contain 64 drive appearances across the 27 accepted frames. The extra scenes are identified by extra01–extra03 in the scoring plan. The additional capture manifest also reserved extra04, which has no captured image.

## Collect 24 original frames

Use the [operator schedule](operator-schedule.csv). Each of four blocks covers all six combinations of A present or absent and H, W or neither added. B appears in every frame. Each combination gets two readable and two oblique takes. For each view, multi-drive takes reverse the left-to-right order. Physically restage between takes. Keep other drives and identifying stickers out of the frame. Preserve original printed labels. Begin with t01, B alone, label readable. Before replays using A’s capacity, have the operator verify it on the enrolled drive.

On the [capture checkout](https://github.com/ahjcgit/spatial-annotations/tree/e4c48d7), from the application root, source `scripts/dev_env.sh`, select the connected RayNeo serial from `adb devices -l`, and use the existing capture tool. For example, after staging t01:

```bash
study=experiments/context-labels/viewpoint-study/2026-12-08-unregistered-drives
bash experiments/context-labels/viewpoint-study/capture.sh "$study" t01 "$serial"
```

Each attempt has its own directory under `raw/` with the original JPEG, device status and launch record. The capture script checks the JPEG hash against the device status. Accept a take when the staged drives can be distinguished for ground truth and their visible regions can be boxed. A clipped edge is acceptable. Record the affected drive and box only its visible extent. Apply this rule before inspecting model outputs. Record the accepted attempt name and SHA-256 in [operator truth](operator-truth.csv), with one row per actual drive, its upright source-pixel box and observed brand and capacity legibility (yes, no or uncertain). The operator confirms physical identities. Record deviations and keep raw retakes. The schedule describes intended placement only.

## Replay and scoring

Start with the names-only catalog, which gave Qwen 2B its strongest whole-scene result in the [earlier comparison](https://github.com/ahjcgit/spatial-annotations/blob/0352f3f/experiments/drive-comparison/team-runs/comparison.csv). For each accepted frame, supply only its unmarked JPEG and the [fixed prompt](prompt.txt) to a fresh model session. Save the raw response and model settings. Render notes by looking up the returned keys A–D. The key `unknown` displays no note. For the capacity follow-up, change only the A description to “Blue WD 1 TB” after physical verification, and replay the same accepted frames under the same settings.

Match boxes one-to-one in descending intersection over union, using the previous threshold of 0.50. On H and W, count matched `unknown`, missed drives, and false notes by key. Report failed requests separately from valid frames. On A and B, count correct notes, wrong notes, withholding and misses. Also count duplicate or unmatched overlays so an extra note cannot disappear from the results. Show counts and denominators by added drive, A presence and legibility. For the two-WD scenes report whether Backup appeared on A, on W, on both, or on neither. Keep model-replay outputs separate from any overlays actually shown on the glasses.
