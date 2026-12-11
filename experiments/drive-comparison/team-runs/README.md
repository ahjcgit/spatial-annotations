# Four-drive VLM team results

[Local Qwen stress comparison · 17 matched passes across 52 photos](qwen-stress-20/README.md)

[Analysis of note placement, reference sheets, and unfamiliar drives](../ANALYSIS.md) · [Local VLM runs](local-vlm-2026-12-10/README.md) · [15 paired repeats per model on Astra 6.2 and Sol 6.2](astra-sol-15/README.md) · [Five sampled rounds of three local VLMs on a laptop GPU](local-vlm-gpu-n5-2026-12-11/README.md)

**December 11 laptop GPU rounds.** Qwen3-VL 8B Instruct, Ministral 3 8B and MiniCPM-V 8B each repeated the full 75-request plan five times at temperature 0.7 on an Intel Arc B390. With three sheets, Qwen placed the correct note on 12.0 ± 0.7 of 18 scene drives, against 5.0 ± 0.7 with the catalog alone. The other two models rarely boxed the right drive. [Results, runs and runner changes](local-vlm-gpu-n5-2026-12-11/README.md)

The four full runs used the same 75-request plan, scoring rules, written catalog and target photos. Only the reference condition changed within a model. Each condition contains five complete scenes with 18 drive appearances, plus 20 separate photos with one scored position each. Three local smoke runs add 18 requests, all valid. The full-run aggregate contains 300 attempts and 233 valid replies. [Comparison CSV](comparison.csv) · [Downloadable experiment kit](../artifacts/drive-vlm-portable.zip)

| Full run | Hardware and runtime | Valid replies | Correct scene overlays out of 18, target only / front / three sheets | Correct focal actions out of 20, same order |
|---|---|---:|---:|---:|
| [Qwen3-VL 8B Instruct](../../qwen-trace/full-run) | NVIDIA L4, vLLM, BF16 | 75/75 | 4 / 2 / 0 | 6 / 3 / 5 |
| [Qwen3-VL 2B Instruct](runs/qwen2b/full) | Intel i7-10700 CPU, Ollama, Q4_K_M | 73/75 | 6 / 0 / 1 | 5 / 5 / 5 |
| [Gemma 3 4B](runs/gemma4b/full) | Same CPU and Ollama configuration | 73/75 | 1 / 0 / 0 | 4 / 4 / 4 |
| [Gemma 3 12B](runs/gemma12b/full) | Same CPU and Ollama configuration | 12/75 | 1 / 0 / 0 | 0 / 0 / 1 |

**Gemma 3 12B had an incomplete collection.** Its full run recorded one timeout, one server disconnect and 61 connection refusals. The scorer assigns zero to failed attempts. The resulting counts measure what the run delivered and cannot establish this model’s ability to identify drives. Qwen 2B had one invalid alias and one incomplete completion. Gemma 4B had two invalid boxes.

### Evidence and attribution

- **Qwen 8B.** `thainguyen16` contributed the original 75-request vLLM trace. The aggregate includes it once. [Contributor commit](https://github.com/ahjcgit/spatial-annotations/commit/171134f50b52c6845287465fb03acf042fefa116)
- **Three local runs.** The December 6 batch used Ollama 0.40.21. Each model directory contains smoke and full plans’ outputs, setup metadata with the model digest, terminal logs, exact requests, event records, per-case decisions, paired differences and summaries. Each event stores the raw reply when the backend returned one. [Run directories](runs)
- **Interactive dashboard.** In a local checkout, open `dashboard/overnight.html` in a browser for the condition-by-condition comparison. The dashboard also links to the Qwen 8B photo inspector. [Dashboard files](dashboard)
- **Historical evidence.** The original archive includes the operator-confirmed scene identities, focal-row answers and additional model replays. The December 5 Astra and Sol runs used an earlier prompt that allowed withholding. Their scores are available separately. [Field capture archive](../../context-labels/viewpoint-study/2026-12-03-four-drives) · [Earlier results](../README.md) · [Codex replay evidence](../artifacts/codex-replay-evidence.zip)

### Reproduce the comparison

Extract the portable kit and install its `requirements.txt` with Python 3.11 or newer. Run the following from this `team-runs` directory, with `KIT` set to the extracted folder. The runner checks the plan hashes and scoring version before combining summaries.

```sh
python "$KIT/drive_vlm_matrix.py" matrix-compare \
  ../../qwen-trace/full-run runs/qwen2b/full runs/gemma4b/full runs/gemma12b/full \
  > /tmp/four-drive-comparison.csv
cmp comparison.csv /tmp/four-drive-comparison.csv
```

To re-score a single run from its saved predictions, use a fresh output directory. Use `$KIT/smoke-plan` for a smoke run. All seven runs reproduced their original summary, decisions and paired CSV files byte-for-byte during publication.

```sh
python "$KIT/drive_vlm_matrix.py" matrix-rescore --plan "$KIT/plan" \
  --run runs/qwen2b/full --out /tmp/qwen2b-rescore
```
