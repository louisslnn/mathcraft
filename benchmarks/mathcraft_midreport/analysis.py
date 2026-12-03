from __future__ import annotations
import csv
import io
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest, read_json, read_jsonl
from benchmarks.mathcraft_v3.evaluation import percentile
from .protocol import DIMENSIONS
from .data import load_audit
from .judge import parse_judgment


def passes(labels):
    return all(labels[d] == 'pass' for d in DIMENSIONS if d != 'multiple_choice') and labels['multiple_choice'] in ('pass','not_applicable')


def students(path, keys, cases):
    result = {}; seen=set()
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            rid=row['review_id']
            if rid not in keys or rid in seen: raise ValueError('Unknown or duplicate student review')
            seen.add(rid)
            if row['record_sha256'] != keys[rid]['record_sha256']: raise ValueError('Student review hash mismatch')
            if row['reviewer_role'] != 'student': raise ValueError('Student reviews cannot be labeled teacher or assistant')
            if row['reviewed'] not in ('yes','no'): raise ValueError('Reviewed must be yes/no')
            if row['reviewed']=='no': continue
            if not row['reviewer'].strip() or not row['independent_answer'].strip() or not row['evidence'].strip():
                raise ValueError('Completed student review requires identity, independent answer, evidence')
            labels = {d:row[d] for d in DIMENSIONS}
            if cases[rid]['question'] is None:
                if any(x != 'unassessable' for x in labels.values()): raise ValueError('Missing content must be unassessable')
            else:
                parse_judgment(__import__('json').dumps(dict(labels=labels,independent_answer=row['independent_answer'],
                    evidence={d:row['evidence'] for d in DIMENSIONS})), cases[rid]['format'])
            result[rid]=row
    return result


def accounting(texts):
    jobs={}
    for text in texts:
        for row in csv.DictReader(io.StringIO(text),delimiter='|'):
            if not row.get('JobID','').isdigit(): continue
            try:
                days=0; elapsed=row['Elapsed']
                if '-' in elapsed: day,elapsed=elapsed.split('-');days=int(day)
                parts=list(map(int,elapsed.split(':')))
                seconds=days*86400+sum(v*60**i for i,v in enumerate(reversed(parts)))
                import re
                gpu=re.search(r'(?:^|,)gres/gpu=(\d+)(?:,|$)',row['AllocTRES'])
                jobs[row['JobID']]=dict(state=row['State'], allocated_gpu_hours=seconds*int(gpu[1])/3600 if gpu else None)
            except (KeyError,ValueError): continue
    values=[r['allocated_gpu_hours'] for r in jobs.values() if r['allocated_gpu_hours'] is not None]
    return dict(jobs=jobs, allocated_gpu_hours=sum(values) if values else None, note='Deduplicated parent allocations; includes loading and idle time')


def summarize(folder, judge_dir, output):
    folder=Path(folder); judge_dir=Path(judge_dir); output=Path(output)
    if output.exists(): raise ValueError('Choose a new report directory')
    audit, keys=load_audit(folder); cases={c['review_id']:c for c in audit['cases']}
    human=students(folder/'student-review.csv',keys,cases)
    expected={r['request_id']:r for r in audit['requests']}; judged={}; failures=Counter()
    rows=read_jsonl(judge_dir/'records.jsonl')
    run=read_json(judge_dir/'run.json') if (judge_dir/'run.json').exists() else None
    if rows and (run is None or run['protocol'] != audit['protocol'] or run['audit_sha256'] != digest(audit)):
        raise ValueError('Judge identity differs from audit')
    seen=set()
    for row in rows:
        rid=row['request_id']
        if rid in seen or rid not in expected or row['request_sha256'] != digest(expected[rid]) or row['run_sha256'] != digest(run):
            raise ValueError('Judge evidence identity mismatch or duplicate')
        seen.add(rid)
        if row['status']=='ok':
            if row.get('finish_reason') != 'eos': raise ValueError('Non-completion labeled successful')
            parsed=parse_judgment(row['response'],expected[rid]['case']['format'])
            if parsed != row['judgment']: raise ValueError('Changed parsed judge output')
            judged[rid]=parsed
        else: failures[row['status']]+=1
    technical=read_json(folder/'technical.json'); groups=defaultdict(list)
    for row in technical['rows']:
        if not row.get('robustness'): groups[(row['model'],row['condition'],row['view'])].append(row)
    generation=[]
    for (model,condition,view), group in sorted(groups.items()):
        warm=[r['end_to_end_seconds'] for r in group if r['temperature_state']=='warm' and r['end_to_end_seconds'] is not None]
        times=[r['generation_seconds'] for r in group if r['generation_seconds'] is not None]
        generation.append(dict(model=model,condition=condition,view=view,n=len(group),technical_pass=sum(r['technical_pass'] for r in group),
            mathematics=dict(Counter(r['mathematics']['status'] for r in group)),
            warm_latency=dict(n=len(warm),median=statistics.median(warm) if warm else None,p95=percentile(warm,.95)),
            generation_latency=dict(n=len(times),median=statistics.median(times) if times else None,p95=percentile(times,.95)),
            output_tokens=sum(r['output_tokens'] or 0 for r in group)))
    agreement=defaultdict(Counter); agreement_labels=defaultdict(lambda:defaultdict(Counter)); audit_counts=defaultdict(Counter)
    disagreements=[]; examples=[]; repeats=Counter(); controls=[]
    tech_index={(r['model'],r['condition'],r['id']):r for r in technical['rows'] if r['view']!='raw'}
    for rid,c in cases.items():
        k=keys[rid]; group=k['model']+'/'+k['condition']; count=audit_counts[group];count['selected']+=1
        h=human.get(rid); j=judged.get(rid)
        if c['question'] is None: count['unassessable']+=1
        if h:
            count['human_reviewed']+=1
            for dim in DIMENSIONS: count[dim+':'+h[dim]]+=1
            content_pass=passes(h)
            count['human_content_pass']+=content_pass
            tech=tech_index[(k['model'],k['condition'],k['id'])]
            count['combined_pass']+=bool(content_pass and tech['technical_pass'] and tech['mathematics']['status']!='target_failed')
            if not content_pass and len(examples)<6: examples.append(dict(review_id=rid,model=k['model'],condition=k['condition'],student_evidence=h['evidence']))
        if j:
            count['judge_scored']+=1
            for dim in DIMENSIONS: count['judge:'+dim+':'+j['labels'][dim]]+=1
        if h and j and c['question'] is not None:
            for bucket in ('all', 'mistral_self' if k['model']=='mistral-24b' else 'qwen_cross_family', c['language']):
                stats=agreement[bucket];stats['paired_outputs']+=1
                for dim in DIMENSIONS:
                    a=h[dim];b=j['labels'][dim]
                    if a=='not_applicable': continue
                    stats['labels']+=1;stats['matches']+=a==b
                    stats['judge_uncertain']+=b=='uncertain'
                    stats['human_nonpasses']+=a!='pass'
                    stats['false_approvals']+=a!='pass' and b=='pass'
                    agreement_labels[bucket][dim][a+' -> '+b]+=1
                stats['output_false_approvals']+=passes(j['labels']) and not passes(h)
            if any(h[d]!=j['labels'][d] for d in DIMENSIONS):
                disagreements.append(dict(review_id=rid,model=k['model'],condition=k['condition'],student={d:h[d] for d in DIMENSIONS},judge=j))
        rep=judged.get(rid+'-repeat')
        if j and rep:
            repeats['paired_outputs']+=1;repeats['exact_output_matches']+=j['labels']==rep['labels']
            for dim in DIMENSIONS:
                if j['labels'][dim]=='not_applicable':continue
                repeats['labels']+=1;repeats['matches']+=j['labels'][dim]==rep['labels'][dim]
    for c in read_json(folder/'control-key.json'):
        j=judged.get('CONTROL-'+c['control_id'])
        controls.append(dict(control_id=c['control_id'],expected=c['expected'],observed=j,
                             exact_match=j['labels']==c['expected'] if j else None))
    for stats in agreement.values():
        stats['agreement_rate']=stats['matches']/stats['labels'] if stats['labels'] else None
        stats['false_approval_rate']=stats['false_approvals']/stats['human_nonpasses'] if stats['human_nonpasses'] else None
        stats['judge_uncertainty_rate']=stats['judge_uncertain']/stats['labels'] if stats['labels'] else None
    texts=[s['slurm'] for s in technical['sources']]
    if (judge_dir/'slurm.txt').exists():texts.append((judge_dir/'slurm.txt').read_text())
    summary=dict(robustness_probes=[r for r in technical['rows'] if r.get('robustness')], status='exploratory single-seed student-audited pilot',generation=generation,audit=dict(audit_counts),
        agreement=dict(agreement),agreement_confusion={k:dict(v) for k,v in agreement_labels.items()},repeat_consistency=dict(repeats),controls=controls,
        judge_coverage=dict(planned_maximum=44,excluded_unassessable_requests=44-len(expected),expected=len(expected),recorded=len(rows),successful=len(judged),missing=len(expected)-len(rows),failures=dict(failures)),
        allocation=accounting(texts), allocation_by_phase=dict(
            historical=accounting([s['slurm'] for s in technical['sources'] if s['run'].get('stage')!='c-content']),
            new_generation=accounting([s['slurm'] for s in technical['sources'] if s['run'].get('stage')=='c-content']),
            judge=accounting([(judge_dir/'slurm.txt').read_text()] if (judge_dir/'slurm.txt').exists() else [])), limitations=['Four fixed requests per generator/condition; not a representative curriculum sample.',
        'Student references are fallible; no teacher validation or learning-outcome evidence.', 'Mistral judges its own generated content; self-family bias is not causally isolated.',
        'Missing, uncertain and unsupported results are not passes. Repeats use greedy decoding and test repeat consistency, not prompt robustness.',
        'No model promotion; latency is descriptive.'])
    output.mkdir(parents=True);atomic_json(output/'summary.json',summary);atomic_json(output/'disagreements.json',disagreements)
    atomic_json(output/'failure-examples.json',examples)
    lines=['# Mid-project pilot results','',summary['status'],'','## Technical results','', '| Model | Condition/view | Passes | Curriculum requests |','|---|---|---:|---:|']
    lines += [f"| {r['model']} | {r['condition']}/{r['view']} | {r['technical_pass']} | {r['n']} |" for r in generation]
    lines += ['','## Audit coverage','',f"Student reviewed: {len(human)}/24. Judge successful: {len(judged)}/{len(expected)} requests.",
              '', 'See summary.json for dimension-level student/judge scores, agreement denominators, repeat consistency, control results, timing and allocation.',
              '', '## Limits','']+['- '+x for x in summary['limitations']]
    lines += ['', '## Student content audit', '', '| Model/condition | Reviewed | Content passes | Combined passes | Selected |', '|---|---:|---:|---:|---:|']
    lines += [f"| {key} | {r.get('human_reviewed',0)} | {r.get('human_content_pass',0)} | {r.get('combined_pass',0)} | {r['selected']} |" for key,r in sorted(audit_counts.items())]
    lines += ['', '## Judge agreement with students', '', '| Group | Paired outputs | Matching labels / compared | False approvals / student nonpasses |', '|---|---:|---:|---:|']
    lines += [f"| {key} | {r['paired_outputs']} | {r['matches']}/{r['labels']} | {r['false_approvals']}/{r['human_nonpasses']} |" for key,r in sorted(agreement.items())]
    lines += ['', f"Repeat consistency: {repeats['matches']}/{repeats['labels']} applicable labels across {repeats['paired_outputs']} output pairs.",
              f"Controls with exact expected labels: {sum(c['exact_match'] is True for c in controls)}/{sum(c['exact_match'] is not None for c in controls)} scored; eight planned.",
              '', '## Allocated GPU-hours', '', 'Historical baselines and the new campaign are separated below; missing accounting is unavailable, not zero.']
    for phase,value in summary['allocation_by_phase'].items():
        lines.append(f"- {phase}: {value['allocated_gpu_hours']} ({len(value['jobs'])} recorded parent jobs)")
    lines += ['', '## Representative student-identified failures', '']
    lines += [f"- {e['review_id']} ({e['model']}, {e['condition']}): {e['student_evidence']}" for e in examples] or ['No reviewed failures recorded.']
    (output/'report.md').write_text('\n'.join(lines)+'\n')
    return summary
