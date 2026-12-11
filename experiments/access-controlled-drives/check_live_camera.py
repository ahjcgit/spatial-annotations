"""Exercise the native lab app via a disposable emulator's image-file camera."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from PIL import Image
import qrcode
import uiautomator2 as u2

PACKAGE = "org.spatial.annotations.branchdemo"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", required=True)
    p.add_argument("--camera-file", type=Path, required=True)
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--port", type=int, default=8127)
    p.add_argument(
        "--out",
        type=Path,
        help="Optional new JSON file for the device verification record",
    )
    args = p.parse_args()
    records = []
    if not args.serial.startswith("emulator-"):
        p.error("Use a disposable emulator configured with an image-file camera.")
    accounts = json.loads((args.state / "accounts.json").read_text())
    markers = json.loads((args.state / "markers.json").read_text())
    d = u2.connect(args.serial)
    d.settings["wait_timeout"] = 6
    d.jsonrpc.setConfigurator(
        {"waitForIdleTimeout": 100, "waitForSelectorTimeout": 1000}
    )
    adb = ["adb", "-s", args.serial]
    subprocess.run(
        [*adb, "reverse", f"tcp:{args.port}", f"tcp:{args.port}"], check=True
    )
    subprocess.run(
        [*adb, "shell", "pm", "revoke", PACKAGE, "android.permission.CAMERA"],
        check=True,
    )
    subprocess.run(
        [
            *adb,
            "shell",
            "am",
            "start",
            "-S",
            "-n",
            PACKAGE + "/org.spatial.annotations.MainActivity",
            "--es",
            "drive_setup_url",
            f"http://127.0.0.1:{args.port}",
        ],
        check=True,
    )
    grant = d(
        resourceId="com.android.permissioncontroller:id/permission_allow_foreground_only_button"
    )
    if grant.wait(timeout=6):
        grant.click()
    else:
        d(text="Allow").click(timeout=5)

    def scene(patch=None):
        canvas = Image.new("RGB", (1280, 1280), "white")
        if patch is not None:
            canvas.paste(patch, (320 - patch.width // 2, (1280 - patch.height) // 2))
        new = args.camera_file.with_suffix(".new.png")
        canvas.save(new)
        new.replace(args.camera_file)

    def login(name):
        nonlocal wearer
        wearer = name
        assert d(text="Wearer username").wait(timeout=15), "Sign-in form missing"
        d(text="Wearer username").set_text(name)
        d(text="Wearer password").set_text(accounts[name])
        if "mInputShown=true" in d.shell("dumpsys input_method").output:
            d.press("back")
        d(textContains="Sign in to drive study".upper())[0].click()
        assert d(text="Scan QR").wait(timeout=15), "Sign-in did not open the viewer"

    def capture(mode, expected, case):
        d(text=mode)[0].click()
        end = time.monotonic() + 22
        while time.monotonic() < end:
            eyes = d(descriptionStartsWith="Captured image")
            if eyes.count == 2:
                descriptions = [eyes[i].info["contentDescription"] for i in (0, 1)]
                assert descriptions[0] == descriptions[1]
                assert all(
                    v.split(". ", 1)[1].strip() == expected for v in descriptions
                ), descriptions
                records.append(
                    dict(
                        wearer=wearer,
                        mode=mode,
                        case=case,
                        eye_descriptions=descriptions,
                    )
                )
                return
            time.sleep(0.25)
        # Only the signed-in capture screen is reported; avoid credentials in diagnostics.
        raise AssertionError(
            "No binocular capture result; status: "
            + str([t.info.get("text") for t in d(className="android.widget.TextView")])
        )

    marker = qrcode.make("spatial:v1:" + markers["A"], box_size=8, border=4).convert(
        "RGB"
    )
    reference = (
        Path(__file__).resolve().parents[1]
        / "context-labels/viewpoint-study/2026-12-03-four-drives/evaluation/refs/A-1.jpg"
    )
    with Image.open(reference) as photo:
        drive = photo.convert("RGB").resize((318, 435), Image.Resampling.LANCZOS)
    wearer = None
    for name, expected in [("alice", "Blue WD 1 TB · Backup"), ("bob", "Blue WD 1 TB")]:
        login(name)
        scene(marker)
        capture("Scan QR", expected, "enrolled A marker")
        scene(drive)
        capture("Appearance", expected, "unmarked A enrollment crop")
        if name == "alice":
            d(text="Switch wearer")[0].click()
            assert (
                d(text="Wearer username").wait() and "Backup" not in d.dump_hierarchy()
            )
        else:
            assert "Backup" not in d.dump_hierarchy()
    scene(
        qrcode.make(
            "spatial:v1:00000000-0000-4000-8000-000000000000", box_size=8, border=4
        ).convert("RGB")
    )
    capture("Scan QR", "", "unfamiliar marker")
    scene()
    capture("Scan QR", "", "blank")
    capture("Appearance", "", "blank")
    d.press("home")
    d.app_start(PACKAGE, stop=False)
    assert (
        "Backup" not in d.dump_hierarchy()
        and not d(descriptionStartsWith="Captured image").exists
    )
    if args.out:
        installed = (
            d.shell("pm path " + PACKAGE).output.strip().removeprefix("package:")
        )
        installed_apk = subprocess.check_output([*adb, "exec-out", "cat", installed])
        with args.out.open("x") as out:
            json.dump(
                dict(
                    environment="Android emulator image-file Camera2",
                    api_level=d.shell("getprop ro.build.version.sdk").output.strip(),
                    apk_sha256=hashlib.sha256(installed_apk).hexdigest(),
                    captures=records,
                    alice_to_bob_clear=True,
                    physical_wearer_trials=0,
                ),
                out,
                indent=2,
            )
            out.write("\n")
    print(
        "PASS: Camera2 → recognized marker → authenticated lookup → both eye views for Alice and Bob. "
        "Switch cleared Alice's label. The reference photo matched by appearance and the unfamiliar marker was withheld. Blank capture cleared both eyes in QR and appearance modes."
    )


if __name__ == "__main__":
    main()
