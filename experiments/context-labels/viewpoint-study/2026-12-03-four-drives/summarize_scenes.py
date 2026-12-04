"""Verify the five full-frame reviews and summarize successful local model responses."""

import base64
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def overlap(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    areas = sum((x[2] - x[0]) * (x[3] - x[1]) for x in (a, b))
    return intersection / (areas - intersection)


def summarize(folder):
    name = folder.name.split('-')[0]
    local = ROOT / 'scene01-display-analysis' if name == 'scene01' else folder
    review_path = folder / 'full-frame-review.json'
    truth = read(folder / 'operator-confirmation.json')
    review = read(review_path)
    camera = read(folder / 'status.json')
    image = folder / 'source.jpg'
    assert sha(image) == camera['sourceSha256'] == truth['source_sha256'] == review['source_sha256']
    assert sha(review_path) == truth['initial_review_sha256']
    reference = {p['position']: p['alias'] for p in truth['positions']}
    regions = review['detections']
    assert len(reference) == len(regions) and set(reference) == {d['position'] for d in regions}
    visible = len(reference)
    correct = sum(reference[d['position']] == d['alias'] for d in regions)
    withheld = sum(d['alias'] == 'unknown' for d in regions)
    request_image = read(local / 'request.json')['messages'][0]['content'][-1]['image_url']['url']
    assert base64.b64decode(request_image.split(',', 1)[1]) == image.read_bytes()
    response = read(local / 'response.json')
    choices = response['choices']
    detections = json.loads(choices[0]['message']['content'])['detections']
    assert choices[0]['finish_reason'] == 'stop'
    dimensions = [camera['imageWidth'], camera['imageHeight']] * 2
    pairs = []
    for i, d in enumerate(detections):
        box = [round(x * dim / 1000) for x, dim in zip(d['bbox_1000'], dimensions)]
        for j, ref in enumerate(regions):
            iou = overlap(box, ref['box'])
            if iou >= 0.5:
                pairs.append((iou, i, j))
    used_detections, used_refs = set(), set()
    correct_local = 0
    for _, i, j in sorted(pairs, reverse=True):
        if i not in used_detections and j not in used_refs:
            used_detections.add(i)
            used_refs.add(j)
            correct_local += detections[i]['alias'] == reference[regions[j]['position']]
    timings = read(local / 'timing.json')
    model = response['timings']
    usage = response['usage']
    http = (timings['model_http_roundtrip_ms'] if name == 'scene01'
            else float((local / 'model-http-ms.txt').read_text()))
    return dict(scene=name, observed_drives=visible, review_correct=correct, review_unknown=withheld,
                review_wrong=visible-correct-withheld, qwen_boxes=len(detections),
                qwen_matched_boxes_iou50=len(used_refs), qwen_matched_correct_id=correct_local,
                input_tokens=usage['prompt_tokens'], output_tokens=usage['completion_tokens'],
                cached_tokens=usage['prompt_tokens_details']['cached_tokens'],
                model_processing_ms=round(model['prompt_ms'] + model['predicted_ms'], 3),
                model_http_ms=round(http, 3),
                capture_start_to_display_ack_ms=timings.get('capture_start_to_display_ack_wall_ms', ''),
                replay_start_to_display_ack_ms=timings.get('source_read_to_display_ack_ms', ''))


if __name__ == '__main__':
    rows = [summarize(f) for f in sorted((ROOT / 'random-placement/raw').glob('scene*-*'))]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
