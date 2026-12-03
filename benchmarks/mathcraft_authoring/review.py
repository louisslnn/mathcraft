from __future__ import annotations
import html
import json
import random
import re
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest
from .protocol import DIMENSIONS, MODELS, identity, tasks

PATTERN=re.compile(r'(?m)^\s*(?:#{1,6}\s*)?(STATEMENT|OPTIONS|ANSWER|SOLUTION|HINT|TEACHER_NOTE)\s*:\s*')


def sections(text):
    matches=list(PATTERN.finditer(text));result={}
    for i,m in enumerate(matches):
        if m[1] in result:continue
        result[m[1]]=text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)].strip()
    return result


def statement(text):
    parts=sections(text)
    if parts.get('STATEMENT'):return parts['STATEMENT']
    # Conservative missing-heading fallback; do not expose an answer to statement-first review.
    stop=re.search(r'(?im)^\s*(?:ANSWER|SOLUTION|RÉPONSE|SOLUTION DÉTAILLÉE)\s*:',text)
    return text[:stop.start()].strip() if stop else ''


def load_exports(paths):
    result=[];seen=set();protocol=None
    for path in paths:
        bundle=json.loads(Path(path).read_text());run=bundle['run'];key=run['model_key']
        if key not in MODELS or key in seen:raise ValueError('One export per known model required')
        seen.add(key)
        if protocol is None:protocol=run['protocol']
        if run['protocol']!=protocol:raise ValueError('Mixed frozen protocols')
        ids=[r['id'] for r in bundle['records']]
        if len(ids)!=25 or set(ids)!={t['id'] for t in tasks()}:raise ValueError('Expected 25 unique planned records')
        for row in bundle['records']:
            if bundle['record_sha256'].get(row['id'])!=digest(row):raise ValueError('Evidence checksum mismatch')
            if row['model_key']!=key:raise ValueError('Model identity mismatch')
            result.append(row)
    if seen!=set(MODELS):raise ValueError('Supply all three exports, including partial ones')
    return result,protocol


def page(path,items,title):
    body=''.join('<article><h2>'+html.escape(i['audit_id'])+'</h2><pre>'+html.escape(i['text'])+'</pre></article>' for i in items)
    Path(path).write_text('<!doctype html><meta charset="utf-8"><title>'+html.escape(title)+'</title><style>body{font:17px system-ui;max-width:1000px;margin:40px auto}pre{white-space:pre-wrap;line-height:1.5}article{border-bottom:1px solid #aaa;padding:16px}</style><h1>'+html.escape(title)+'</h1>'+body)


def prepare(paths,output):
    rows,protocol=load_exports(paths);output=Path(output);output.mkdir(parents=True,exist_ok=False)
    bykey={(r['model_key'],r['id']):r for r in rows}
    entries=[(r,False) for r in rows]+[(bykey[m,i],True) for m in sorted(MODELS) for i in ('P06','R02')]
    random.Random(551).shuffle(entries)
    private=[];public=[];answers=[]
    for n,(row,repeat) in enumerate(entries,1):
        aid=f'AUDIT-{n:03}';task=next(t for t in tasks() if t['id']==row['id'])
        ancestors=[];parent=task['parent']
        while parent:
            pr=bykey[row['model_key'],parent];pt=next(t for t in tasks() if t['id']==parent)
            ancestors.insert(0,{'request':pt['request'],'statement':statement(pr.get('response','')) or '[statement unavailable]'})
            parent=pt['parent']
        text=json.dumps(dict(language=task['language'],level=task['brief']['level'],format=task['brief']['format'],difficulty=task['brief']['difficulty'],objective=task['objective'],curriculum=task['curriculum'],request=task['request'],prior_statements=ancestors,statement=statement(row.get('response','')) or '[No safely extracted statement; mark unassessable at this stage.]'),ensure_ascii=False,indent=2)
        public.append(dict(audit_id=aid,text=text))
        private.append(dict(audit_id=aid,row=row,repeat=repeat))
        answers.append(dict(audit_id=aid,reviewed=False,independent_answer='',calculations='',extraction_status='unassessed',reviewer=''))
    execution={}
    for path in paths:
        bundle=json.loads(Path(path).read_text())
        execution[bundle['run']['model_key']]={k:bundle.get(k) for k in ('supervisor','session','smoke')}
    atomic_json(output/'private-map.json',{'protocol':protocol,'entries':private,'execution':execution})
    page(output/'statements-first.html',public,'Authoring study: solve statements first')
    atomic_json(output/'independent-solutions.json',answers)
    return {'outputs':75,'repeat_assessments':6,'directory':str(output),'next':'Complete independent-solutions.json before unlock-full'}


def unlock(output,solutions):
    output=Path(output)
    if (output/'full-review.html').exists():raise ValueError('Full review already unlocked; preserve the first statement-only assessment')
    private=json.loads((output/'private-map.json').read_text());answers=json.loads(Path(solutions).read_text());expected={e['audit_id'] for e in private['entries']}
    if len(answers)!=len(expected) or {a['audit_id'] for a in answers}!=expected:raise ValueError('Incomplete/duplicate independent solution IDs')
    for a in answers:
        if a['reviewed'] is not True or a['extraction_status'] not in ('extracted','unassessable') or not all(str(a[k]).strip() for k in ('independent_answer','calculations','reviewer')):raise ValueError('Every statement requires an independent answer or explicit unassessable explanation, calculations and reviewer')
    atomic_json(output/'statement-stage-sealed.json',{'answers':answers,'sha256':digest(answers)})
    displays=[];review=[]
    mapping={e['audit_id']:e for e in private['entries']}
    for a in answers:
        entry=mapping[a['audit_id']];r=entry['row'];t=r['task'];parts=sections(r.get('response',''))
        # Parent content is necessary to assess the transformation, but appears only AFTER statement solving.
        lineage=[{'request':m['content']} for m in r.get('messages',[]) if m['role']=='user']
        parent_outputs=[m['content'] for m in r.get('messages',[]) if m['role']=='assistant']
        displays.append(dict(audit_id=a['audit_id'],text=json.dumps(dict(requests=lineage,parent_outputs=parent_outputs,response=r.get('response',''),availability=r['status'],finish_reason=r.get('finish_reason'),independent_solution=a,delivery_flags=[f'missing_{s}' for s in ('STATEMENT','ANSWER','SOLUTION','HINT','TEACHER_NOTE') if not parts.get(s)]),ensure_ascii=False,indent=2)))
        review.append(dict(audit_id=a['audit_id'],reviewed=False,reviewer='',reviewer_role='assistant_diagnostic',assessable=None,correction_category=None,correction_evidence='',dimensions={d:{'label':'unassessed','evidence':''} for d in DIMENSIONS}))
    page(output/'full-review.html',displays,'Authoring study: complete diagnostic assessment')
    atomic_json(output/'assessments.json',review)
    return {'assessments':len(review),'statement_stage_sealed':True}
