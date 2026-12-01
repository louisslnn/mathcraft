"""Offline fallback evaluation from reviewed evidence; never publish unreviewed content."""
from __future__ import annotations
import json
import statistics
import time
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json,digest
from .assembly import evaluate
from .evaluation import load_evidence,read_reviews,review_pass,percentile
from .rendering import Renderer


def build(files,reviews,output,node='node',samples=100):
    if samples<1:raise ValueError('Positive retrieval sample count required')
    output=Path(output)
    if output.exists():raise ValueError('Preserve previous bank evidence; choose a new directory')
    audit=read_reviews(reviews);entries={}
    for file in files:
        d=load_evidence(file);meta=d['run'];mh=digest(meta)
        for row in d['records']:
            if row['item']['robustness']:continue
            ident=(mh,row['base_seed'],row['id']);mc=row['item']['brief']['format']=='Multiple Choice'
            a=evaluate(row,meta['content_only'])
            if not a['technical_pass'] or a['mathematics']['status']=='target_failed':continue
            if not all(review_pass(audit[role].get(ident),mc) for role in audit):continue
            q=a['checks']['question'];uid=digest({'question':q,'language':row['item']['language']})
            entries[uid]={'question':q,'item':row['item'],'source_record_sha256':digest(row),
                          'assistant_review':audit['assistant'][ident],'teacher_review':audit['teacher'][ident]}
    if not entries:raise ValueError('No jointly reviewed content qualifies for the prepared-bank experiment')
    renderer=Renderer(node);approved=[]
    try:
        for entry in entries.values():
            row={'id':entry['item']['id'],'item':entry['item'],'response':json.dumps({'questions':[entry['question']]},ensure_ascii=False),
                 'status':'ok','finish_reason':'eos','final_response_status':'ok'}
            a=evaluate(row)
            if renderer.render(a)['render_pass']:approved.append((entry,row))
        if not approved:raise ValueError('No reviewed bank entries render successfully')
        timings=[]
        # Deterministic warm in-memory retrieval plus revalidation/rendering, not
        # a claim about deployed storage/network latency or unseen questions.
        for i in range(samples):
            start=time.perf_counter();entry,row=approved[i%len(approved)];a=evaluate(row);render=renderer.render(a)
            if not a['technical_pass'] or not render['render_pass']:raise ValueError('Bank regression during timing')
            timings.append(time.perf_counter()-start)
    finally:renderer.close()
    output.mkdir(parents=True)
    atomic_json(output/'reviewed-bank.json',{'scope':'Offline reviewed fallback; not deployed','entries':[e for e,_ in approved]})
    summary={'status':'offline prepared-bank evaluation','entries':len(approved),'samples':samples,
             'median_seconds':statistics.median(timings),'p95_seconds':percentile(timings,.95),
             'scope':'Warm local in-memory retrieval, deterministic validation and frontend rendering; no inference or production network latency',
             'latency_analysis':{'mode':'descriptive','pass_fail_thresholds':None}}
    atomic_json(output/'bank-summary.json',summary);return summary
