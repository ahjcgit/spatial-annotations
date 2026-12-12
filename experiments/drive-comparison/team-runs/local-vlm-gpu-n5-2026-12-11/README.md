# Five sampled rounds of three local VLMs on a laptop GPU

Qwen3-VL 8B Instruct, Ministral 3 8B and MiniCPM-V 8B each ran the full 75-request plan from the [portable kit](../../artifacts/drive-vlm-portable.zip) five times on an Intel Arc B390 integrated GPU. Each round used temperature 0.7 and its own seed, so the rounds differ the way repeated cloud calls do. One earlier run per model at temperature 0, seed 42 is kept as `r0-greedy` for reference. That run is not one of the five.

## Results

Correct identity and note on a box matching the drive (IoU ≥ 0.50), five whole scenes, 18 drive appearances per condition. Mean ± sample SD across five rounds.

| Model | Catalog only | Front sheet | Three sheets | Three sheets − catalog only |
|---|---:|---:|---:|---:|
| Qwen3-VL 8B Instruct | 5.0 ± 0.7 (27.8%) | 10.4 ± 3.6 (57.8%) | 12.0 ± 0.7 (66.7%) | +38.9 ± 5.6 pp |
| Ministral 3 8B | 0.8 ± 0.8 | 1.2 ± 0.8 | 0.6 ± 0.5 | −1.1 ± 4.6 pp |
| MiniCPM-V 8B | 0.2 ± 0.4 | 0.2 ± 0.4 | 0.0 ± 0.0 | −1.1 ± 2.5 pp |

**Three sheets helped Qwen in every round:** 5, 5, 5, 6, 4 correct with the catalog alone, against 12, 11, 13, 12, 12 with three sheets. The single greedy run had scored 5 and 15, so its 15/18 was above all five sampled rounds. Summed over the five rounds, four scenes improved with sheets and scene 3 did not (6 correct before, 5 after). For comparison, Astra 6.2 and Sol 6.2 gained +10.8 ± 6.1 and +8.9 ± 9.1 pp from a higher starting point over 20 rounds. [Astra and Sol 20-round study](../astra-sol-15/n20/README.md)

| Model | Scene boxes on a drive, of 54 | Median best-box IoU | Valid replies, of 75 | Median request time |
|---|---:|---:|---:|---:|
| Qwen3-VL 8B Instruct | 50.4 ± 4.3 | 0.915 | 74.2 | 22.1 s |
| Ministral 3 8B | 7.2 ± 2.9 | 0.243 | 72.2 | 26.1 s |
| MiniCPM-V 8B | 2.0 ± 1.2 | 0.098 | 60.8 | 11.9 s |

Ministral and MiniCPM-V rarely placed a box on the right drive, so almost no identity could be credited. In the greedy runs they mostly returned round-number boxes such as `[150, 200, 350, 400]`, or copied the prompt's example `[100, 200, 400, 500]`. Ministral had 14 invalid replies of 375: 9 used a catalog key outside A–D and 5 had invalid boxes. MiniCPM-V had 71 invalid replies, 52 of them cut off at the 1,536-token cap: at temperature 0.7 it often repeated detections until the limit. It also labeled empty positions in the three-sheet row photos (2.0 ± 1.0 of 4 kept clear). Qwen had 4 invalid boxes in 375 replies. All per-round values are in [results-by-round.csv](results-by-round.csv), means and SDs in [results-summary.csv](results-summary.csv).

**What five rounds measure.** They measure run-to-run variation on the same five scene photos. They do not show how results transfer to new scenes, which needs more distinct photos. The same limit applies to the Astra and Sol rounds.

## Box format

The kit asks for `bbox_1000` coordinates on a 0–1000 scale, with an example box in the prompt. That is Qwen's training format. Before the five rounds, a pilot ran Ministral and MiniCPM-V at temperature 0 on the five scenes, with the catalog alone and with three sheets (10 requests, 36 drive appearances per format). It tested three alternatives without example numbers: `box_2d` on 0–1000 (Mistral's recommended key), source pixels with the image size stated, and 0–1 fractions.

| Model | Format | Valid of 10 | Boxes on a drive, of 36 | Median best-box IoU |
|---|---|---:|---:|---:|
| Ministral 3 8B | original `bbox_1000` | 10 | 0 | 0.019 |
| | `box_2d` | 10 | 2 | 0.091 |
| | pixels | 10 | 1 | 0.142 |
| | **0–1 fractions (used)** | 10 | 5 | 0.206 |
| MiniCPM-V 8B | original `bbox_1000` | 10 | 1 | 0.027 |
| | **`box_2d` (used)** | 8 | 2 | 0.118 |
| | pixels | 6 | 0 | 0.000 |
| | 0–1 fractions | 3 | 1 | 0.000 |

Each model's five rounds used its best pilot format. Qwen kept the original format. Only the one coordinate sentence of the prompt changes. Boxes are converted to `bbox_1000`, clamped to the image, before the kit's unchanged scorer runs. Ministral's and MiniCPM-V's five rounds are therefore not directly comparable with their greedy runs. [Pilot results](pilot-box-formats.csv) · [Pilot runs](pilot)

## Setup

| | Qwen3-VL 8B Instruct | Ministral 3 8B | MiniCPM-V 8B |
|---|---|---|---|
| Ollama tag | `qwen3-vl:8b-instruct` | `ministral-3:8b` | `minicpm-v:8b` |
| Digest | `70e58e37beb1…` | `1922accd5827…` | `c92bfad01205…` |
| Weights | Q4_K_M, 6.4 GB | Q4_K_M, 6.2 GB | Q4_0, 4.9 GB |
| Box format | `bbox_1000` | 0–1 fractions | `box_2d` |

All runs used Ollama 0.40.21 on Windows, on an Intel Core Ultra X7 358H with Arc B390 graphics (driver 32.0.101.8724) and 16 GB of shared memory. `OLLAMA_IGPU_ENABLE=1` was set, since Ollama otherwise skips integrated GPUs. Each model was 100% in GPU memory, with an 8,192-token context and the model kept loaded. Requests used JSON mode and a 1,536-token cap, and ran serially in the plan's shuffled order. Round *n* used seed *n*. The rounds ran unattended from 01:25 to 08:52 PST on December 11, 2026. Full digests and hardware strings are in each model's `setup.json`.

## Files

- `runs/<model>/r1`–`r5`: the five sampled rounds.
- `runs/<model>/r0-greedy`: the earlier temperature-0 run, from the unmodified kit runner.
- Each run folder holds `run.json`, raw replies and per-request scores in `events/`, `summary.json`, `decisions.csv`, `paired.csv` and the terminal log. A log ending in `EXIT 1` means at least one reply failed validation. All 75 requests were still recorded.
- `runner/`: the kit runner with three added options, `--temperature`, `--sample-seed` and `--box-format`. Plan, truth, images and scoring are unchanged. [Diff against the kit](runner/runner.diff)
- `windows/`: the batch files and setup script used on the laptop, plus the chain's progress log.

The request files are omitted: they embed the photos as base64, about 19 MB per round. `rebuild_requests.py` recreates them and checks each against the `request_sha256` saved in its event. In the pilot logs, the local user path is replaced with `%USERPROFILE%`. Those logs end in a summary error because the pilot plan has no front-sheet condition. Their events are complete.

## Reproduce

Extract the portable kit, set `KIT` to its folder, and install `httpx` with Python 3.11 or newer. From this folder:

```sh
python rebuild_requests.py "$KIT/plan" runs/*/r* pilot/*-8b-*
python runner/drive_vlm_matrix.py matrix-rescore --plan "$KIT/plan" --run runs/qwen3vl-8b/r1 --out /tmp/qwen-r1-rescore
python analyze.py "$KIT/plan"
```

Rescoring reproduced `summary.json`, `decisions.csv` and `paired.csv` for sampled rounds of all three models, ignoring Windows line endings. To collect a new round against a local Ollama server:

```sh
python runner/drive_vlm_matrix.py matrix-run --plan "$KIT/plan" --out new-round \
  --model qwen3-vl:8b-instruct --endpoint http://127.0.0.1:11434/v1 --timeout 900 \
  --temperature 0.7 --sample-seed 6 --box-format orig
```
