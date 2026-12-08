# Four-drive identity study · December 3, 2026

The RayNeo X3 Pro captured four enrolled hard drives in five practice takes, twenty held-out row takes, and five random-placement scenes. In the random scenes the conversational image review assigned the correct identity at 17 of 18 operator-confirmed drive positions. It withheld the identity of one visible drive whose label was covered. All 17 assigned identities were confirmed, including a tentative prediction in scene 05. The wearer saw these labels on the captured stills.

| Scene | Visible drives | Correct identities shown | Withheld | Local model boxes | Local boxes matched at IoU ≥ 0.50 |
|---|---:|---:|---:|---:|---:|
| 01 | 4 | 4 | 0 | 5 | 0 |
| 02 | 3 | 3 | 0 | 5 | 0 |
| 03 | 4 | 4 | 0 | 5 | 0 |
| 04 | 3 | 2 | 1 | 6 | 1 |
| 05 | 4 | 4 | 0 | 6 | 0 |

The separate local Qwen3-VL-2B-Instruct replay produced 27 boxes. One overlapped a review box by at least 0.50 intersection over union and it had the wrong identity. Matching uses source-pixel coordinates and pairs boxes in descending overlap order, at most once per box. The operator confirmed positions and identities; the conversational reviewer estimated the box edges. These five scenes share one operator and one four-drive gallery. [Per-scene results and timings](scene-results.csv)

The five completed local requests used 3,430 input and 2,022 output tokens. Median prompt processing plus generation was 24.818 s. Scene 05 required a retry after an interrupted request; its measured response used a cached prompt. Scene 01 measures saved-image replay to display acknowledgement. Scenes 02–05 measure capture start to acknowledgement of the conversational overlay, while local inference ran separately. Optical latency was unmeasured.

## Evidence

- [Registry](registry.csv) and [enrollment captures](enrollment/raw) identify A as blue WD, B as black 2 TB Seagate, C as white 250 GB Seagate and D as white 500 GB Seagate. Each split contains the same 12 reference crops.
- [Practice](development) and [held-out row collection](evaluation) contain the images, focal boxes, truth labels, schedules, raw attempts and seals. The row set has four takes per condition across label facing, oblique, label hidden, absent and covered. Blinded row scoring remains pending.
- [Random-placement scenes](random-placement/raw) contain the original frames, initial visual cues and boxes, and subsequent operator confirmations. Scene 02 leaves the unseen drive’s physical state unspecified. In scene 04 the operator confirmed that the 250 GB drive’s label was obscured and the 500 GB drive was outside the frame.
- [Scene 01 display analysis](scene01-display-analysis) contains the standalone HTML report, VLM request and response, token and timing records, SQLite inventory, display captures and offline viewer. For scenes 02–05, the equivalent request, response, timing and overlay records are in each capture directory. Original images and notes include setup shots, retakes and framing deviations.
- The full scene 01 report opens locally in a browser after cloning. [Open the report](scene01-display-analysis/report.html)

## Verify and analyze

From this directory, run `sha256sum --quiet -c SHA256SUMS` to verify every archived file. Run `python3 summarize_scenes.py | diff - scene-results.csv` to reproduce the results CSV. The script verifies the binding between each source image, model input, initial review and operator confirmation. The earlier scene 01 checkpoint remains available in Git at `962ffb6`.
