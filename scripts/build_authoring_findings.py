"""Validate real run provenance and write transparent supplemental findings.
Does not regenerate outputs or alter frozen campaign source/pointwise judgments.
"""
import csv
import hashlib
import json
from pathlib import Path
import statistics
from benchmarks.mathcraft.common import atomic_json,digest
from benchmarks.mathcraft_authoring.protocol import identity,tasks,messages
from benchmarks.mathcraft_authoring.review import load_exports

REPO=Path(__file__).resolve().parent.parent
DOWNLOAD=REPO/'Benchmarking open weight models/benchmark-authoring-revision-v1/downloaded'
AUDIT=REPO/'output/benchmarking/authoring-revision-v1-review'
REPORT=REPO/'output/benchmarking/authoring-revision-v1-comparison'


def build():
    paths=sorted((DOWNLOAD/'results').glob('*/evidence.json'))
    rows,protocol=load_exports(paths)
    if protocol!=identity():raise ValueError('Current frozen source differs from actual run')
    proof=[];execution={}
    for path in paths:
        bundle=json.loads(path.read_text());model=bundle['run']['model_key'];records={r['id']:r for r in bundle['records']}
        if bundle['supervisor']['exit_code']!=0:raise ValueError('Worker did not exit cleanly')
        for task in tasks():
            row=records[task['id']]
            if row['task']!=task or row['messages']!=messages(task,records):raise ValueError('Task/conversation differs from frozen request')
            token=json.loads((path.parent/'tokens'/f"{task['id']}.json").read_text())
            if any(row[k]!=v for k,v in token.items()):raise ValueError('Predecode token record differs from exported evidence')
        session=bundle['session'];sup=bundle['supervisor']
        execution[model]=dict(job_id=bundle['run']['slurm_job_id'],attempts=len(records),normal_eos=sum(r['finish_reason']=='eos' for r in records.values()),length=sum(r['finish_reason']=='length' for r in records.values()),timeout=sum(r['finish_reason']=='timeout' for r in records.values()),load_minutes=session['load_seconds']/60,smoke_seconds=bundle['smoke']['generation_seconds'],scored_wall_minutes=(sup['ended_unix']-sup['generation_started_unix'])/60,request_generation_sum_minutes=sum(r['generation_seconds'] for r in records.values())/60,mean_request_seconds=statistics.mean(r['generation_seconds'] for r in records.values()),median_request_seconds=statistics.median(r['generation_seconds'] for r in records.values()),started=sup['generation_started_unix'],ended=sup['ended_unix'])
        proof.append({'model':model,'export_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'record_hashes_verified':25,'token_captures_verified':25,'actual_conversations_verified':25,'source_identity_verified':True})
    sealed=json.loads((AUDIT/'statement-stage-sealed.json').read_text())
    if sealed['sha256']!=digest(sealed['answers']):raise ValueError('Sealed statement stage changed')
    report=json.loads((REPORT/'comparison.json').read_text());assessed=json.loads((AUDIT/'assessments.json').read_text())
    if report['assessment_sha256']!=digest(assessed):raise ValueError('Report does not match current pointwise assessments')
    if report['status']!='complete' or len(report['per_output'])!=81:raise ValueError('Incomplete review')
    primary=[r for r in report['per_output'] if not r['repeat']]
    if len(primary)!=75:raise ValueError('Repeat contamination')
    extra=dict(verification=proof,execution=execution,scored_phase_span_minutes=(max(x['ended'] for x in execution.values())-min(x['started'] for x in execution.values()))/60,assessment_role='assistant_diagnostic',controls_scope='known-answer authored sanity checks; not blind evaluator validation',repeats_scope='same-session recognizable duplicates; not independent reliability',frameworks={'measurement_theory':'background construct -> six defined capabilities -> rubric/calculation instruments -> output-level observations; teacher correction burden remains a proxy','ECBD':'capability, content, adaptation, assembly, evidence worksheet frozen in campaign README','LLJ_Cards':'context, criteria, prototyping, pipeline, evaluation documented with actual departures in assessment-method.md'})
    # Sensitivity reclassifications are illustrative upper bounds, never replacements.
    def scores(extra_ids=(),removed_ids=()):
        return {m:sum(r['model']==m and ((r['assessment']['correction_category'] in ('C0','C1') and r['assessment']['audit_id'] not in removed_ids) or r['assessment']['audit_id'] in extra_ids) for r in primary) for m in execution}
    extra['sensitivity']={
        'frozen_rubric':scores(),
        'accept_candidate_only_graph_arguments':scores(('AUDIT-018','AUDIT-056','AUDIT-052','AUDIT-054')),
        'also_accept_Mistral_domain_and_implicit_harder_measurement':scores(('AUDIT-018','AUDIT-056','AUDIT-052','AUDIT-054','AUDIT-057','AUDIT-051')),
        'strict_translation_disallow_incidental_key_repair':scores(removed_ids=('AUDIT-010',)),
        'combined_consistent_alternatives':scores(('AUDIT-018','AUDIT-056','AUDIT-052','AUDIT-054','AUDIT-057','AUDIT-051'),('AUDIT-010',))}
    extra['sensitivity_note']='Illustrative alternative readings, not a preregistered robustness test or confidence interval. Do not combine incompatible assumptions to claim certain superiority. Applying these alternatives together consistently gives Qwen27=8, Mistral=7, Qwen9B=1; these limited sensitivity examples do not establish robustness to all reasonable teacher judgments.'
    atomic_json(REPORT/'supplementary.json',extra)
    with (REPORT/'per-output.csv').open('w',newline='') as stream:
        dims=list(assessed[0]['dimensions']);fields=['model','task','audit_id','category','finish_reason','independent_answer',*dims,'correction_evidence']
        w=csv.DictWriter(stream,fieldnames=fields,lineterminator="\n");w.writeheader()
        bykey={(r['model_key'],r['id']):r for r in rows};solves={a['audit_id']:a for a in sealed['answers']}
        for row in sorted(primary,key=lambda r:(r['model'],r['task'])):
            a=row['assessment'];w.writerow(dict(model=row['model'],task=row['task'],audit_id=a['audit_id'],category=a['correction_category'],finish_reason=bykey[row['model'],row['task']]['finish_reason'],independent_answer=solves[a['audit_id']]['independent_answer'],correction_evidence=a['correction_evidence'],**{d:a['dimensions'][d]['label'] for d in dims}))
    source_status={'date':'2026-12-03','source_protocol_sha256':protocol['source_sha256'],'verified_outputs':75,'review_rows':81,'known_controls':8,'eos_outputs':sum(e['normal_eos'] for e in execution.values()),'capped_outputs':sum(e['length']+e['timeout'] for e in execution.values()),'raw_evidence_unchanged':True}
    atomic_json(REPO/'output/validation/authoring-revision-v1/real-run-validation.json',source_status)
    return extra

if __name__=='__main__':print(json.dumps(build(),indent=2))
