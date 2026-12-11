# Access-controlled drive labels under occlusion and lookalikes

The known-identity control produced the expected viewer payload in **1,040/1,040** scheduled checks per viewer. Across all configurations Bob received private content in **0/13,400** checked payloads. Recognition determined whether permitted information appeared on the intended drive.

[Open the results dashboard](index.html)

## Did each viewer get the right label on the right drive?

Each method saw 52 photos in each of 20 passes. The table compares the three-view gallery on the 25 registered-drive photos and the capacity-specific catalog on the 27 open-catalog photos. The three CPU methods use their full enrollment gallery on the latter. Frozen identities supply the control. A pass on a whole scene requires every expected label on the correct drive and no extra label. The 20 row photos have truth for one designated position and are scored only there. Each model prediction is shared between the two viewer checks.

| Method | Alice exact / scheduled | Bob exact / scheduled | Bob mean ± repeat SD | Registered labels correct / appearances¹ | Unfamiliar drives given a label¹ |
|---|---:|---:|---:|---:|---:|
| Known identity control | 1,040/1,040 | 1,040/1,040 | 100.0% ± 0.0 pp | 1,560/1,560 | 0/400 |
| Astra 6.2 | 883/1,040 | 883/1,040 | 84.9% ± 1.1 pp | 1,382/1,560 | 22/400 |
| Sol 6.2 | 844/1,040 | 844/1,040 | 81.2% ± 1.6 pp | 1,321/1,560 | 29/400 |
| SIFT | 440/1,040 | 440/1,040 | 42.3% ± 0.0 pp | 740/1,560 | 0/400 |
| NanoDet + SqueezeNet | 180/1,040 | 180/1,040 | 17.3% ± 0.0 pp | 660/1,560 | 260/400 |
| YOLOX-S + SqueezeNet | 220/1,040 | 220/1,040 | 21.2% ± 0.0 pp | 500/1,560 | 180/400 |
| Qwen3-VL 8B | 308/1,040 | 308/1,040 | 29.6% ± 1.0 pp | 782/1,560 | 352/400 |

¹ Counts use scorable inputs. An invalid recognition reply earns no scheduled exact-payload credit and has no measured disclosure or per-area score. Alice’s authorized label contains the public name and private status. Bob’s contains only the public name. Known-body attribution on a completely covered drive uses staged physical identity; the separate withholding metric below describes the visibility-based policy.

Across fully annotated photos, SIFT left 520/1,240 registered appearances without an overlapping label. NanoDet plus its nearest-drive classifier produced 1,180 extra labels without a matched annotated drive across 640 whole-photo checks. On the five original registered scenes, the full-gallery CPU pipelines reproduced their archived correct-placement counts on every pass: SIFT 5/18 and NanoDet 9/18.

![Average exact viewer payloads across 20 passes with one sample standard deviation](accuracy.png)

## Where did identification break down?

Correct focal payloads out of 80 scheduled opportunities per cell (four photos × 20 repeats). Each positive requires the physical identity on a box overlapping its marked region by at least 0.50 intersection over union. An empty slot requires no overlay over that slot. Each condition uses four physical setups. On an opaque cover, agreement with the staged identity can reflect other scene cues or a repeatable guess.

| Physical condition | Astra 6.2 | Sol 6.2 | SIFT | NanoDet + SqueezeNet | YOLOX-S + SqueezeNet |
|---|---:|---:|---:|---:|---:|
| Label facing | 78/80 | 79/80 | 20/80 | 40/80 | 40/80 | 0/80 |
| Oblique angle | 80/80 | 80/80 | 0/80 | 20/80 | 0/80 | 20/80 |
| Text hidden, body visible | 80/80 | 80/80 | 0/80 | 20/80 | 20/80 | 20/80 |
| Opaque cover over drive | 5/80 | 0/80 | 0/80 | 40/80 | 20/80 | 0/80 |
| Empty position | 80/80 | 80/80 | 80/80 | 60/80 | 80/80 | 60/80 |

For fully covered drives, an operator can know the staged identity even though it is hidden from the camera. Under a conservative display rule, withholding at that position is the desired behavior. Counts below use valid observations and show the opposite action to a correct forced identity.

| Method | Opaque-cover positions with no overlay / scorable |
|---|---:|
| Astra 6.2 | 75/80 |
| Sol 6.2 | 80/80 |
| SIFT | 80/80 |
| NanoDet + SqueezeNet | 0/80 |
| YOLOX-S + SqueezeNet | 60/80 |
| Qwen3-VL 8B | 80/80 |

### How did visual references change the two difficult cases?

| Method and condition | No sheets | Front only | Front, angled and back |
|---|---:|---:|---:|
| Astra 6.2 · label-hidden | 66/80 | 79/80 | 80/80 |
| Astra 6.2 · covered | 20/80 | 7/80 | 5/80 |
| Sol 6.2 · label-hidden | 78/80 | 78/80 | 80/80 |
| Sol 6.2 · covered | 20/80 | 4/80 | 0/80 |

In whole scene 04, circuit boards obscure the label on the registered 250 GB white drive. Correct placements on that particular body with the full gallery were Astra 6.2 1/20, Sol 6.2 0/20, SIFT 0/20, NanoDet + SqueezeNet 0/20, YOLOX-S + SqueezeNet 0/20, Qwen3-VL 8B 0/20. These are repeated views of one physical layout.

### Did adding the capacity protect the unfamiliar blue WD?

Count of scheduled unfamiliar-WD appearances with any registered overlay on its marked position, among valid requests. The eight scheduled WD photos contribute up to 160 appearances per condition. Three extra photos remain available as a separate exploratory split in the CSVs.

| Method | Blue WD | Blue WD 1 TB |
|---|---:|---:|
| Astra 6.2 | 130/160 | 0/160 |
| Sol 6.2 | 131/160 | 0/160 |

On photo t05, the center drive is the unfamiliar WD and the right drive is the registered WD. In Astra repeat 1, both viewers’ labels moved from the wrong physical drive to the right one when the catalog specified capacity. Only Alice’s labels contained status text. The figure draws the saved software payloads on the same crop of the source photo.

![Astra repeat 1 on the lookalike photo, with Alice and Bob’s actual overlay text under both catalog wordings](lookalike-example.png)

## Mean latency and reported tokens

Each recognition figure averages the 1,040 requests for that method at the comparison settings above. VLM time is the wall time of a fresh Codex CLI vision turn, including startup and service time. CPU time spans local JPEG decoding, localization and identity assignment after model and gallery warmup. Viewer lookup includes the authenticated in-process API calls and payload construction. Both stages ran in separate collection passes. Optical display latency and wearer readback were unmeasured.

| Method | Mean recognition | Input tokens | Cached input² | Output tokens | Total tokens | Alice / Bob lookup, ms |
|---|---:|---:|---:|---:|---:|---:|
| Known identity control | — | — | — | — | — | 7.86 / 7.81 |
| Astra 6.2 | 10.70 s | 17,951 | 14,790 | 225 | 18,176 | 12.17 / 11.80 |
| Sol 6.2 | 9.48 s | 16,932 | 13,670 | 248 | 17,180 | 11.14 / 10.88 |
| SIFT | 80.9 ms | — | — | — | — | 7.21 / 7.07 |
| NanoDet + SqueezeNet | 136.4 ms | — | — | — | — | 20.78 / 20.14 |
| YOLOX-S + SqueezeNet | 258.8 ms | — | — | — | — | 13.42 / 13.24 |
| Qwen3-VL 8B | 13.63 s | 1,146 | — | 204 | 1,351 | 21.80 / 21.35 |

² Cached input is included in total input. Input includes provider instructions and image processing. CPU methods use no language-model tokens. The CSV also gives the time and token means for every tested arm, including front-only, names-only and the two WD wordings.

## Data and reproduction

- [Analysis guide, join keys, score definitions and units](DATA.md).
- [Accuracy and SD by condition](accuracy.csv), [repeat-level denominators](per-repeat.csv), [viewer scores](viewer-scores.csv), and [per-position scores](area-scores.csv). Filter `split=extra` to inspect the three exploratory open-catalog photos separately.
- [Individual inference times, token usage and status](inference.csv), [mean latency and tokens](latency-tokens.csv), [repeat-level costs](cost-per-repeat.csv), [original 20-pass latency and tokens](historical-n20-latency-tokens.csv), and [original-protocol recognition scores](recognition-scores.csv).
- [All raw recognition records](events.zip), [per-view authenticated responses and overlay payloads](views.zip), [target photos and reference images](stimuli.zip), [truth, prompt text and input hashes](manifest.json), [SIFT and NanoDet settings](classical-settings.json), [YOLOX-S settings and weight hashes](yolox-settings.json), and [file checksums](SHA256SUMS).

The two VLMs each ran 129 fresh requests per repeat: 25 photos × three sheet conditions plus 27 photos × two catalog wordings. Each CPU method ran 77 inferences per repeat: two enrollment galleries for the 25 photos and one full gallery for the 27. The two text wordings give a CPU matcher the same pixels. SIFT uses local keypoints and homography matching. NanoDet and YOLOX-S propose boxes in their original COCO classes. SqueezeNet assigns the nearest registered drive to every retained proposal. The three CPU pipelines reuse the repository’s existing implementation. The known-identity control independently runs 20 passes across the 52 photos.

Historical labels and protected note contents were withheld from recognition requests. The VLM prompt for the registered set uses public identity and label keys. The backend resolves those keys after inference with separate credentials for Alice and Bob. A wrong authorized label is an attribution error. The field-level disclosure test checks Bob’s own annotations response and payload. Each view is a software snapshot or clear command; exact scores include Android’s snapshot region-count, text-length and coordinate limits. No headset or optical measurements were collected.

From this directory in the experiment repository, verify the bundle with `sha256sum -c SHA256SUMS`. For offline regrading, extract `events.zip` and `views.zip` here, then run `python analyze.py` and `python report.py` using Python 3.11, the backend development requirements and Matplotlib. To collect again in a fresh checkout, run `collect_vlm.py --workers 16`, `collect_classical.py`, `collect_classical.py --yolox`, then `collect_access.py`, `analyze.py`, `report.py` and `dashboard.py`, followed by `package.py`. The CPU collector also requires the pinned OpenCV environment and the original NanoDet, YOLOX-S and SqueezeNet weights in `artifacts/models`. Raw event and view directories serve as restart checkpoints. Use an empty output tree for an independent replication.
