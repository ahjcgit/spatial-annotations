# Capture and display drive labels on RayNeo

Connect the USB-debugging-enabled glasses to the lab computer, unlock them and approve its ADB fingerprint. From the application repository run:

```bash
./experiments/access-controlled-drives/glasses.sh
```

The command verifies and installs the [prebuilt Android lab APK](drive-labels-lab.apk), seeds four drives in a dedicated database, connects the glasses to the computer with ADB reverse and opens the wearer sign-in screen. It reuses the same markers and accounts on later launches. Keep the cable connected and the backend running. If multiple Android devices are attached, pass the glasses’ serial as the first argument. Host prerequisites are Android platform-tools and either `uv` or Python 3.11+ with venv and pip. The first dependency installation needs internet access. The prebuilt APK requires Android 8.0+ and a Camera2 camera. It uses an ordinary side-by-side Android view and requires no Mercury SDK or model download.

1. Open `artifacts/live-drive-study/accounts.json` **on the operator computer** for the generated Alice and Bob credentials. On the glasses, sign in as the current wearer. An attached keyboard or the device’s input controls can enter the credentials. For manual launch, open **Spatial Notes → Drive labels · camera experiment**. The USB setup fills the server address automatically.
2. For the primary experiment, attach the generated marker images from `artifacts/live-drive-study/markers/` to their drives. A is the blue WD 1 TB, B the black Seagate 2 TB, C the white Seagate 250 GB and D the white Seagate 500 GB. Aim at a marker and choose **Scan QR**. Both eyes show the frozen color photo, with the authorized label anchored at the marker. On drive A, Alice should see “Blue WD 1 TB · Backup.”
3. Choose **Switch wearer** before handing over the glasses. The previous frame clears and the incoming wearer signs in. Bob should see “Blue WD 1 TB” on the same drive. An unknown marker or an empty scene should show the new photo without a label. Leaving the capture screen also clears the photo and study session.
4. Choose **Appearance** to try an unmarked drive. This option uses SIFT against the same twelve enrollment images as the stress experiment. Boxes cover the matched drive region. Lookalikes and hidden labels can produce missed or incorrect matches. Use the QR condition to test permissions with a known identity.
5. For the formal 24-view experiment, use the [paired trial runner and wearer-readback procedure](README.md#collect-the-physical-glasses-evidence). Live captures are exploratory and do not count toward those archived trials.

The Android app captures and rotates a color frame, uploads a JPEG to the lab computer, and verifies the SHA-256 in the inference reply. The recognizer returns marker IDs and coordinates. The app retrieves the object name and authorized notes using the current wearer’s authenticated session, then draws both eye views from the same frame. All image and label state in the live screen is transient. The fixture database, passwords and printable markers stay under the ignored `artifacts/` directory. To host the backend without installing a device, run `python experiments/access-controlled-drives/live.py` with the backend development and vision requirements installed. The service uses port 8127; pass `--port` to select another port. A second launcher can attach another device to the running study.

## Verification

The Android API 30 emulator exercised the installed APK using Camera2 and a virtual camera with controlled images. Both eye views drew Alice’s name plus private note and Bob’s name alone. The switch cleared Alice’s result. An unfamiliar QR and blank images yielded empty overlays. Both wearers’ unmarked enrollment-photo captures matched by SIFT and displayed the corresponding authorized fields. This positive appearance check used a known reference photo. The [seven saved capture checks and installed APK hash](live-emulator-check.json) document the software result. The separate USB-headset test still requires physical camera focus, temple input, optical readability, and wearer readback on the actual RayNeo.

The emulator check is reproducible with [the check script](check_live_camera.py) and [the prepared emulator setup](../../docs/TESTING.md#reproduce-the-prepared-headless-emulator). Configure the AVD back camera with `imagefile:PATH` in a writable shared directory and install the lab APK. From the repo root:

```bash
source scripts/dev_env.sh
python experiments/access-controlled-drives/check_live_camera.py \
  --serial emulator-5554 --camera-file PATH --state artifacts/live-drive-study
```

The check requires the device-test dependencies in `scripts/requirements-device.txt`. To rebuild the APK with JDK 17 and Android SDK 35, run `android/gradlew -p android -PpresentationDemo=true assembleDebug testDebugUnitTest`. The lab package ID is `org.spatial.annotations.branchdemo`. A device running an older copy signed by another development key may reject the update; retain any lab data on that device before choosing whether to replace it.
