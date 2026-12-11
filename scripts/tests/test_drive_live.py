"""Drive study backend: request queueing on the recognition endpoint and login limits."""

import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "experiments/access-controlled-drives")
)
from fastapi.testclient import TestClient
import live


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    state = tmp_path_factory.mktemp("drive-study") / "state"
    app = live.live_app(state)
    passwords = json.loads((state / "accounts.json").read_text())
    markers = json.loads((state / "markers.json").read_text())
    with Image.open(state / "markers/A.png") as marker:
        jpeg = io.BytesIO()
        marker.convert("RGB").save(jpeg, format="JPEG", quality=95)
    with TestClient(app) as client:
        yield client, passwords, markers, jpeg.getvalue()


def sign_in(client, passwords, user):
    login = client.post(
        "/auth/login", json={"username": user, "password": passwords[user]}
    )
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def recognize(client, headers, jpeg):
    return client.post(
        "/experiment/drives/marker",
        content=jpeg,
        headers={**headers, "Content-Type": "image/jpeg"},
    )


def test_marker_capture_reports_queue_time(study):
    client, passwords, markers, jpeg = study
    answer = recognize(client, sign_in(client, passwords, "alice"), jpeg)
    assert answer.status_code == 200
    body = answer.json()
    assert [r["marker"] for r in body["regions"]] == [markers["A"]]
    assert body["queue_ms"] >= 0


def test_busy_recognition_returns_429_then_recovers(study):
    client, passwords, _, jpeg = study
    headers = sign_in(client, passwords, "alice")
    queue = client.app.state.drive_queue
    queue.wait_s, original = 0.05, queue.wait_s
    queue.lock.acquire()
    try:
        busy = recognize(client, headers, jpeg)
        assert busy.status_code == 429
        assert busy.headers["Retry-After"] == "1"
        assert busy.json()["detail"] == "Drive recognition busy. Try again."
    finally:
        queue.lock.release()
        queue.wait_s = original
    assert recognize(client, headers, jpeg).status_code == 200


def test_invalid_image_is_rejected_without_queueing(study):
    client, passwords, _, _ = study
    headers = sign_in(client, passwords, "alice")
    queue = client.app.state.drive_queue
    queue.lock.acquire()
    try:
        bad = recognize(client, headers, b"not a jpeg")
        assert bad.status_code == 422
    finally:
        queue.lock.release()


def test_login_limiter_protects_study_accounts(study):
    client, passwords, _, _ = study
    wrong = {"username": "bob", "password": "wrong password!"}
    for _ in range(5):
        assert client.post("/auth/login", json=wrong).status_code == 401
    locked = client.post(
        "/auth/login", json={"username": "bob", "password": passwords["bob"]}
    )
    assert locked.status_code == 429
    assert 1 <= int(locked.headers["Retry-After"]) <= 900
    sign_in(client, passwords, "alice")
