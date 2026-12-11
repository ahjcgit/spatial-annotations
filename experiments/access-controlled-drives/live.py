"""Run the four-drive experiment backend and optionally install its Android app over USB."""

import argparse
import errno
import hashlib
import httpx
import io
import json
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile

import cv2
import numpy as np
import qrcode
import uvicorn
from fastapi import Depends, HTTPException, Request
from fastapi.testclient import TestClient
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from starlette.concurrency import run_in_threadpool
from run import CATALOG, ROOT, create_app, enroll
from app.security import require_user
from app.vision import MAX_BYTES, InferenceQueue

sys.path.insert(0, str(ROOT / "scripts"))
from drive_features import DriveFeatures

HERE = Path(__file__).resolve().parent
REFS = (
    ROOT
    / "experiments/context-labels/viewpoint-study/2026-12-03-four-drives/evaluation/refs"
)
PACKAGE = "org.spatial.annotations.branchdemo"


def provision(directory):
    """Publish an entire seeded database and its matching credentials together."""
    directory.parent.mkdir(parents=True, exist_ok=True)
    if not directory.exists():
        temp = Path(tempfile.mkdtemp(prefix=".drive-setup-", dir=directory.parent))
        try:
            passwords = {u: secrets.token_urlsafe(12) for u in ("alice", "bob")}
            with TestClient(create_app(f"sqlite:///{temp}/study.db")) as api:
                markers, sessions = enroll(api, passwords)
                for headers in sessions.values():
                    api.post("/auth/logout", headers=headers).raise_for_status()
            (temp / "markers").mkdir()
            for key, marker in markers.items():
                qrcode.make("spatial:v1:" + marker).save(
                    temp / "markers" / f"{key}.png"
                )
            (temp / "markers.json").write_text(json.dumps(markers))
            credentials = temp / "accounts.json"
            credentials.touch(mode=0o600)
            credentials.write_text(json.dumps(passwords, indent=2))
            temp.rename(directory)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    for name in ("study.db", "markers.json", "accounts.json"):
        if not (directory / name).is_file():
            raise ValueError(
                f"Incomplete experiment state at {directory}; missing {name}"
            )
    return json.loads((directory / "markers.json").read_text())


def live_app(directory):
    markers = provision(directory)
    known = set(markers.values())
    api = create_app(f"sqlite:///{directory}/study.db", home_path="/study/")
    cv2.setNumThreads(2)
    gallery = []
    for key in CATALOG:
        for v in (1, 2, 3):
            with Image.open(REFS / f"{key}-{v}.jpg") as img:
                gallery.append((key, np.asarray(img.convert("RGB"))))
    features = DriveFeatures(gallery)
    detector = cv2.QRCodeDetector()
    printed_detector = cv2.QRCodeDetectorAruco()
    api.state.drive_queue = queue = InferenceQueue(
        busy_message="Drive recognition busy. Try again."
    )

    def infer(raw, mode):
        with Image.open(io.BytesIO(raw)) as img:
            if img.format != "JPEG" or img.width * img.height > 4_000_000:
                raise ValueError("Use a camera JPEG of up to four million pixels")
            w, h = img.size
            img.load()
            rgb = np.asarray(img.convert("RGB"))
        with queue.turn() as queue_ms:
            if mode == "appearance":
                found = [(markers[p["alias"]], p["box"]) for p in features.infer(raw)]
            else:
                gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
                ok, values, quads, _ = detector.detectAndDecodeMulti(gray)
                if not any(values):
                    # Clean printed markers can lack the perspective cues of a camera frame.
                    ok, values, quads, _ = printed_detector.detectAndDecodeMulti(gray)
                if not any(values):
                    # The camera/display orientation can change corner detection on the same QR.
                    ok, values, rotated, _ = detector.detectAndDecodeMulti(
                        cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE)
                    )
                    if ok:
                        quads = np.stack(
                            (rotated[..., 1], h - 1 - rotated[..., 0]), axis=-1
                        )
                found = []
                if ok:
                    for value, quad in zip(values, quads):
                        marker = value.removeprefix("spatial:v1:")
                        if value == "spatial:v1:" + marker and marker in known:
                            found.append(
                                (marker, [*quad.min(axis=0), *quad.max(axis=0)])
                            )
        regions = []
        for marker, box in found:
            coords = [
                max(0.0, min(1.0, float(n) / dim)) for n, dim in zip(box, (w, h, w, h))
            ]
            if coords[0] < coords[2] and coords[1] < coords[3]:
                regions.append(dict(marker=marker, box=coords))
        return dict(
            sha256=hashlib.sha256(raw).hexdigest(), regions=regions, queue_ms=queue_ms
        )

    @api.get("/experiment/drives/status")
    def status():
        return {"study": "access-controlled-drives", "catalog_id": catalog_id(markers)}

    @api.post("/experiment/drives/{mode}")
    async def capture(mode: str, request: Request, user=Depends(require_user)):
        if mode not in ("marker", "appearance"):
            raise HTTPException(404)
        if request.headers.get("content-type", "").split(";")[0] != "image/jpeg":
            raise HTTPException(415, "Use image/jpeg")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Image is too large")
            raw.extend(chunk)
        try:
            return await run_in_threadpool(infer, bytes(raw), mode)
        except (OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Invalid camera JPEG")

    @api.get("/experiment/drives/sample/{mode}")
    def sample(mode: str, user=Depends(require_user)):
        if mode == "marker":
            return FileResponse(directory / "markers/A.png")
        if mode == "appearance":
            return FileResponse(
                ROOT
                / "experiments/context-labels/viewpoint-study/2026-12-08-unregistered-drives/raw/t01-D6vkd0/source.jpg"
            )
        raise HTTPException(404)

    @api.get("/study/results/{asset}")
    def result_file(asset: str):
        if asset not in result_assets:
            raise HTTPException(404)
        return FileResponse(HERE / "stress-20" / asset)

    @api.get("/study/results/")
    def results():
        return FileResponse(HERE / "stress-20/index.html")

    # Publish the frozen dashboard and its indexed evidence, excluding working directories.
    result_assets = {
        line.split("  ", 1)[1]
        for line in (HERE / "stress-20/SHA256SUMS").read_text().splitlines()
    }
    api.mount(
        "/study", StaticFiles(directory=HERE / "web", html=True), name="drive-study"
    )
    return api


def catalog_id(markers):
    return hashlib.sha256(json.dumps(markers, sort_keys=True).encode()).hexdigest()


def install(serial, apk, port):
    if serial == "auto":
        devices = subprocess.check_output(["adb", "devices"], text=True)
        connected = [
            line.split()[0]
            for line in devices.splitlines()
            if line.endswith("\tdevice")
        ]
        if len(connected) != 1:
            raise SystemExit(
                "Connect one authorized headset or specify its serial with --device SERIAL."
            )
        serial = connected[0]
    adb = ["adb", "-s", serial]
    subprocess.run([*adb, "install", "-r", str(apk)], check=True)
    subprocess.run([*adb, "reverse", f"tcp:{port}", f"tcp:{port}"], check=True)
    subprocess.run(
        [
            *adb,
            "shell",
            "am",
            "start",
            "-n",
            PACKAGE + "/org.spatial.annotations.MainActivity",
            "--es",
            "drive_setup_url",
            f"http://127.0.0.1:{port}",
        ],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state", type=Path, default=ROOT / "artifacts/live-drive-study"
    )
    parser.add_argument("--port", type=int, default=8127)
    parser.add_argument(
        "--device", help="Authorized adb serial. Installs and opens the lab APK."
    )
    parser.add_argument("--apk", type=Path, default=HERE / "drive-labels-lab.apk")
    args = parser.parse_args()
    if args.port == 5173:
        parser.error("Port 5173 is reserved")
    directory = args.state.resolve()
    # Reserve the port before provisioning or touching a device. Uvicorn inherits the socket.
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("0.0.0.0", args.port))
        except OSError as error:
            if error.errno != errno.EADDRINUSE or not args.device:
                raise
            try:
                status = httpx.get(
                    f"http://127.0.0.1:{args.port}/experiment/drives/status", timeout=3
                ).json()
                markers = json.loads((directory / "markers.json").read_text())
                same_study = status == {
                    "study": "access-controlled-drives",
                    "catalog_id": catalog_id(markers),
                }
            except (httpx.HTTPError, OSError, ValueError):
                same_study = False
            if not same_study:
                parser.error(
                    "Port already in use by another service or study. Select a different --port."
                )
            install(args.device, args.apk, args.port)
            print(
                f"Connected to the running study. Accounts: {directory}/accounts.json"
            )
            return
        app = live_app(directory)
        if args.device:
            install(args.device, args.apk, args.port)
        print(
            f"Accounts: {directory}/accounts.json\nPrintable drive markers: {directory}/markers\n"
            f"Browser study: http://localhost:{args.port}/study/ (use the computer’s LAN address from another device)\n"
            f"Glasses over USB: http://127.0.0.1:{args.port}",
            flush=True,
        )
        uvicorn.Server(
            uvicorn.Config(app, host="0.0.0.0", port=args.port, access_log=False)
        ).run(sockets=[listener])


if __name__ == "__main__":
    main()
