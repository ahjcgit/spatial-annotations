"""Rebuild the request-level and per-observation CSVs for the two hard-drive studies."""
import base64
import csv
import gzip
import sys
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from report import OUT, ROOT, STUDY, PLAN, REFERENCE, score
from drive_vlm_common import pair

BASE = STUDY.parents[3]
EXP = BASE / 'experiments'
DRIVE = EXP / 'drive-comparison'
TEAM = DRIVE / 'team-runs/runs'
DATA = STUDY / 'codex-replay'
REQUESTS = []
OBS = []
KEYS = ['request_id', 'study', 'run', 'model', 'phase', 'split', 'photo', 'condition',
        'reference_sheet_count', 'known_WD_catalog', 'unregistered_drive_introduced', 'request_status']
NOTES = score.NOTES


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':'))


def load(path):
    return json.loads(path.read_bytes())


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, rows):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    path = OUT / name
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', newline='',encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: js(v) if isinstance(v,(list,dict)) else v for k,v in r.items()})
    tmp.replace(path)


def inputs(body):
    texts, images = [], []
    for message in body['messages']:
        for item in message['content']:
            if item['type'] == 'text':
                texts.append(item['text'])
            elif item['type'] == 'image_url':
                images.append(sha(base64.b64decode(item['image_url']['url'].split(',',1)[1],validate=True)))
    return dict(prompt='\n'.join(texts), input_images=len(images), input_image_sha256_in_order=images,
                request_options={k:v for k,v in body.items() if k not in ('model','messages')})


def obs(r, kind, result, truth=None, pred=None, overlap=None, **kwargs):
    truth, pred = truth or {}, pred or {}
    key=truth.get('truth',truth.get('body'))
    alias=pred.get('alias',pred.get('key'))
    OBS.append({**{k:r.get(k) for k in KEYS},'observation':kind,'outcome':result,
        'physical_drive':key,'expected_note':NOTES.get(key) if r['phase']!='historical' else None,
        'predicted_drive':alias,'displayed_note':pred.get('display_label'),
        'predicted_label_key':pred.get('label_key'),'iou':overlap,'truth_box_xyxy':truth.get('box'),
        'prediction_box_xyxy':pred.get('box'),'visible_cue':pred.get('cue'),
        'truth_details':truth,'prediction_details':pred,**kwargs})


def scoring(r, refs, preds, matches, mode):
    valid=r['request_status']=='ok'
    if mode=='focal':
        best=preds[matches[0]['pred']] if matches and valid else {}
        sc=r['scores']
        key='correct_focal_action'
        answer=('correct_focal_action' if sc[key] else 'incorrect_focal_action') if valid else 'unscorable'
        obs(r,'focal_region',answer,refs,best,matches[0]['iou'] if matches and valid else None)
        for i,p in enumerate(preds):
            m=next((m for m in matches if m['pred']==i),{})
            obs(r,'focal_proposal','overlaps_focal_region' if m else 'outside_scored_region',
                pred=p,overlap=m.get('iou'),prediction_index=i)
        return
    by_ref={m['ref']:m for m in matches}
    used={m['pred'] for m in matches}
    for i,ref in enumerate(refs):
        m=by_ref.get(i); p=preds[m['pred']] if m else {}
        if not valid: outcome='unscorable'
        elif not m: outcome='missed'
        elif mode=='identity': outcome='correct_identity' if p['alias']==ref['truth'] else 'withheld' if p['alias']=='unknown' else 'wrong_identity'
        elif p['alias']==ref['truth'] and p['label_key']==ref['truth']: outcome='correct_id_and_note'
        else: outcome='matched_without_correct_id_and_note'
        obs(r,'annotated_drive',outcome,ref,p,m['iou'] if m else None,
            prediction_index=m['pred'] if m else None)
    for i,p in enumerate(preds):
        if i not in used: obs(r,'extra_prediction','unmatched_prediction',pred=p,prediction_index=i)


def matrix(root, planroot, phase, source):
    meta=load(root/'run.json')
    plan=load(planroot/'plan.json')
    truth=load(planroot/'truth.json')
    cases={c['id']:c for c in plan['cases']}
    meta_server=meta['inference_server_operator_reported']
    events=sorted((root/'events').iterdir(),key=lambda f:f.name)
    assert {f.name for f in events}=={j['id']+'.json' for j in plan['jobs']}
    for f in events:
        e=load(f); cid=e['case']; case=cases[cid]; arm=e['arm']
        actual=(root/e['request_file']).read_bytes()
        assert sha(actual)==e['request_sha256']
        inp=inputs(json.loads(actual)); digest=plan['files'][f'targets/{cid}.jpg']
        assert inp['input_image_sha256_in_order'][-1]==digest
        assert inp['input_images']==e['input_image_count']
        opts=meta['decoding']; usage=e.get('usage') or {}; label=meta['model']
        run=f"{meta['scoring']}/{label}/{phase}"
        r=dict(request_id=f"{run}/{e['id']}",study='Dec03_four_enrolled',run=run,model=label,phase=phase,
            split=case['split'],photo=cid,condition=arm,reference_sheet_count=inp['input_images']-1,
            known_WD_catalog=next(line[3:] for line in inp['prompt'].splitlines() if line.startswith('A: ')),unregistered_drive_introduced=False,request_status=e['status'],
            reference_views={'all-views':'front, angled, back','front-only':'front','names-only':'none'}[arm],
            repeat=e['repeat'],protocol=plan['protocol'],scorer=meta['scoring'],iou_threshold=0.5,
            photo_sha256=digest,width_px=case['size'][0],height_px=case['size'][1],
            staging_condition=e['condition'],photo_truth=truth[cid],plan_order_seed=plan.get('seed'),
            temperature=opts.get('temperature'),seed=opts.get('seed'),max_output_tokens=opts.get('max_tokens'),
            context_window=meta_server.get('context_window'),threads=meta_server.get('threads'),
            timeout_s=meta.get('timeout_s'),reasoning_effort=meta.get('reasoning_effort'),
            runtime=meta_server.get('runtime') or meta.get('cli_version'),hardware=meta_server.get('hardware'),
            quantization=meta_server.get('quantization'),revision=meta_server.get('revision'),
            started_utc=e.get('started_utc'),finished_utc=e.get('finished_utc'),request_ms=e.get('request_ms'),
            input_tokens=usage.get('prompt_tokens'),output_tokens=usage.get('completion_tokens'),
            error=e.get('error'),**inp,run_settings=meta,event_source=source+'/events/'+f.name,
            scores=e['scores'],predictions=e['predictions'],matches=e['matches'],
            request_sha256=e['request_sha256'],event_sha256=sha(f.read_bytes()),
            event_metadata={k:v for k,v in e.items() if k not in ('response_body','provider_reasoning','predictions','scores','matches')},
            plan_job=next(j for j in plan['jobs'] if j['id']==e['id']))
        raw=e.get('response_body')
        if raw is not None:
            try:
                envelope=json.loads(raw)
            except (ValueError,TypeError):
                envelope={}
            choices=envelope.get('choices') if isinstance(envelope,dict) else None
            r['raw_answer']=choices[0]['message'].get('content') if choices else raw
            if choices:
                r['finish_reason']=choices[0].get('finish_reason')
        r.update({'score_'+k:v for k,v in e['scores'].items()})
        REQUESTS.append(r)
        is_focal=case['split']=='rows'
        scoring(r,truth[cid] if is_focal else truth[cid]['refs'],e['predictions'],e['matches'],'focal' if is_focal else 'matrix')


def open_study():
    setup=load(ROOT/'setup.json')
    provenance={r['event']:r for r in read_csv(DATA/'provenance.csv')}
    schedule={r['case']:r for r in read_csv(STUDY/'operator-schedule.csv')}
    marks=defaultdict(list)
    for folder in [STUDY,STUDY/'additional-scenes']:
        for ref in read_csv(folder/'operator-truth.csv'): marks[ref['case']].append(ref)
    for case in PLAN:
        cid=case['case']
        assert sha((STUDY/case['image']).read_bytes())==case['sha256']
        refs=REFERENCE[cid]
        for model in [*setup['models'],'gpt-6.2-astra','gpt-6.2-sol']:
            gemma=model in setup['models']
            for arm in ['original','capacity']:
                f=(ROOT if gemma else DATA)/'events'/model.replace(':','-')/arm/(cid+'.json')
                e=load(f); valid=e['status']=='ok'
                assert (e['case'],e['model'],e['catalog'],e['source_sha256'])==(cid,model,arm,case['sha256'])
                run=f'unregistered/{model}/full'; opt=setup['options'] if gemma else {}
                detail=setup['models'][model] if gemma else {}
                reply=e.get('reply',{}); usage=e.get('usage',{}); attempts=e.get('attempts',[])
                preds=e['detections'] if valid else []
                matches=pair([dict(alias=p['key'],box=p['box']) for p in preds],refs)
                outcomes=list(score.decisions(case,refs,e))
                counts=Counter(x[4] for x in outcomes)
                r=dict(request_id=f'{run}/{arm}/{cid}',study='Dec08_unregistered',run=run,model=model,phase='full',
                    split=case['split'],photo=cid,condition=arm,reference_sheet_count=0,
                    known_WD_catalog='Blue WD' if arm=='original' else 'Blue WD 1 TB',
                    unregistered_drive_introduced=any(x['truth'] in ('W','H') for x in refs),request_status=e['status'],
                    reference_views='none',repeat=1,scorer='unregistered-drive codex-replay/score.py',
                    iou_threshold=.5,photo_sha256=case['sha256'],width_px=case['width'],height_px=case['height'],
                    staging_condition=schedule.get(cid,{}).get('intended_view'),staging_schedule=schedule.get(cid),
                    photo_truth=marks[cid],plan_order_seed=20261208,temperature=opt.get('temperature'),seed=opt.get('seed'),
                    max_output_tokens=opt.get('num_predict'),threads=opt.get('num_thread'),context_window=opt.get('num_ctx'),
                    timeout_s=420 if gemma else 180,reasoning_effort=e.get('reasoning_effort'),
                    runtime='Ollama '+setup['version'] if gemma else e['cli'],hardware=setup['hardware'] if gemma else None,
                    revision=detail.get('digest'),quantization=detail.get('details',{}).get('quantization_level'),
                    started_utc=attempts[0]['start'] if attempts else None,finished_utc=reply.get('created_at'),
                    request_ms=attempts[-1]['seconds']*1000 if attempts else e.get('request_ms'),
                    input_tokens=reply.get('prompt_eval_count',usage.get('prompt_tokens')),
                    output_tokens=reply.get('eval_count',usage.get('completion_tokens')),error=e.get('error'),
                    prompt=e['prompt'],input_images=1,input_image_sha256_in_order=[case['sha256']],
                    request_options=dict(format='json',stream=False,options=opt) if gemma else dict(reasoning_effort=e['reasoning_effort']),
                    run_settings=setup if gemma else dict(adapter='drive_codex_vision.infer',workers_at_full_parallelism=6),
                    event_source=str(f.relative_to(BASE)), scores=dict(counts),predictions=preds,matches=matches,
                    event_sha256=sha(f.read_bytes()),attempts=attempts or None,
                    provenance=provenance.get(f'{model}/{arm}/{cid}.json') if not gemma else None,
                    raw_answer=reply.get('message',{}).get('content',e.get('response_body')),
                    event_metadata={k:v for k,v in e.items() if k not in ('prompt','detections','response_body','reply','attempts')},
                    ollama_timings_and_usage={k:v for k,v in reply.items() if k!='message'} if reply else None)
                if r['provenance']: assert r['event_sha256']==r['provenance']['sha256']
                if valid:
                    for outcome in ('missed','withheld','correct_unknown','correct_note','wrong_note','false_note','unmatched_prediction'):
                        r['score_'+outcome]=counts[outcome]
                else:
                    r['score_unscorable_annotated_drives']=len(refs)
                REQUESTS.append(r)
                by_ref={m['ref']:m['pred'] for m in matches}
                unused=[i for i in range(len(preds)) if i not in by_ref.values()]
                for i,(drive,leg,key,note,outcome,iou) in enumerate(outcomes):
                    j=by_ref.get(i) if i<len(refs) else unused[i-len(refs)]
                    ref=dict(**marks[cid][i],truth=drive,box=refs[i]['box']) if i<len(refs) else {}
                    pred=dict(**preds[j],display_label=note,label_key=key) if j is not None else {}
                    obs(r,'annotated_drive' if drive else 'extra_prediction',outcome,ref,pred,iou,prediction_index=j,
                        brand_legible=ref.get('brand_legible'),capacity_legible=leg)


def historical(kitplan):
    store=load(kitplan/'historical.json')
    scene_data=load(DRIVE/'results.json')['scenes']
    for s in scene_data:
        cid=s['id']; capture=EXP.parent/s['folder']
        folder=EXP.parent/store['archive_directory']/store['scenes'][cid]['records']
        review=load(capture/'full-frame-review.json'); confirmation=load(capture/'operator-confirmation.json')
        digest=sha((capture/'source.jpg').read_bytes()); assert digest==confirmation['source_sha256']==review['source_sha256']
        for is_qwen in [False,True]:
            if is_qwen:
                body=load(folder/'request.json'); inp=inputs(body); reply=load(folder/'response.json')
                assert inp['input_image_sha256_in_order'][-1]==digest
                opts=inp['request_options']; preds=s['qwen']; model=body['model']
                meta=store['original_model']; filename=folder/'response.json'
            else:
                inp={};opts={};preds=review['detections'];model='conversational reviewer (version unrecorded)'
                meta={'method':review['method']};filename=capture/'full-frame-review.json'
            run='original-local-Qwen' if is_qwen else 'original-field-review'
            refs=s['refs']; matches=pair(preds,refs)
            record=store['scenes'][cid]; measures=record['measurements']
            r=dict(request_id=f'{run}/{cid}',study='Dec03_four_enrolled',run=run,model=model,phase='historical',
                split='scenes',photo=cid,condition='enrollment references',reference_sheet_count=inp.get('input_images',1)-1 if is_qwen else None,
                unregistered_drive_introduced=False,request_status='ok',**inp,
                scorer='identity only',iou_threshold=.5 if is_qwen else None,photo_sha256=digest,width_px=s['width'],
                height_px=s['height'],photo_truth=refs,temperature=opts.get('temperature'),seed=opts.get('seed'),
                max_output_tokens=opts.get('max_tokens'),run_settings=meta,event_source=str(filename.relative_to(BASE)),
                event_sha256=sha(filename.read_bytes()),predictions=preds,matches=matches,
                input_tokens=measures.get('input_tokens') if is_qwen else None,output_tokens=measures.get('output_tokens') if is_qwen else None,
                request_ms=measures.get('model_http_ms') if is_qwen else None,
                score_correct_identity=int(measures['qwen_matched_correct_id' if is_qwen else 'review_correct']),
                historical_capture_and_timing=record,hardware_settings=store['original_setup'] if is_qwen else None,
                operator_confirmation=confirmation)
            if is_qwen:
                r.update(raw_answer=reply['choices'][0]['message']['content'],usage=reply.get('usage'),
                         provider_timings=reply.get('timings'),runtime=meta['runtime_release'],revision=meta['model_revision'])
            else:
                # The initial review supplied the reference boxes. Identities were confirmed by position.
                r['matches']=[dict(ref=i,pred=next(j for j,p in enumerate(preds) if p['position']==ref['position'])) for i,ref in enumerate(refs)]
                for m in r['matches']:
                    ref,p=refs[m['ref']],preds[m['pred']]
                    obs(r,'operator_confirmed_position','correct_identity' if p['alias']==ref['truth'] else 'withheld' if p['alias']=='unknown' else 'wrong_identity',ref,p,prediction_index=m['pred'])
            if is_qwen: scoring(r,refs,preds,matches,'identity')
            REQUESTS.append(r)


def paired_replays(kitplan, folder, models, repeats):
    """Append the two paired task subsets, preserving each repeat and raw trace."""
    truth = load(kitplan / 'truth.json')
    plan = load(kitplan / 'plan.json')
    sheet_cases = [c['id'] for c in plan['cases'] if c['split'] == 'scenes']
    capacity_cases = [c['case'] for c in PLAN if c['split'] == 'planned'
                      and any(d['truth'] == 'W' for d in REFERENCE[c['case']])]
    tasks = [('sheets', sheet_cases, ['names-only', 'all-views']),
             ('capacity', capacity_cases, ['original', 'capacity'])]
    jobs = [(task, cid, arm) for task, cases, arms in tasks for cid in cases for arm in arms]
    count = 0
    for model in models:
        local = model in ('gemma3:latest', 'qwen3.5:4b')
        for number in range(1, repeats + 1):
            root = folder / 'events' if local else folder / 'events' / f'{number:02}'
            for task, cid, arm in jobs:
                path = root / model.replace(':', '-') / task / arm / (cid + '.json')
                e = load(path)
                assert (e['model'], e['task'], e['case'], e['arm'], e.get('repeat', 1)) == (
                    model, task, cid, arm, number)
                sheets = task == 'sheets'
                refs = truth[cid]['refs'] if sheets else REFERENCE[cid]
                images = e['image_sha256']
                assert images[-1] == (plan['files'][f'targets/{cid}.jpg'] if sheets else refs[0]['digest'])
                run = f'{folder.name}/{model}/{task}'
                opt = e.get('options', {})
                reply = e.get('reply', {})
                usage = e.get('usage', {})
                preds = e.get('detections', [])
                valid = e['status'] == 'ok'
                if sheets:
                    matches = e.get('matches', [])
                    scores = e.get('scores', {})
                else:
                    matches = pair([dict(alias=p['key'], box=p['box']) for p in preds], refs)
                    counts = Counter(d[4] for d in e.get('decisions', []))
                    scores = {name: counts[name] for name in ('correct_note', 'wrong_note', 'withheld',
                        'correct_unknown', 'false_note', 'missed', 'unmatched_prediction')} if valid else {}
                r = dict(request_id=f'{run}/{number:02}/{arm}/{cid}', run=run, model=model,
                    study='Dec03_four_enrolled' if sheets else 'Dec08_unregistered', phase='paired',
                    split='scenes' if sheets else 'planned', photo=cid, condition=arm, repeat=number,
                    request_status=e['status'], error=e.get('error'), reference_sheet_count=len(images)-1,
                    reference_views='front, angled, back' if len(images)>1 else 'none',
                    known_WD_catalog='Blue WD 1 TB' if arm=='capacity' else 'Blue WD',
                    unregistered_drive_introduced=not sheets, photo_truth=refs, width_px=480, height_px=640,
                    protocol=plan['protocol'] if sheets else 'unregistered-drive',
                    scorer='closed-set-id-and-note-v2' if sheets else 'unregistered-drive codex-replay/score.py',
                    iou_threshold=0.5, photo_sha256=images[-1], prompt=e['prompt'], input_images=len(images),
                    input_image_sha256_in_order=images, plan_order_seed=20261210 if local else 20261210+number,
                    request_options=({'options':opt, 'think':e.get('think'), 'format':'json'} if local
                                     else {'reasoning_effort':e['reasoning_effort']}),
                    temperature=opt.get('temperature'), seed=opt.get('seed'), context_window=opt.get('num_ctx'),
                    max_output_tokens=opt.get('num_predict'), reasoning_effort=e.get('reasoning_effort'),
                    revision=e.get('digest'), quantization=e.get('quantization'),
                    runtime=('Ollama '+e['ollama_version']) if local else e['cli'],
                    started_utc=e['started_utc'], request_ms=e['elapsed_s']*1000 if local else e['request_ms'],
                    timeout_s=300 if local else 240, input_tokens=reply.get('prompt_eval_count',usage.get('prompt_tokens')),
                    output_tokens=reply.get('eval_count',usage.get('completion_tokens')),
                    event_source=str(path.relative_to(BASE)), event_sha256=sha(path.read_bytes()),
                    raw_answer=reply.get('message',{}).get('content', e.get('response_body')),
                    event_metadata={k:e[k] for k in ('provider_request_id','cli_exit_code','cli_usage','execution') if k in e},
                    predictions=preds, matches=matches, scores=scores)
                r.update({'score_'+k:v for k,v in scores.items()})
                if not valid:
                    r['score_unscorable_annotated_drives'] = len(refs)
                REQUESTS.append(r)
                if sheets:
                    scoring(r, refs, preds, matches, 'matrix')
                else:
                    by_ref = {m['ref']:m for m in matches}
                    for i, ref in enumerate(refs):
                        m = by_ref.get(i, {})
                        pred = preds[m['pred']] if m else {}
                        note = NOTES.get(pred.get('key'), '')
                        outcome = e['decisions'][i][4] if valid else 'unscorable'
                        obs(r, 'annotated_drive', outcome, ref,
                            dict(**pred, label_key=pred['key'], display_label=note) if pred else {},
                            m.get('iou'), prediction_index=m.get('pred'), capacity_legible=ref['capacity'])
                    used = {m['pred'] for m in matches}
                    for j, pred in enumerate(preds):
                        if j not in used:
                            obs(r, 'extra_prediction', 'unmatched_prediction', pred=pred, prediction_index=j)
                count += 1
    assert count == len(models) * repeats * 26


def qwen_snapshot():
    directory = DRIVE / 'team-runs/qwen-stress-20'
    archive = directory / 'snapshot-17/traces.jsonl.gz'
    settings = load(directory / 'settings.json')
    stress = EXP / 'access-controlled-drives/stress-20'
    sys.path.insert(0, str(stress))
    from study import prior, proposals
    from analyze import native_scores

    manifest = load(stress / 'manifest.json')
    assert sha((stress / 'manifest.json').read_bytes()) == settings['manifest_sha256']
    with gzip.open(archive, 'rb') as source:
        for line, raw in enumerate(source, 1):
            e = json.loads(raw)
            model, rep, key, arm = e['model'], e['repeat'], e['photo'], e['arm']
            case = manifest['cases'][key]
            spec = manifest['inputs'][key + '/' + arm]
            images = spec['images_sha256']
            reply = e['reply']
            valid = e['valid']
            truth = case['truth']
            focal = case['split'] == 'rows'
            registered = case['task'] == 'registered'
            refs = [truth] if focal else truth['refs']
            assert reply['model'] == model and reply['done'] and case['split'] == e['split']
            assert images[-1] == case['photo_sha256']
            try:
                if reply.get('done_reason') == 'length':
                    raise ValueError('output token limit')
                preds = proposals(case, reply['message']['content'])
            except (ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError):
                assert not valid
                preds = []
            else:
                assert valid
            scores = native_scores(case, preds) if valid else None
            assert scores == e['scores']
            if registered:
                _, matches = prior.matrix.score(case, truth, preds, valid)
                for pred in preds:
                    pred['display_label'] = NOTES.get(pred['label_key'])
            else:
                matches = pair(preds, refs)
            revision = settings['models'][model]
            opts = dict(settings['options'], num_ctx=settings['context'][case['task']])
            run = settings['protocol'] + '/' + model
            rid = f'{run}/{rep:02}/{key}/{arm}'
            r = dict(request_id=rid, study='Dec03_four_enrolled' if registered else 'Dec08_unregistered',
                     run=run, model=model, phase='qwen-stress', split=case['split'], repeat=rep,
                     photo=key.split('-', 1)[1], condition=arm, reference_sheet_count=len(images)-1,
                     reference_views={1:'none', 2:'front', 4:'front, angled, back'}[len(images)],
                     known_WD_catalog='Blue WD 1 TB' if arm=='capacity' else 'Blue WD',
                     unregistered_drive_introduced=any(ref.get('truth') in ('H','W') for ref in refs),
                     request_status='ok' if valid else 'invalid', error=e['invalid_reason'],
                     staging_condition=case['condition'], photo_truth=truth, photo_sha256=images[-1],
                     protocol=settings['protocol'], scorer='closed-set-id-and-note-v2' if registered else 'unregistered-drive codex-replay/score.py',
                     iou_threshold=.5, width_px=480, height_px=640, plan_order_seed=20261210+rep,
                     temperature=opts['temperature'], seed=opts['seed'], context_window=opts['num_ctx'],
                     max_output_tokens=opts['num_predict'], timeout_s=600, runtime='Ollama '+settings['ollama'],
                     revision=revision['digest'], quantization=revision['details']['quantization_level'],
                     started_utc=e['started_utc'], finished_utc=reply.get('created_at'), request_ms=e['latency_ms'],
                     input_tokens=reply.get('prompt_eval_count'), output_tokens=reply.get('eval_count'),
                     raw_answer=reply['message']['content'], finish_reason=reply.get('done_reason'),
                     prompt=manifest['prompts'][spec['prompt_sha256']], input_image_sha256_in_order=images, input_images=len(images),
                     request_options=dict(options=opts, format='json', **({'think': False} if 'thinking' in revision['capabilities'] else {})),
                     event_source=f'{archive.relative_to(BASE)}#L{line}', event_sha256=sha(raw.rstrip(b'\n')),
                     ollama_timings_and_usage={k:v for k,v in reply.items() if k!='message'},
                     scores=scores, matches=matches, predictions=preds)
            if valid:
                r.update({'score_'+k:v for k,v in scores.items()})
            else:
                r['score_unscorable_annotated_drives'] = len(refs)
            REQUESTS.append(r)
            if registered:
                scoring(r, truth if focal else refs, preds, matches, 'focal' if focal else 'matrix')
                continue
            ds = [dict(key=p['alias'], box=p['box']) for p in preds]
            decisions = list(score.decisions(dict(sha256=images[-1]), refs, dict(status='ok', detections=ds))) if valid else []
            by_ref = {m['ref']:m for m in matches}
            for i, ref in enumerate(refs):
                match = by_ref.get(i, {})
                pred = preds[match['pred']] if match else {}
                if pred:
                    pred = dict(pred, label_key=pred['alias'], display_label=NOTES.get(pred['alias']))
                obs(r, 'annotated_drive', decisions[i][4] if valid else 'unscorable', ref, pred,
                    match.get('iou'), prediction_index=match.get('pred'), capacity_legible=ref['capacity'])
            used = {m['pred'] for m in matches}
            for i,pred in enumerate(preds):
                if i not in used:
                    obs(r, 'extra_prediction','unmatched_prediction',pred=pred,prediction_index=i)


def main():
    with zipfile.ZipFile(DRIVE/'artifacts/drive-vlm-portable.zip') as kit_archive:
        kit = zipfile.Path(kit_archive)
        kitplan=kit/'plan'
        for folder in sorted(TEAM.iterdir()):
            for phase in ['full','smoke']:
                source=folder/phase
                matrix(source,kitplan if phase=='full' else kit/'smoke-plan',phase,str(source.relative_to(BASE)))
        qwen=EXP/'qwen-trace/full-run'
        matrix(qwen,kitplan,'full',str(qwen.relative_to(BASE)))
    archive=DRIVE/'artifacts/codex-replay-evidence.zip'
    with zipfile.ZipFile(archive) as z:
        root=zipfile.Path(z)
        for model in ['gpt-6.2-astra','gpt-6.2-sol']:
            matrix(root/model,root/'plan','full',str(archive.relative_to(BASE))+'!/'+model)
    open_study()
    with zipfile.ZipFile(DRIVE/'artifacts/drive-vlm-portable.zip') as archive:
        historical(zipfile.Path(archive)/'plan')
    ids={r['request_id'] for r in REQUESTS}
    assert len(ids)==len(REQUESTS)==694 and {r['request_id'] for r in OBS}==ids
    with zipfile.ZipFile(DRIVE/'artifacts/drive-vlm-portable.zip') as archive:
        kitplan = zipfile.Path(archive)/'plan'
        paired_replays(kitplan, TEAM.parent/'local-vlm-2026-12-10', ['gemma3:latest','qwen3.5:4b'], 1)
        paired_replays(kitplan, TEAM.parent/'astra-sol-15', ['gpt-6.2-astra','gpt-6.2-sol'], 20)
    ids = {r['request_id'] for r in REQUESTS}
    assert len(ids) == len(REQUESTS) == 1786 and {r['request_id'] for r in OBS} == ids
    qwen_snapshot()
    ids = {r['request_id'] for r in REQUESTS}
    assert len(ids) == len(REQUESTS) and {r['request_id'] for r in OBS} == ids
    write('vlm-all-runs.csv',REQUESTS)
    write('vlm-observations.csv',OBS)
    print('Requests:',len(ids),'observations:',len(OBS),Counter(r['phase'] for r in REQUESTS))


if __name__=='__main__': main()
