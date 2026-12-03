import itertools
import json
import statistics
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json,digest
from .protocol import DIMENSIONS,MODELS,CAPABILITIES

LABELS={'pass','fail','uncertain','not_applicable','unassessable'}
RANK={'C0':0,'C1':1,'C2':2,'C3':3,None:4}


def validate(a,task):
    if a['reviewed'] is not True:return False
    if a['reviewer_role']!='assistant_diagnostic' or not a['reviewer'].strip():raise ValueError('Assistant identity required; no human attribution')
    if type(a['assessable']) is not bool or a['correction_category'] not in RANK:raise ValueError('Invalid availability or correction category')
    if not a['correction_evidence'].strip():raise ValueError('Correction evidence required')
    if set(a['dimensions'])!=set(DIMENSIONS):raise ValueError('All dimensions required')
    for d,v in a['dimensions'].items():
        if v['label'] not in LABELS or not v['evidence'].strip():raise ValueError('Every label requires evidence')
        if v['label']=='not_applicable' and not (d=='revision' and task['kind']=='initial' or d=='choices' and task['brief']['format']!='Multiple Choice'):raise ValueError('Invalid not_applicable')
    if not a['assessable'] and (a['correction_category'] is not None or any(v['label']!='unassessable' for v in a['dimensions'].values())):raise ValueError('Unavailable outputs cannot receive mathematical verdicts')
    if a['correction_category'] in ('C0','C1') and any(v['label'] not in ('pass','not_applicable') for v in a['dimensions'].values()):raise ValueError('Usability approval requires all applicable criteria passing')
    if a['assessable'] and a['correction_category'] is None and not any(v['label'] in ('uncertain','unassessable') for v in a['dimensions'].values()):raise ValueError('Missing correction category without uncertainty')
    return True


def report(audit,assessments,output):
    audit=Path(audit);private=json.loads((audit/'private-map.json').read_text());reviews=json.loads(Path(assessments).read_text())
    entries={e['audit_id']:e for e in private['entries']}
    if len(reviews)!=len(entries) or {a['audit_id'] for a in reviews}!=set(entries):raise ValueError('Missing/duplicate assessment IDs')
    paired={};repeats=[];unreviewed=[]
    for a in reviews:
        e=entries[a['audit_id']];row=e['row']
        if not validate(a,row['task']):unreviewed.append(a['audit_id']);continue
        key=(row['model_key'],row['id'])
        if e['repeat']:repeats.append((key,a))
        else:paired[key]=(row,a)
    models={}
    for m in MODELS:
        observations=[(r,a) for (k,_),(r,a) in paired.items() if k==m]
        approved=lambda a:a['correction_category'] in ('C0','C1')
        summary=dict(planned=25,assessed=len(observations),usable=sum(approved(a) for _,a in observations),categories={c:sum(a['correction_category']==c for _,a in observations) for c in ('C0','C1','C2','C3')},mathematically_incorrect=sum(a['assessable'] and any(a['dimensions'][d]['label']=='fail' for d in ('answer','solution','construction')) for _,a in observations),uncertain_or_unavailable=25-len(observations)+sum(a['correction_category'] is None for _,a in observations))
        for kind,n in [('initial',15),('revision',10)]:
            subset=[(r,a) for r,a in observations if r['task']['kind']==kind]
            summary[kind]=dict(planned=n,assessed=len(subset),usable=sum(approved(a) for _,a in subset))
        summary['revision_transform_pass']=sum(r['task']['kind']=='revision' and a['dimensions']['revision']['label']=='pass' for r,a in observations)
        summary['complete_revision_chains']=sum(all((m,i) in paired and approved(paired[m,i][1]) for i in chain) for chain in [('P06','R01','R02'),('P14','R03'),('P01','R04'),('P13','R05'),('P05','R06'),('P10','R07'),('P15','R08'),('P11','R09'),('P08','R10')])
        summary['capabilities']={cap:{label:sum(any(a['dimensions'][d]['label']==label for d in dims) if label!='pass' else all(a['dimensions'][d]['label'] in ('pass','not_applicable') for d in dims) and any(a['dimensions'][d]['label']=='pass' for d in dims) for _,a in observations) for label in ('pass','fail','uncertain','unassessable')} for cap,dims in CAPABILITIES.items()}
        timings=[r['generation_seconds'] for e in private['entries'] if not e['repeat'] and (r:=e['row'])['model_key']==m and 'generation_seconds' in r]
        summary['latency_seconds']={'count':len(timings),'median':statistics.median(timings) if timings else None,'total':sum(timings)}
        summary['by_language']={lang:{'assessed':sum(r['task']['language']==lang for r,_ in observations),'usable':sum(r['task']['language']==lang and approved(a) for r,a in observations)} for lang in ('fr','en')}
        summary['dimension_counts']={d:{label:sum(a['dimensions'][d]['label']==label for _,a in observations) for label in sorted(LABELS)} for d in DIMENSIONS}
        models[m]=summary
    comparisons=[]
    for a,b in itertools.combinations(MODELS,2):
        result={'models':[a,b],'a_wins':0,'b_wins':0,'ties':0,'unresolved':0}
        for ident in [f'P{i:02}' for i in range(1,16)]+[f'R{i:02}' for i in range(1,11)]:
            if any((m,ident) not in paired or paired[m,ident][1]['correction_category'] is None for m in (a,b)):result['unresolved']+=1;continue
            x,y=[RANK[paired[m,ident][1]['correction_category']] for m in (a,b)]
            result['a_wins' if x<y else 'b_wins' if y<x else 'ties']+=1
        comparisons.append(result)
    order=sorted(MODELS,key=lambda m:(-models[m]['usable'],models[m]['mathematically_incorrect'],-models[m]['complete_revision_chains'],models[m]['latency_seconds']['median'] or float('inf')))
    best=order[0];s=models[best]
    # Conservative uncertainty interval; never promote a leader that unresolved outputs could overturn.
    certain=not unreviewed and all(s['usable']>models[m]['usable']+models[m]['uncertain_or_unavailable'] for m in order[1:])
    fully_resolved=all(not v['uncertain_or_unavailable'] for v in models.values()) and not unreviewed
    tied_scores=lambda m:(models[m]['usable'],models[m]['mathematically_incorrect'],models[m]['complete_revision_chains'],models[m]['latency_seconds']['median'])
    unique=all(tied_scores(best)!=tied_scores(m) for m in order[1:])
    repeat_results=[dict(model=k[0],task=k[1],same_labels=all(a['dimensions'][d]['label']==paired[k][1]['dimensions'][d]['label'] for d in DIMENSIONS),same_category=a['correction_category']==paired[k][1]['correction_category']) for k,a in repeats if k in paired]
    result=dict(status='complete' if not unreviewed else 'incomplete_review',measure='assistant-estimated usability; denominator 25 per model',models=models,paired=comparisons,repeat_checks=repeat_results,unreviewed=unreviewed,provisional_leader=best if (certain or fully_resolved and unique) else None,conclusion='Provisional comparison only; no teacher validation or classroom effectiveness established.')
    for m,meta in private.get('execution',{}).items():
        session=meta.get('session') or {};supervisor=meta.get('supervisor') or {};smoke=meta.get('smoke') or {}
        start=supervisor.get('generation_started_unix');end=supervisor.get('ended_unix')
        models[m]['phase_seconds']={'loading':session.get('load_seconds'),'smoke_generation':smoke.get('generation_seconds'),'scored_wall':end-start if start is not None and end is not None else None,'allocation_and_queue':'See downloaded Slurm accounting; not inferred from request sums'}
    result['assessment_sha256']=digest(reviews)
    result['statement_stage']=json.loads((audit/'statement-stage-sealed.json').read_text())
    if result['statement_stage']['sha256']!=digest(result['statement_stage']['answers']):raise ValueError('Statement-stage checksum mismatch')
    result['per_output']=[{'model':entries[a['audit_id']]['row']['model_key'],'task':entries[a['audit_id']]['row']['id'],'repeat':entries[a['audit_id']]['repeat'],'assessment':a} for a in reviews]
    result['execution']={m:{'statuses':{s:sum(e['row']['status']==s for e in private['entries'] if not e['repeat'] and e['row']['model_key']==m) for s in ('ok','error','blocked','interrupted','not_started')}} for m in MODELS}
    output=Path(output);output.mkdir(parents=True,exist_ok=False);atomic_json(output/'comparison.json',result)
    lines=['# Exercise authoring and revision comparison','',result['conclusion'],'','| Model | Usable / 25 | C0 | C1 | C2 | C3 | Uncertain/unavailable | Median generation (s) |','|---|---:|---:|---:|---:|---:|---:|---:|']
    for m,v in models.items():lines.append('| '+m+' | '+str(v['usable'])+' | '+' | '.join(str(v['categories'][c]) for c in ('C0','C1','C2','C3'))+' | '+str(v['uncertain_or_unavailable'])+' | '+str(v['latency_seconds']['median'])+' |')
    lines+=['','Provisional leader: '+str(result['provisional_leader'] or 'inconclusive'),'',f"Unreviewed assessments: {len(unreviewed)}. Repeat checks completed: {len(repeat_results)}/6.",'','See comparison.json for authoring/revision, language, capability, dimension, phase timings, per-output evidence and paired-task results. No output or teacher correction time is fabricated.']
    (output/'comparison.md').write_text('\n'.join(lines)+'\n')
    return result
