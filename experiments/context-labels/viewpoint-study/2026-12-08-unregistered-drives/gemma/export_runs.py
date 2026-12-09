"""Rebuild the request-level and per-observation CSVs for the two hard-drive studies."""
import base64
import csv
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
    write('vlm-all-runs.csv',REQUESTS)
    write('vlm-observations.csv',OBS)
    print('Requests:',len(ids),'observations:',len(OBS),Counter(r['phase'] for r in REQUESTS))


if __name__=='__main__': main()
