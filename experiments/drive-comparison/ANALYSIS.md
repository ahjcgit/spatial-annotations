# When does a saved note land on the wrong drive?

On paired RayNeo photos, changing one catalog entry from “Blue WD” to “Blue WD 1 TB” reduced false Backup labels on an unfamiliar 250 GB WD from **7/8 to 0/8** for both Astra 6.2 and Sol 6.2. In the four scheduled photos showing both blue drives, this change also restored the note to the intended drive. These are repeated appearances of one physical pair. [December 8 summary](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/summary.csv) · [Matched photo inspector](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/drive-comparison.html)

[Fifteen further repeats per model on the December 10 paired protocol, including averages, standard deviations and raw replies](team-runs/astra-sol-15/README.md)

## What changed when the catalog named the capacity?

Each model saw the same 27 unmarked photos under both descriptions. No reference sheet accompanied either prompt. Four drives were registered. Two were unfamiliar, a white HGST and a blue WD resembling the registered Backup drive. The scorer matched boxes to the operator annotations at intersection over union of at least 0.50. A correct rejection required a matched box labeled “unknown.” [Prompt](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/prompt.txt) · [Ground truth and legibility](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/operator-truth.csv) · [Raw Codex replies by model and condition](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/codex-replay/events)

| Scheduled outcome | Astra, original → capacity | Sol, original → capacity |
|---|---:|---:|
| False Backup on unfamiliar WD | 7/8 → 0/8 | 7/8 → 0/8 |
| Backup exclusively on the registered WD when both were visible | 0/4 → 4/4 | 0/4 → 4/4 |
| Correct note on a registered drive | 34/36 → 36/36 | 33/36 → 35/36 |
| Correct “unknown” on unfamiliar HGST | 8/8 → 8/8 | 8/8 → 8/8 |

The four co-present photos distinguish two behaviors: suppressing notes everywhere and actually placing Backup on the registered drive alone. Both models achieved the latter on all four with the capacity description. The operator marked the unfamiliar WD’s capacity legible on all eight scheduled appearances. In the separate three additional scenes it was marked uncertain, and false Backup labels fell from 3/3 to 1/3 per model. Scene composition changed as well, so these three cases cannot isolate an effect of legibility. [Per-drive calls](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/decisions.csv) · [Additional-scene truth](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/additional-scenes/operator-truth.csv)

## What changed when the model saw reference sheets?

Every condition included the written catalog and the same target photo. The front sheet showed the four registered drives. The three-sheet condition also showed angled and back views. Each cell counts correct identity **and** note on the right drive across five whole scenes with 18 drive appearances. The separate 20 focal-position photos are excluded from this table. [Astra and Sol scores](codex-replay-summary.csv) · [Archived prompts, calls and scoring code](artifacts/codex-replay-evidence.zip) · [Open-model run comparison](team-runs/comparison.csv)

| Model | No sheet | Front sheet | Three sheets | Change from none to three |
|---|---:|---:|---:|---:|
| Astra 6.2 | 8/18 | 13/18 | 14/18 | +33 percentage points |
| Sol 6.2 | 8/18 | 13/18 | 13/18 | +28 points |
| Qwen3-VL 8B | 4/18 | 2/18 | 0/18 | −22 points |
| Qwen3-VL 2B | 6/18 | 0/18 | 1/18 | −28 points |
| Gemma 3 4B | 1/18 | 0/18 | 0/18 | −6 points |
| Gemma 3 12B | 1/18 | 0/18 | 0/18 | Inconclusive. Only 12/75 requests across the full run were valid. |

- **Note coverage.** Astra and Sol already located 18/18 drives without sheets. All notes they displayed in these conditions landed on the right drive. A front sheet elicited five additional correct notes from each model. The other two sheets added one more for Astra and none for Sol. [Per-case replies and matches](codex-replay.json)
- **Localization.** Qwen 8B went from 12/18 matched drives to 3/18 with three sheets. Its median valid whole-scene request time went from 12.0 s to 19.4 s. Qwen 2B’s decline persisted on the four scenes valid in both conditions, from 6/14 to 1/14 correct notes. The recorded boxes show a localization failure. They do not establish why it occurred. [Qwen 8B trace](../qwen-trace/full-run) · [Qwen 2B trace](team-runs/runs/qwen2b/full)
- **Run settings.** Astra and Sol used low reasoning effort and a prompt that allowed withholding. Qwen and Gemma were asked to choose a registered identity at temperature 0, seed 42 and up to 1,536 output tokens. Qwen 8B used BF16 on an NVIDIA L4. Qwen 2B and Gemma used Q4_K_M on an Intel i7 CPU. Within-model differences have the cleanest interpretation. [Settings, failures and raw-response provenance](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/vlm-all-runs.csv) · [Field guide](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/vlm-csv-guide.txt)
- **Gemma on the unfamiliar-drive test.** The December 8 prompt required upright source-pixel boxes. Gemma 3 4B produced 0/54 scorable replies. The 12B model produced 3/54 and located 0/6 drives across them. A failed reply gives no evidence of a correct rejection. [Gemma raw replies](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/gemma/events) · [Validation failures](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/results/gemma-failures.csv)

## Local VLM runs on December 10

In the local VLM runs, Qwen3.5 4B Q4_K_M placed **12/18 correct notes without sheets and 1/18 with three sheets**, a decline of 11 correct placements (61 percentage points). All ten replies were valid and the decline occurred on each of the five whole scenes. Matched boxes fell from 16/18 to 4/18. Gemma 3 4B located no drives in the valid replies and four of its five three-sheet replies failed validation. Neither model supplied a scorable pair on the eight unfamiliar-WD photos. The repeat extends the reference-sheet finding to a second Qwen model generation using the same physical scenes. It supplies no open-model estimate of the capacity effect. [Settings and denominators](team-runs/local-vlm-2026-12-10/README.md) · [Per-case scores](team-runs/local-vlm-2026-12-10/scores.csv) · [Exact replies](team-runs/local-vlm-2026-12-10/events)

## Contribution and limits

This paired pilot measures a practical failure for a wearable assistant: a real database note can appear on the wrong physical item even when the model sees both items. The combination of operator-confirmed identity, box matching, and note placement reveals whether an intervention helps distinguish a look-alike, increases willingness to label an already located drive, or harms localization. Earlier work already studies distinctive attributes for personalized recognition and distraction in multi-image inputs. Our evidence concerns note placement on these captured stills. [Das et al., ICCV 2025](https://openaccess.thecvf.com/content/ICCV2025/papers/Das_Training-Free_Personalization_via_Retrieval_and_Reasoning_on_Fingerprints_ICCV_2025_paper.pdf) · [Sharma et al., EMNLP Findings 2024](https://aclanthology.org/2024.findings-emnlp.312.pdf)

The December 3 study changed the reference sheets. December 8 changed the catalog text and introduced unfamiliar drives. To estimate their interaction, cross wording and sheet presence on the same unfamiliar-drive photos, then repeat with a second physical look-alike pair. Neither study measures continuous tracking or optical latency on the glasses.
