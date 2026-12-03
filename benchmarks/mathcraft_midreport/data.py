from __future__ import annotations
import csv
import json
import random
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest, read_json
from benchmarks.mathcraft_v2 import protocol as v2
from benchmarks.mathcraft_v2.operations import validate_records
from benchmarks.mathcraft_v3.assembly import evaluate
from benchmarks.mathcraft_v3.evaluation import load_evidence
from benchmarks.mathcraft_v3.rendering import Renderer
from .protocol import AUDIT_IDS, REPEAT_IDS, DIMENSIONS, MODELS, identity
from .controls import controls


def csv_write(path, rows, fields=None):
    with Path(path).open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def v2_evidence(path):
    d = read_json(path); meta = d['run']; key = meta['model']['key']
    if key != 'mistral-24b' or meta['model'] != MODELS[key] or meta['source_sha256'] != v2.fingerprint():
        raise ValueError('Wrong Mistral baseline identity')
    if meta['protocol'] != v2.config() or meta['effective_profile'] != v2.profile(key) or meta['items_sha256'] != digest(v2.items()):
        raise ValueError('Changed baseline protocol')
    validate_records(key, d['records'])
    if not d['export']['attempts_complete'] or len(d['records']) != 25:
        raise ValueError('Incomplete baseline')
    if any(digest(r) != d['export']['record_sha256'].get(r['id']) for r in d['records']):
        raise ValueError('Changed baseline record hash')
    return d


def prepare(files, output, node='node'):
    output = Path(output)
    if output.exists(): raise ValueError('Choose a new audit directory; never overwrite reviews')
    runs = {}
    for file in files:
        raw = read_json(file)
        if raw['run'].get('stage'):
            d = load_evidence(file); stage = d['run']['stage']; model = d['run']['model']['key']
            if d['run']['bases'] != [551] or stage not in ('a-no-thinking', 'c-content'):
                raise ValueError('Expected single-seed A/C pilot')
            if stage == 'c-content':
                from benchmarks.mathcraft_v3.protocol import manifest
                if d['run'] != {**manifest(stage, model), 'software': d['run']['software']}:
                    raise ValueError('Stage C differs from the frozen current generation identity')
            condition = 'content' if stage == 'c-content' else 'baseline'
        else:
            d = v2_evidence(file); model = 'mistral-24b'; condition = 'baseline'
        pair = (model, condition)
        if pair in runs: raise ValueError('Duplicate model/condition')
        runs[pair] = (d, str(file))
    expected = {(m, c) for m in MODELS for c in ('baseline', 'content')}
    if set(runs) != expected: raise ValueError('Need exactly Qwen A x2, Mistral v2, and C x3 evidence bundles')
    software = {digest(d['run']['software']) for d, _ in runs.values()}
    if len(software) != 1: raise ValueError('Generation environments differ')
    # Match the same requests, profiles, models and ceilings within each model.
    for model in MODELS:
        old = runs[model, 'baseline'][0]['run']; new = runs[model, 'content'][0]['run']
        old_profile = old.get('profile', old.get('effective_profile'))
        if old_profile != new['profile']: raise ValueError('Sampling profile differs')
        old_limits = old.get('limits', old.get('protocol'))
        if any(old_limits[k] != value for k, value in new['limits'].items()): raise ValueError('Generation limits differ')
    candidates = []; technical = []; renderer = Renderer(node)
    try:
        for (model, condition), (d, path) in sorted(runs.items()):
            for r in d['records']:
                content = condition == 'content'; adapted = model == 'mistral-24b' and not content
                views = ('raw', 'fence_adapted') if adapted else ('primary',)
                assessments = {}
                for view in views:
                    a = evaluate(r, content, adapted=view == 'fence_adapted')
                    render = renderer.render(a)
                    technical.append(dict(model=model, condition=condition, view=view, id=r['id'],
                        robustness=r['item']['robustness'], technical_pass=bool(a['technical_pass'] and render['render_pass']),
                        mathematics=a['mathematics'], generation_seconds=r.get('generation_seconds'),
                        end_to_end_seconds=r.get('end_to_end_seconds'), output_tokens=r.get('output_tokens'),
                        temperature_state=r.get('temperature_state'), finish_reason=r.get('finish_reason')))
                    assessments[view] = a
                a = assessments['fence_adapted' if adapted else 'primary']
                if r['item']['robustness'] or r['id'] not in AUDIT_IDS: continue
                q = a['checks']['question'] if not a['assembly_errors'] else None
                candidates.append(dict(model=model, condition=condition, id=r['id'], language=r['item']['language'],
                    format=r['item']['brief']['format'], requirements=r['item']['brief'][r['item']['language']],
                    question=q, record_sha256=digest(r), evidence_sha256=digest(d),
                    manifest_sha256=digest(d['run']), extraction='outer_fence_only' if adapted else 'strict',
                    source_file=path))
    finally: renderer.close()
    if len(candidates) != 24: raise ValueError('Fixed audit must have 24 outputs')
    random.Random(551).shuffle(candidates)
    keys = {}; public = []; review = []
    for n, row in enumerate(candidates, 1):
        rid = f'AUDIT-{n:03d}'
        public.append({k:row[k] for k in ('language','format','requirements','question')} | {'review_id':rid})
        keys[rid] = {k:v for k,v in row.items() if k not in ('language','format','requirements','question')}
        review.append(dict(review_id=rid, record_sha256=row['record_sha256'], reviewer='', reviewer_role='student', reviewed='no',
            **{dim:'' for dim in DIMENSIONS}, independent_answer='', evidence=''))
    # Deliberately exclude provenance, automatic scores, and raw responses from public views.
    statements = [dict(review_id=c['review_id'], language=c['language'], format=c['format'], requirements=c['requirements'],
                       statement=c['question']['prompt'] if c['question'] else '[Unassessable: no strictly parseable exercise]') for c in public]
    requests = []
    for c in public:
        if c['question'] is None: continue
        requests.append(dict(request_id=c['review_id'], kind='audit', case=c))
        if keys[c['review_id']]['id'] in REPEAT_IDS:
            requests.append(dict(request_id=c['review_id']+'-repeat', kind='repeat', case=c))
    for c in controls():
        requests.append(dict(request_id='CONTROL-'+c['control_id'], kind='control',
                             case={k:c[k] for k in ('language','format','requirements','question')}))
    random.Random(552).shuffle(requests)
    output.mkdir(parents=True)
    (output/'sources').mkdir()
    sources=[]
    for (model, condition), (d, path) in sorted(runs.items()):
        name='sources/'+model+'-'+condition+'.json'
        (output/name).write_bytes(Path(path).read_bytes())
        sources.append(dict(path=name, evidence_sha256=digest(d), run=d['run'],
                            slurm=d.get('slurm',''), sessions=d.get('sessions',[])))
    atomic_json(output/'private-key.json', keys)
    atomic_json(output/'audit.json', dict(protocol=identity(), cases=public, requests=requests))
    atomic_json(output/'technical.json', dict(rows=technical, sources=sources))
    atomic_json(output/'control-key.json', controls())
    csv_write(output/'student-review.csv', review); csv_write(output/'statements-first.csv', statements)
    import html
    sections = []
    for c in public:
        fields = ''.join('<h3>'+html.escape(k)+'</h3><pre>'+html.escape(v)+'</pre>' for k,v in (c['question'] or {}).items() if isinstance(v,str))
        sections.append('<section><h2>'+c['review_id']+'</h2>'+fields+'</section>')
    (output/'full-review.html').write_text('<!doctype html><meta charset="utf-8"><title>Blinded student audit</title><style>body{max-width:900px;margin:40px auto;font:16px sans-serif}pre{white-space:pre-wrap}section{border-bottom:1px solid #ccc;padding:20px}</style>'+''.join(sections), encoding='utf-8')
    seal(output)
    return dict(outputs=len(public), judge_requests=len(requests), unassessable=sum(c['question'] is None for c in public))


def load_audit(folder):
    folder = Path(folder); audit = read_json(folder/'audit.json'); keys = read_json(folder/'private-key.json')
    if audit['protocol'] != identity(): raise ValueError('Changed pilot source or protocol; preserve the frozen package')
    if len(audit['cases']) != 24 or len(keys) != 24: raise ValueError('Incomplete audit')
    for source in read_json(folder/'technical.json')['sources']:
        if digest(read_json(folder/source['path'])) != source['evidence_sha256']: raise ValueError('Source evidence changed')
    # Bind every public exercise, request, and key to the frozen manifest written by prepare.
    seal = folder/'audit-seal.json'
    if not seal.exists(): raise ValueError('Missing audit seal')
    expected = read_json(seal)
    for name, checksum in expected.items():
        import hashlib
        if hashlib.sha256((folder/name).read_bytes()).hexdigest() != checksum: raise ValueError('Audit file changed: '+name)
    return audit, keys


def seal(folder):
    import hashlib
    folder = Path(folder)
    atomic_json(folder/'audit-seal.json', {name:hashlib.sha256((folder/name).read_bytes()).hexdigest()
        for name in ('audit.json','private-key.json','technical.json','control-key.json','statements-first.csv','full-review.html')})
