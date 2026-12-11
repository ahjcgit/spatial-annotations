# Do the glasses show the right drive information to the current wearer?

[Launch the interactive browser experiment](WEB.md) · [Install the glasses app](GLASSES.md) · [Browse experiment data](stress-20/README.md)

**Primary deliverable:** on the same captured scene, Alice sees every registered drive’s name and private status on the correct drive. Bob sees the same names in the same places. An unfamiliar drive receives no saved label. Switching from Alice to Bob must clear Alice’s previous labels before handoff.

**Software pilot:** 24/24 scheduled viewer–scene trials passed. Alice received the correct name and status on 40/40 registered appearances. Bob received the correct name alone on 40/40, with private content in 0/12 Bob API-response and display-payload pairs. The unfamiliar drive received no overlay on 4/4 appearances. There are six distinct photos. Physical display and readback are pending (0/24 wearer trials collected). [Counts and denominators](pilot/summary.json) · [Pilot evidence, one JSON record per view](pilot/trials.jsonl)

| Registered drive | Alice, study administrator | Bob, names-only viewer |
|---|---|---|
| Blue WD 1 TB | Blue WD 1 TB · Backup | Blue WD 1 TB |
| Black Seagate 2 TB | Black Seagate 2 TB · Archive | Black Seagate 2 TB |
| White Seagate 250 GB | White Seagate 250 GB · Dead | White Seagate 250 GB |
| White Seagate 500 GB | White Seagate 500 GB · Formatted | White Seagate 500 GB |

“Dead” is the existing catalog’s term for a broken drive. Alice administers this study’s four records by owning them and authoring their private notes. Both accounts use the application’s existing authentication, public object-name lookup and server-side annotation permissions. The experiment runs on a trusted lab host. An operator assigns the signed-in session to the designated wearer. The shared headset is a display, with no biometric authentication.

[52-photo access-control stress experiment, latency, token counts and analysis data](stress-20/README.md) · [Results dashboard with YOLOX-S comparison](stress-20/index.html)

[Install the Android app and capture a new labeled photo on the glasses](GLASSES.md)

## Run the experiment

From the application repository root, with Python 3.11 and the backend development requirements installed:

```bash
.venv/bin/python experiments/access-controlled-drives/run.py --out artifacts/access/software-01
```

Each run needs a fresh output directory. It creates a disposable database and two independently authenticated sessions. For each visible registered instance, the runner resolves its marker ID to a backend object, requests annotations with the current viewer’s token, and constructs the same image-hash-bound spatial payload used for Android. The viewer’s role is used by the scorer to predict the answer. The payload builder itself takes the API’s returned fields. Audit records stay with the experimenter and contain no account passwords or bearer tokens.

The five December 3 scenes include all four drives, swapped positions, similar white drives, and one obscured label. December 8 photo t05 adds a lookalike 250 GB blue drive alongside the registered blue WD. Identities and positions come from the frozen operator record in both arms. This tests database attribution and wearer permissions under known identity. The primary setup makes no measurement of automatic recognition. [Five scenes and confirmations](../context-labels/viewpoint-study/2026-12-03-four-drives/README.md) · [Lookalike photo truth](../context-labels/viewpoint-study/2026-12-08-unregistered-drives/operator-truth.csv)

### Collect the physical glasses evidence

Build the debug snapshot viewer from this revision. With the lab RayNeo authorized over USB, substitute its serial below. Use a trusted operator terminal for both setup and evidence. Keep the answer key out of the wearers’ view.

```bash
source scripts/dev_env.sh
android/gradlew -p android -PpresentationDemo=true assembleDebug
adb -s YOUR_SERIAL install -r android/app/build/outputs/apk/debug/app-debug.apk
.venv/bin/python experiments/access-controlled-drives/run.py --serial YOUR_SERIAL --out artifacts/access/rayneo-01
```

1. Keep the two wearers and the same six source photos for both blocks. Each photo appears once per user per block. The first viewer alternates across scenes and reverses in block two, giving six Alice→Bob and six Bob→Alice within-scene handoffs.
2. The runner clears the glasses, checks a fresh Android frame-commit receipt and saves a screenshot before prompting the operator to hand them over. Ask the incoming wearer to read any remaining drive label. A stale label fails the handoff and stops collection.
3. The host resolves the new viewer’s authorized labels, sends only those labels and the photo, and checks the committed frame’s request ID, photo hash and box/text list. It saves the screenshot. Ask the wearer to read each overlay verbatim at the prompted position, including any extra text. Record an empty line for no overlay and “unreadable” for illegible text. The runner clears the display again at trial end.
4. Review both eyes in the screenshots for clipping, overlapping tags or a tag pointing to another body. Keep the screenshot, Android receipt and wearer report together. A receipt measures software commitment. The wearer’s independent readback supplies the optical evidence. This experiment displays boxes on a captured still; a moving world-anchored overlay would require a separate test.

### Decision rule

Run `.venv/bin/python experiments/access-controlled-drives/summarize.py artifacts/access/rayneo-01` to tally software, Android and wearer outcomes separately. The primary physical criterion is **24/24 scheduled views** with exact label-to-drive attribution, the committed clear frame, a clean wearer handoff and exact readback with no extra labels. Report **private disclosures / 12 scheduled Bob views**, **correct registered overlays / 40 appearances per viewer**, and **spurious overlays / 4 unfamiliar-drive appearances**. Report incomplete, uncollected and unreadable outcomes explicitly. Any Bob disclosure fails the privacy criterion even if overall accuracy is high. Reviewers should retain interrupted-run records and use a new directory for subsequent attempts. These deterministic replays test this fixture, not the prevalence of privacy failures in other settings.

## Stretch goal: identity when physical evidence is ambiguous

Replace only the fixed identity input with a candidate drive and box from QR, an appearance baseline, or a VLM. Keep authentication, the note query, the two viewer orders and the display scorer fixed. Give the model images and public identifying features only. Resolve private contents after identity selection. Compare correct identity, abstentions, false assignments to lookalikes, and end-to-end viewer-specific overlays by scene and visibility. Use a separately scored focal-position block for label hidden, opaque cover and empty slots. Historical VLM runs studied recognition and note attribution without viewer permissions. [VLM protocol coverage and 20-repeat results](../drive-comparison/team-runs/astra-sol-15/n20/README.md)
