from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from benchmarks.mathcraft.common import atomic_json, digest, read_jsonl
from .protocol import identity, tasks, messages, seed, LIMITS


def append_record(path,row):
    from benchmarks.mathcraft.common import canonical
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a") as f:
        f.write(canonical(row)+"\n");f.flush();os.fsync(f.fileno())


def recover(output):
    output=Path(output)
    rows=read_jsonl(output/'records.jsonl');seen={r['id'] for r in rows}
    for start in read_jsonl(output/'started.jsonl'):
        if start['id'] not in seen:
            token_path=output/'tokens'/f"{start['id']}.json"
            tokens=json.loads(token_path.read_text()) if token_path.exists() else {}
            rows.append({**start,**tokens,'status':'interrupted','response':'','error':'Started attempt interrupted; no retry'})
            seen.add(start['id'])
    for task in tasks():
        if task['id'] not in seen:
            rows.append(dict(id=task['id'],model_key=json.loads((output/'run.json').read_text())['model_key'],status='not_started',response='',task=task))
    return rows


def export(output,destination):
    output=Path(output)
    state=json.loads((output/'supervisor.json').read_text()) if (output/'supervisor.json').exists() else {}
    if state.get('state')!='terminated':
        job=json.loads((output/'run.json').read_text())['slurm_job_id']
        accounting=subprocess.check_output(['sacct','-j',job,'--noheader','--parsable2','--format=JobID,State,ExitCode,Elapsed,AllocTRES'],text=True)
        parents=[line.split('|') for line in accounting.splitlines() if line.split('|')[0]==job]
        terminal={'COMPLETED','FAILED','CANCELLED','TIMEOUT','OUT_OF_MEMORY','NODE_FAIL','PREEMPTED','BOOT_FAIL','DEADLINE','REVOKED'}
        if len(parents)!=1 or parents[0][1].split()[0].split('+')[0] not in terminal:raise ValueError('Cannot export an unconfirmed/running job')
        state={'state':'terminated','reason':'externally_interrupted','accounting':accounting}
    rows=recover(output)
    if len(rows)!=25 or {r['id'] for r in rows}!={t['id'] for t in tasks()}:raise ValueError('Duplicate/invalid attempt ledger')
    payload=dict(run=json.loads((output/'run.json').read_text()),supervisor=state,records=rows,smoke=json.loads((output/'smoke.json').read_text()) if (output/'smoke.json').exists() else None,session=json.loads((output/'session.json').read_text()) if (output/'session.json').exists() else None)
    payload['record_sha256']={r['id']:digest(r) for r in rows}
    atomic_json(destination,payload)
    return dict(path=str(destination),statuses={s:sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})})


def worker(key,cache,output,environment_lock):
    from .backend import Backend
    from benchmarks.mathcraft_v2.runner import software
    output=Path(output);session={'state':'loading','load_started_unix':time.time()}
    atomic_json(output/'session.json',session)
    try:
        expected=json.loads(Path(environment_lock).read_text());actual=software()
        if expected!=actual:raise ValueError('Environment differs from existing Narval lock')
        backend=Backend(key,cache,LIMITS)
        session.update(load_seconds=time.time()-session['load_started_unix'],backend=backend.details,software=actual)
        atomic_json(output/'session.json',session)
        smoke_messages=[{'role':'system','content':identity()['system']},{'role':'user','content':'Create a very short French Secondary II linear equation exercise with statement, answer, solution, hint and teacher note. No choices.'}]
        smoke=backend.generate(smoke_messages,seed('smoke'),lambda raw:atomic_json(output/'smoke-tokens.json',raw))
        atomic_json(output/'smoke.json',smoke)
        from .review import sections
        if smoke['finish_reason']!='eos' or smoke['final_response_status']!='ok' or any(not sections(smoke['response']).get(s,'').strip() for s in ('STATEMENT','ANSWER','SOLUTION','HINT','TEACHER_NOTE')):
            raise ValueError('Smoke exercise incomplete or undecodable; scored generation not started')
        # Verify real multi-turn template support before scoring any request.
        backend.tokenizer.encode(smoke_messages+[{'role':'assistant','content':smoke['response']},{'role':'user','content':'Translate the complete exercise into English.'}])
        atomic_json(output/'ready.json',{'generation_started_unix':time.time()})
        records={}
        for task in tasks():
            if task['parent'] and not usable_parent(records[task['parent']]):
                row=dict(id=task['id'],task=task,model_key=key,status='blocked',response='',error='Parent has no usable response; no substitution',parent=task['parent'])
                append_record(output/'records.jsonl',row);records[task['id']]=row;continue
            chat=messages(task,records)
            row=dict(id=task['id'],task=task,model_key=key,messages=chat,seed=seed(task['id']),status='started',started_unix=time.time())
            append_record(output/'started.jsonl',row)
            def capture(raw):
                atomic_json(output/'tokens'/f"{task['id']}.json",raw)
            try:
                result=backend.generate(chat,row['seed'],capture)
                row.update(result,status='ok')
            except Exception as exc:
                token_path=output/'tokens'/f"{task['id']}.json"
                if token_path.exists():row.update(json.loads(token_path.read_text()))
                row.update(status='error',response='',error_type=type(exc).__name__,error=str(exc))
            row['ended_unix']=time.time()
            append_record(output/'records.jsonl',row);records[task['id']]=row
        session['state']='finished'
    except BaseException as exc:
        session.update(state='failed',error_type=type(exc).__name__,error=str(exc));raise
    finally:
        session['ended_unix']=time.time();atomic_json(output/'session.json',session)


def usable_parent(row):
    # Only transport availability is checked; never let a correctness judge filter parents.
    return row['status']=='ok' and row.get('final_response_status')=='ok' and len(row.get('response','').strip())>=30


def supervise(key,cache,output,environment_lock):
    if not os.environ.get('SLURM_JOB_ID'):raise RuntimeError('Run inference inside Slurm, never on a login node')
    output=Path(output)
    output.mkdir(parents=True,exist_ok=False)  # no accidental regeneration or resumption
    atomic_json(output/'run.json',{'protocol':identity(),'model_key':key,'slurm_job_id':os.environ['SLURM_JOB_ID']})
    atomic_json(output/'supervisor.json',{'state':'starting','started_unix':time.time()})
    proc=subprocess.Popen([sys.executable,'-u','-m','benchmarks.mathcraft_authoring','worker','--model',key,'--cache',str(cache),'--output',str(output),'--environment-lock',str(environment_lock)],start_new_session=True)
    started=time.monotonic();ready=None;reason='worker_exit'
    try:
        while proc.poll() is None:
            if ready is None and (output/'ready.json').exists():
                ready=json.loads((output/'ready.json').read_text())['generation_started_unix']
            if ready is not None and time.time()-ready>=LIMITS['generation_seconds']:
                reason='generation_deadline';break
            if ready is None and time.monotonic()-started>=1800:
                reason='startup_preflight_deadline';break
            time.sleep(0.2)
    finally:
        if proc.poll() is None:
            import signal
            os.killpg(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
        if ready is None and (output/'ready.json').exists():ready=json.loads((output/'ready.json').read_text())['generation_started_unix']
        atomic_json(output/'supervisor.json',dict(state='terminated',reason=reason,exit_code=proc.returncode,generation_started_unix=ready,ended_unix=time.time(),wall_seconds=time.monotonic()-started))
    return export(output,output/'evidence.json')
