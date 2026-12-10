# Paired drive repeats on Whitebinder

Two open vision models on Whitebinder’s Ollama 0.40.21 endpoint saw the same images under paired conditions. The models were already installed. Gemma 3 used the same 4B weight digest as the earlier CPU run. Qwen3.5 4B is a new model in this study and differs from both earlier Qwen3-VL models. [Gemma tag and GPU snapshot](gemma3-latest-runtime.json) · [Qwen tag and GPU snapshot](qwen3.5-4b-runtime.json)

## Results

Qwen3.5 4B placed the right note on **12/18 drives without sheets and 1/18 with three sheets**. It scored lower on every one of the five scenes. Its box matches fell from **16/18 to 4/18**. All ten replies passed validation. This is a paired comparison within one model on five photos.

| Whole-scene model | Valid replies, no sheets / three sheets | Correct note and identity among scorable appearances, no sheets / three sheets |
|---|---:|---:|
| Qwen3.5 4B | 5/5 / 5/5 | 12/18 / 1/18 |
| Gemma 3 4B | 5/5 / 1/5 | 0/18 / 0/3 |

Four Gemma three-sheet replies supplied an unknown catalog label. The only scene valid in both conditions had three drives and zero correct notes in either condition. For comparison with the original scheduled-denominator metric, Gemma delivered zero correct notes across the 18 planned appearances in each condition.

On the unfamiliar WD, **0/16 replies per model were scorable** across both catalog wordings. Gemma returned 15 invalid boxes and one incomplete reply. Qwen omitted the required `box` field in 11 replies and returned an invalid box in five. No paired estimate of the effect of adding “1 TB” is available for either model. All 52 requests received model replies. No inference retry or coordinate reinterpretation was used. [All 52 case scores and failure reasons](scores.csv)

## What was repeated?

- **Registered drives and sheets.** All five December 3 whole scenes under two conditions, the written names and target photo alone, or the same names and target photo preceded by front, angled and back reference sheets. A correct note requires the correct identity and catalog note on a box matching the drive at IoU ≥ 0.50. The published closed-set scorer expects left, top, right, bottom coordinates on a 0–1000 scale. [Original portable plan, prompt, truth and scorer](../../artifacts/drive-vlm-portable.zip)
- **Unfamiliar WD and catalog wording.** The eight scheduled December 8 scenes containing the 250 GB WD, selected using operator truth before inference. Each appeared once with “Blue WD” and once with “Blue WD 1 TB.” These are the same target photos and prompts as the primary WD comparison. The scorer expects source-pixel coordinates in the 480 × 640 photo. An invalid box invalidates the reply. [Original prompt](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/prompt.txt) · [Ground truth](../../../context-labels/viewpoint-study/2026-12-08-unregistered-drives/operator-truth.csv)

## Run settings and evidence

Both models used Q4_K_M weights, temperature 0, seed 42, JSON output, and a 1,536-token generation cap. The sheet test requested an 8,192-token context, the capacity test 4,096. Qwen’s thinking mode was disabled. Calls were serial in the same shuffled order for each model. The native Ollama transport and GPU differ from parts of the original benchmark. Each Ollama residency snapshot reports the entire loaded model allocation in VRAM, approximately 2.83 GiB for Gemma and 3.13 GiB for Qwen at the time sampled.

[Per-case scores](scores.csv) · [Gemma replies](events/gemma3-latest) · [Qwen replies](events/qwen3.5-4b) · [Inference runner](repeat.py) · [Offline verification](score_saved.py)

From this folder, run `python3.11 score_saved.py` with `httpx` installed to reproduce the CSV offline. It checks model digests, prompt text, ordered image hashes, validation status, and scores against the saved responses. `python3.11 repeat.py` uses Whitebinder and resumes missing events. To collect an independent repeat, pass the same new directory with `--output /path/to/new-run` to both scripts. The earlier cross-study CSVs describe the pre-Whitebinder runs.
