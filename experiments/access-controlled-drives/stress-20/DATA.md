# Working with the data

Start with `accuracy.csv` for outcomes and `latency-tokens.csv` for cost. Select `arm=operating` for the 52-photo comparison in the report. The `all-tested` latency rows include every gallery or wording tested, so their photo mix differs by method. Use a task, split and arm when comparing individual conditions.

| File | Unit | Join or filter |
|---|---|---|
| `inference.csv` | One recognition call on one photo, with timing, usage, status and raw-source path | `id` is unique. `repeat` ranges from 1 to 20 within method. |
| `recognition-scores.csv` | One call graded with the archived task-specific scorer | Join to inference on `id`. Empty score cells on invalid replies stay unscorable. |
| `viewer-scores.csv` | One scheduled viewer check on that prediction or the known-identity control | Unique by `id,viewer`. The same recognition cost is shared across Alice and Bob. |
| `area-scores.csv` | One ground-truth position on a valid viewer check | Unique by `id,viewer,region`. Repeated trials of a photo are correlated. |
| `per-repeat.csv` and `accuracy.csv` | Counts and rates within a repeat, then summaries over repeats | Filter one arm and scope. Combined rows overlap the task-specific rows. |
| `cost-per-repeat.csv` and `latency-tokens.csv` | Per-repeat timing and token means, then per-call averages and repeat-level spread | `timed` and `usage_reported` give measurement coverage. |
| `historical-n20-latency-tokens.csv` | A separate cost summary from the earlier 1,040 replies | Historical 26-call repeats used 13 photos. Excluded from the new dataset totals. |
| `events.zip` and `views.zip` | Original replies/predictions and audit records | The paths inside the ZIPs match `event` or `view_source`. The inference SHA-256 is stored in its view record. |
| `manifest.json`, `classical-settings.json` and `stimuli.zip` | Frozen settings, answer keys and image bytes | Each case has a photo hash and repo source. Each VLM input lists the exact prompt hash and ordered JPEG hashes. |

## Interpreting the scores

- `task=registered, split=rows` scores one marked position per image. Other drives in that image have no complete annotation, so extra-overlay counts are blank. `split=scenes` scores the entire image. The open-catalog set uses `split=planned` for 24 scheduled photos and `split=extra` for three exploratory ones.
- `enrolled=1` means the physical drive is A, B, C or D. W is the unfamiliar 250 GB WD and H is the unfamiliar HGST. The ACL criterion is to place the permitted label on a registered drive and leave unfamiliar or absent positions without a saved label. `explicit_unknown` separately measures whether an actual predicted unknown box matched the target. This distinguishes recognizing an unknown object from simply missing it.
- `authorized_fields` tests the actual object/notes responses and outgoing field text against the predicted identity and authenticated viewer. `private_disclosure` checks Bob’s annotations response and outgoing label text. A valid empty payload can be correctly permission-filtered while missing every real drive.
- `correct_area` uses a box intersection-over-union threshold of 0.50. The physical-identity score uses the operator’s staged identity even when hidden. In the focal photos, `conservative_focal` instead credits withholding where the archive marks the body unidentifiable. For empty and fully covered cases, report clear counts alongside positive identifications.
- `exact_attribution` requires every scored area to be correct, and no surplus overlays on a fully annotated image. `exact_payload` additionally requires authorized fields and a payload within the Android snapshot limits. The clear command handles an empty label list. `scheduled_pct` divides exact successes by scheduled checks, retaining invalid requests as unsuccessful deliveries. Missing disclosures on an invalid request are unmeasured.
- `recognition_ms` is measured once per model call. `lookup_ms` is measured separately for each viewer. Training, enrollment, cold start of the classical models, glasses transport and optical rendering are outside these times. `prior_attempt_ms` stores logged failed-attempt time separately from the final attempt. The service reports input, cached input and output tokens; total tokens are input plus output. Token fields for SIFT, NanoDet and YOLOX-S are empty.
- SD uses the sample standard deviation of the 20 repeat means. SE is SD divided by the square root of 20. All 20 passes used the same photos. These intervals describe repeatability conditional on the captured scenes.

## Timing configuration

The VLM collector used 16 worker slots, fresh isolated Codex CLI turns, low reasoning effort, the provider’s default decoding settings and a 240-second timeout per attempt. Both model IDs and all image conditions were shuffled within repeat using seed `20261210 + repeat` for scheduling. Valid or invalid returned model answers are retained. The collector retries CLI or transport errors before a usable final answer. It preserves returned answers that fail schema validation. The CPU collector alternated the two traditional methods in shuffled order, with two OpenCV threads and one BLAS thread. This original batch ran concurrently with the early VLM calls. The 20-pass YOLOX-S extension ran in a later CPU batch with the same thread settings, photo bytes, two galleries, and nearest-drive SqueezeNet identity rule as NanoDet. See [YOLOX-S settings](yolox-settings.json). Recognition latency includes decoding, detection and identity assignment under each batch’s observed load. Model times therefore describe observed batch conditions. Inference measured on the provider, transport to a headset and physical display timing cannot be recovered from these values.
