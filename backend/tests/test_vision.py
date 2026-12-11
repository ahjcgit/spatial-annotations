import io
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
import pytest
from PIL import Image
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.main import create_app
from app.vision import Detector, MAX_BYTES


def test_detection_auth_limits_and_unavailable(client, users):
    headers=users['alice']['headers'] | {'Content-Type':'image/png'}
    assert client.post('/vision/detect',content=b'x',headers={'Content-Type':'image/png'}).status_code==401
    assert client.post('/vision/detect',content=b'x',headers=users['alice']['headers']).status_code==415
    assert client.post('/vision/detect',content=b'x'*(MAX_BYTES+1),headers=headers).status_code==413
    client.app.state.detector.path=''
    assert client.post('/vision/detect',content=b'x',headers=headers).status_code==503
    assert client.get('/vision/status').json()['identity_requires_confirmation'] is True


def test_candidates_require_confirmation_and_preserve_permissions(client,users):
    a,b=users['alice']['headers'],users['bob']['headers']
    objects=[]
    for name in ['Mug A','Mug B']:
        r=client.post('/objects',headers=a,json={'marker_id':str(uuid4()),'name':name,'spatial_metadata':{'detection_label':'cup'}})
        assert r.status_code==201;objects.append(r.json())
    r=client.post('/annotations',headers=a,json={'object_id':objects[0]['id'],'content':'secret','visibility':'private'})
    note=r.json()
    assert client.get('/vision/candidates?label=cup').status_code==401
    matches=client.get('/vision/candidates?label=cup',headers=b).json()
    assert {o['id'] for o in matches}=={o['id'] for o in objects}
    assert 'secret' not in str(matches)
    assert client.get('/objects/'+objects[0]['id']+'/annotations',headers=b).json()==[]
    assert client.get('/annotations/'+note['id'],headers=b).status_code==404
    assert client.get('/vision/candidates?label=made-up',headers=a).status_code==422
    assert client.patch('/objects/'+objects[0]['id'],headers=b,json={'spatial_metadata':{'detection_label':'bottle'}}).status_code==403
    assert client.patch('/objects/'+objects[0]['id'],headers=a,json={'spatial_metadata':{'detection_label':'bottle'}}).status_code==200
    assert len(client.get('/vision/candidates?label=cup',headers=b).json())==1


def test_real_model_photo_blank_exif_and_validation():
    root=Path(__file__).resolve().parents[2]
    model=Path(os.getenv('VISION_TEST_MODEL',str(root/'artifacts/models/nanodet.onnx')))
    photo=root/'artifacts/vision/coffee.png'
    if not model.exists() or not photo.exists():
        pytest.skip('Optional downloaded model/photo absent; run setup_vision.py and documented fixture download')
    pytest.importorskip('cv2')
    detector=Detector(str(model))
    image=Image.open(photo)
    for variant in [image,image.convert('L')]:
        raw=io.BytesIO();variant.save(raw,format='PNG')
        result=detector.detect(raw.getvalue())
        assert any(d['label']=='cup' for d in result['detections'])
        assert (result['width'],result['height'])==variant.size
        assert all(0<=v<=1 for d in result['detections'] for v in d['box'])
    rotated=image.transpose(Image.Transpose.ROTATE_90)
    exif=Image.Exif();exif[274]=6
    raw=io.BytesIO();rotated.save(raw,format='JPEG',exif=exif)
    result=detector.detect(raw.getvalue())
    assert (result['width'],result['height'])==image.size
    assert any(d['label']=='cup' for d in result['detections'])
    raw=io.BytesIO();Image.new('RGB',(320,240),'white').save(raw,format='PNG')
    assert detector.detect(raw.getvalue())['detections']==[]
    with pytest.raises(HTTPException) as e: detector.detect(b'not an image')
    assert e.value.status_code==422
    raw=io.BytesIO();Image.new('L',(2100,2000)).save(raw,format='PNG')
    with pytest.raises(HTTPException) as e: detector.detect(raw.getvalue())
    assert e.value.status_code==422
    detector.queue.wait_s=0.05
    raw=io.BytesIO();Image.new('RGB',(320,240),'white').save(raw,format='PNG')
    detector.lock.acquire()
    try:
        with pytest.raises(HTTPException) as e: detector.detect(raw.getvalue())
        assert e.value.status_code==429 and e.value.headers['Retry-After']=='1'
    finally: detector.lock.release()


class SlowModel:
    def __init__(self, delay):
        self.delay=delay
    def infer(self, image):
        time.sleep(self.delay)
        return []


def fake_detector(tmp_path, delay=0.2, **kwargs):
    weights=tmp_path/'model.onnx';weights.write_bytes(b'fake')
    detector=Detector(str(weights), **kwargs)
    detector.model=SlowModel(delay)
    detector._prepare=lambda raw:(None,640,480,(0,0,416,312))
    return detector


def run_concurrently(detector, count):
    barrier=threading.Barrier(count)
    def call():
        barrier.wait()
        try: return detector.detect(b'frame')
        except HTTPException as e: return e
    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(lambda _: call(), range(count)))


def test_concurrent_requests_wait_for_the_detector(tmp_path):
    results=run_concurrently(fake_detector(tmp_path, wait_s=2.0, max_pending=3), 2)
    assert all(isinstance(r, dict) for r in results)
    assert max(r['queue_ms'] for r in results) >= 100


def test_waiting_is_capped_and_times_out(tmp_path):
    results=run_concurrently(fake_detector(tmp_path, delay=0.5, wait_s=2.0, max_pending=2), 3)
    rejected=[r for r in results if isinstance(r, HTTPException)]
    assert len(rejected)==1 and rejected[0].status_code==429
    detector=fake_detector(tmp_path, wait_s=0.05)
    detector.lock.acquire()
    try:
        started=time.monotonic()
        with pytest.raises(HTTPException) as e: detector.detect(b'frame')
        assert e.value.status_code==429 and time.monotonic()-started < 1
    finally: detector.lock.release()
    assert detector.detect(b'frame')['detections']==[]


def test_model_loads_at_startup(tmp_path, monkeypatch):
    weights=tmp_path/'model.onnx';weights.write_bytes(b'fake')
    monkeypatch.setenv('VISION_MODEL_PATH', str(weights))
    loads=[]
    def load_locked(self):
        loads.append(1);self.model=SlowModel(0)
    monkeypatch.setattr(Detector, '_load_locked', load_locked)
    with TestClient(create_app(f'sqlite:///{tmp_path}/warm.db')) as client:
        assert loads==[1]
        assert client.get('/vision/status').json()['loaded'] is True


def test_failed_warm_up_does_not_block_startup(tmp_path, monkeypatch):
    weights=tmp_path/'model.onnx';weights.write_bytes(b'fake')
    monkeypatch.setenv('VISION_MODEL_PATH', str(weights))
    def broken(self): raise ImportError('cv2')
    monkeypatch.setattr(Detector, '_load_locked', broken)
    with TestClient(create_app(f'sqlite:///{tmp_path}/cold.db')) as client:
        assert client.get('/health').status_code==200
        assert client.get('/vision/status').json()['loaded'] is False
