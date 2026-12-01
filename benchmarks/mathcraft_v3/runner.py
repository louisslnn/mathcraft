from __future__ import annotations
import concurrent.futures
import csv
import io
import subprocess
import json
import os
import queue
import time
import uuid
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest, exclusive_lock, read_json, read_jsonl
from benchmarks.mathcraft_v2.runner import append_record
from .assembly import evaluate
from .backend import ServerBackend, TransformersBackend
from .protocol import STAGES, manifest
from .rendering import Renderer


def validate_saved(meta, rows):
    expected={(r['id'],r['base_seed']):r for r in meta['requests']}
    seen=set()
    for row in rows:
        key=(row['id'],row['base_seed']);request=expected.get(key)
        if key in seen or request is None or any(row[k]!=request[k] for k in ('item','messages','seed')) or row['manifest_sha256']!=digest(meta):
            raise ValueError('Saved records differ from frozen experiment, or duplicate a first attempt')
        seen.add(key)
    return seen


def run(stage,key,cache,output,lock,bases=(551,),concurrency=1,node='node',url=None,proof_file=None):
    if not os.environ.get('SLURM_JOB_ID'):raise RuntimeError('Inference must run inside Slurm, never on a login node')
    meta=manifest(stage,key,bases,concurrency)
    if concurrency>1 and meta['engine']=='transformers':raise ValueError('Concurrent tests require the local serving engine; do not share a Transformers model across threads')
    software=read_json(lock)
    meta['software']=software
    if meta['engine']=='vllm':
        if not url or not proof_file:raise ValueError('Serving requires --server-url and --compatibility-proof')
        meta['serving_proof']=read_json(proof_file)
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    renderers=[]
    with exclusive_lock(output/'run.lock'):
        if (output/'run.json').exists() and read_json(output/'run.json')!=meta:raise ValueError('Changed identity; choose a new output directory')
        rows=read_jsonl(output/'records.jsonl');seen=validate_saved(meta,rows)
        starts=read_jsonl(output/'started.jsonl');validate_saved(meta,starts)
        # Never regenerate an attempt whose process died before saving its result.
        for start in starts:
            pair=(start['id'],start['base_seed'])
            if pair not in seen:
                row={**start,'model_key':key,'stage':stage,'backend':meta['engine'],'temperature_state':'unknown','retry_count':0,'validated_output':False,'status':'error','error':'Interrupted after request start; final result unknown; no retry',
                     'finish_reason':'interrupted','final_response_status':'missing','response':'','end_to_end_seconds':None}
                append_record(output/'records.jsonl',row);rows.append(row);seen.add(pair)
        pending=[r for r in meta['requests'] if (r['id'],r['base_seed']) not in seen]
        if not pending:return {'already_complete':True,'records':len(rows)}
        atomic_json(output/'run.json',meta)
        session={'id':uuid.uuid4().hex,'state':'starting','slurm_job_id':os.environ['SLURM_JOB_ID'],
                 'manifest_sha256':digest(meta),'started_unix':time.time(),'records_before':len(rows)}
        session_path=output/'sessions'/f"{session['id']}.json";atomic_json(session_path,session)
        startup=time.perf_counter()
        try:
            # Fail before loading GPU weights if the real app renderer cannot start.
            for _ in range(concurrency):renderers.append(Renderer(node))
            if meta['engine']=='transformers':
                from benchmarks.mathcraft.inference import set_offline
                from benchmarks.mathcraft_v2.runner import software as current_software
                set_offline()
                if current_software()!=software:raise ValueError('Environment differs from preserved Narval software lock')
                backend=TransformersBackend(key,cache,meta['limits'])
            else:backend=ServerBackend(key,url,meta['serving_proof'],stage,meta['limits'],cache)
            session.update(state='running',startup_seconds=time.perf_counter()-startup,
                           backend=backend.details,renderer=renderers[0].details)
            atomic_json(session_path,session)
            pool=queue.Queue()
            for renderer in renderers:pool.put(renderer)
            def request(req,submitted,cold):
                renderer=pool.get()
                row={**req,'model_key':key,'stage':stage,'manifest_sha256':digest(meta),'session_id':session['id'],
                     'attempt':1,'backend':meta['engine'],'temperature_state':'first_after_load' if cold else 'warm',
                     'submitted_unix':time.time(),'concurrency':concurrency,'retry_count':0}
                try:
                    row.update(backend.generate(req['messages'],req['seed'],req['item']),status='ok')
                    start=time.perf_counter();row['assessment']=evaluate(row,meta['content_only'])
                    row['renderer']=renderer.render(row['assessment'])
                    row['validation_seconds']=time.perf_counter()-start
                    row['validated_output']=row['assessment']['technical_pass'] and row['renderer']['render_pass']
                except Exception as e:
                    row.update(status='error',error_type=type(e).__name__,error=str(e),validated_output=False)
                finally:pool.put(renderer)
                row['end_to_end_seconds']=time.perf_counter()-submitted
                # Includes this run's startup only for the first local-loader request;
                # server cold-start measurements require separate startup instrumentation.
                row['cold_start_inclusive_seconds']=row['end_to_end_seconds']+session['startup_seconds'] if cold else None
                return row
            with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
                for offset in range(0,len(pending),concurrency):
                    batch=pending[offset:offset+concurrency];futures=[]
                    for j,req in enumerate(batch):
                        start={**req,'manifest_sha256':digest(meta),'session_id':session['id']}
                        append_record(output/'started.jsonl',start)
                        submitted=time.perf_counter()
                        cold=offset==0 and j==0 and meta['engine']=='transformers'
                        futures.append(executor.submit(request,req,submitted,cold))
                    for future in concurrent.futures.as_completed(futures):
                        row=future.result();append_record(output/'records.jsonl',row);rows.append(row)
                        print(json.dumps({k:row.get(k) for k in ('id','base_seed','status','finish_reason','end_to_end_seconds','validated_output')}),flush=True)
            session.update(state='finished',records_after=len(rows))
        except BaseException as e:
            session.update(state='failed',error_type=type(e).__name__,error=str(e));raise
        finally:
            for renderer in renderers:renderer.close()
            session['ended_unix']=time.time();atomic_json(session_path,session)
    return {'records':len(rows),'output':str(output)}


def export(output,destination):
    output=Path(output);meta=read_json(output/'run.json');rows=read_jsonl(output/'records.jsonl')
    validate_saved(meta,rows)
    sessions=[read_json(p) for p in sorted((output/'sessions').glob('*.json'))]
    if not sessions:raise ValueError('Original session evidence is required')
    # A killed process cannot finalize its session file; fresh terminal Slurm
    # accounting below is authoritative. Preserve stale session state as evidence.
    if len(rows)!=len(meta['requests']):raise ValueError('All first attempts must be recorded before export')
    jobs=sorted({s['slurm_job_id'] for s in sessions})
    accounting=subprocess.check_output(['sacct','-j',','.join(jobs),'--parsable2','--format=JobID%50,State%30,ExitCode,Elapsed,AllocTRES%500,Start,End'],text=True)
    parents=[r for r in csv.DictReader(io.StringIO(accounting),delimiter='|') if r['JobID'] in jobs]
    terminal={'COMPLETED','FAILED','CANCELLED','TIMEOUT','OUT_OF_MEMORY','NODE_FAIL','PREEMPTED','BOOT_FAIL','DEADLINE','REVOKED'}
    if len(parents)!=len(jobs) or any(r['State'].split()[0].split('+')[0] not in terminal for r in parents):
        raise ValueError('Slurm allocations must be terminal before evidence export')
    payload={'run':meta,'sessions':sessions,'records':rows,'slurm':accounting,'export':{'attempts_complete':True,
             'record_sha256':{f"{r['base_seed']}:{r['id']}":digest(r) for r in rows}}}
    atomic_json(destination,payload);return {'file':str(destination),'records':len(rows),'sha256':digest(payload)}
