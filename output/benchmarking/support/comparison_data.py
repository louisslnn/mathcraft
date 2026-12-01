"""Verify four actual evidence bundles and summarize immutable first attempts."""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / 'Benchmarking open weight models'
sys.path.insert(0, str(ROOT))
from benchmarks.mathcraft.common import digest, models, source_fingerprint
from benchmarks.mathcraft.suite import load_items, messages
from benchmarks.mathcraft.scoring import parse_question, unique_object

ORDER = ('qwen-math-7b','qwen-9b','qwen-27b','mistral-24b')
LABELS = {'qwen-math-7b':'Qwen Math 7B','qwen-9b':'Qwen 9B','qwen-27b':'Qwen 27B','mistral-24b':'Mistral 24B'}

def load_all():
    expected=load_items('generation'); ids=[r['id'] for r in expected]
    review=json.loads((FOLDER/'content-review.json').read_text())
    runs={}; summaries={}
    for path in sorted(FOLDER.glob('*benchmark-evidence.json')):
        raw=path.read_bytes(); d=json.loads(raw); meta=d['run']; key=meta['model']['key']; rows=d['records']
        if key in runs or key not in ORDER: raise ValueError('Duplicate or unknown model evidence')
        assert meta['model']==models()[key] and meta['selection']=='generation' and meta['scored']
        assert meta['items_sha256']==digest(expected)
        assert [r['id'] for r in rows]==ids
        for r,e in zip(rows,expected):
            assert r['item']==e and r['messages']==messages(e)
            assert r['model_key']==key and r['attempt']==1 and r['backend']=='transformers' and r['scored']
        assessed=review['models'][key]
        assert assessed['evidence_sha256']==hashlib.sha256(raw).hexdigest()
        assert [r['id'] for r in assessed['cases']]==ids
        for row,a in zip(rows,assessed['cases']):
            assert hashlib.sha256(row['response'].encode()).hexdigest()==a['response_sha256']
        accounting=list(csv.DictReader(io.StringIO(d['slurm']),delimiter='|'))
        jobs=[j for j in accounting if '.' not in j['JobID']]
        assert jobs and all(j['State']=='COMPLETED' and j['ExitCode']=='0:0' for j in jobs)
        elapsed=0
        for j in jobs:
            value=j['Elapsed'];days=0
            if '-' in value: ds,value=value.split('-');days=int(ds)
            h,m,s=map(int,value.split(':'));elapsed+=days*86400+h*3600+m*60+s
        cases=[]
        for r,a in zip(rows,assessed['cases']):
            _,errors=parse_question(r['response'],r['item'])
            try:
                json.loads(r['response'],object_pairs_hook=unique_object,
                           parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
                valid=True
            except (ValueError,TypeError):valid=False
            content=all(a[k]=='P' for k in ('problem','answer','hint')) and r['finish_reason']=='eos'
            cases.append(dict(a,contract_pass=not errors,contract_errors=errors,json_valid=valid,
                              content_pass=content,combined_pass=content and not errors,
                              generation_seconds=r['generation_seconds'],output_tokens=r['output_tokens'],
                              finish_reason=r['finish_reason']))
        ordinary=[r for r in cases if not r['robustness']]
        seconds=sum(r['generation_seconds'] for r in rows)
        tokens=sum(r['output_tokens'] for r in rows)
        summaries[key] = {
            'job_ids':[j['JobID'] for j in jobs], 'allocation_seconds':elapsed,
            'allocation_gpu_minutes':elapsed*meta['model']['gpus']/60,
            'generation_seconds_all25':seconds,'generation_gpu_minutes_all25':seconds*meta['model']['gpus']/60,
            'generation_seconds_curriculum':sum(r['generation_seconds'] for r in ordinary),
            'output_tokens':tokens,'tokens_per_second':tokens/seconds,
            'mean_generation_seconds':seconds/25,'median_generation_seconds':statistics.median(r['generation_seconds'] for r in rows),
            'peak_allocated_gib_per_gpu':[max(r['peak_allocated_bytes'][i] for r in rows)/2**30 for i in range(meta['model']['gpus'])],
            'eos':sum(r['finish_reason']=='eos' for r in rows), 'truncations':sum(r['finish_reason']=='length' for r in rows),
            'statuses':dict(Counter(r['status'] for r in rows)),
            'json_valid_curriculum':sum(r['json_valid'] for r in ordinary),
            'contract_curriculum':sum(r['contract_pass'] for r in ordinary),
            'contract_all25':sum(r['contract_pass'] for r in cases),
            'content_curriculum':sum(r['content_pass'] for r in ordinary),
            'combined_curriculum':sum(r['combined_pass'] for r in ordinary),
            'labels':{k:dict(Counter(r[k] for r in ordinary)) for k in ('problem','answer','hint')},
            'language':{lang:{k:sum(r[k]=='P' and r['language']==lang for r in ordinary) for k in ('problem','answer','hint')} for lang in ('fr','en')},
            'cases':cases, 'source_file':path.name, 'evidence_sha256':hashlib.sha256(raw).hexdigest(),
            'markdown_fence_count':sum(r['response'].lstrip().startswith('```') for r in rows),
        }
        runs[key]=d
    assert set(runs)==set(ORDER)
    reference=runs['qwen-9b']['run']
    for data in runs.values():
        assert all(data['run'][k]==reference[k] for k in ('source_sha256','items_sha256','protocol','software'))
    return runs,summaries,review

if __name__=='__main__':
    runs,summaries,review=load_all()
    for k in ORDER:
        s=summaries[k]
        print(k,'content',s['content_curriculum'],'combined',s['combined_curriculum'],
              'answers',s['labels']['answer'],'language',s['language'],'markdown',s['markdown_fence_count'])
