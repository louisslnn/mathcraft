from __future__ import annotations
import os
import subprocess
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json,exclusive_lock,read_json
from benchmarks.mathcraft_v2.runner import append_record
from .protocol import BASES, MODELS, manifest
from .protocol import CAMPAIGN
from .runner import validate_saved
from benchmarks.mathcraft.common import read_jsonl


def submit(work,stage,key,bases=(551,),concurrency=1):
    meta=manifest(stage,key,bases,concurrency)
    if meta['engine']!='transformers':raise ValueError('D/E require a compatible local server; use the documented single-allocation server procedure')
    if concurrency!=1:raise ValueError('Run the single-request Transformers experiment first')
    work=Path(work).expanduser().resolve();legacy=Path(os.environ['SCRATCH'])/'mathcraft/benchmark-v1'
    # Only an explicitly named v3 campaign is writable; old experiments stay untouched.
    if work.name!=CAMPAIGN or work==legacy or legacy in work.parents:raise ValueError('Use $SCRATCH/mathcraft/benchmark-v3-observational')
    lock=legacy/'environment.narval.json'
    if not lock.is_file() or not (legacy/'bootstrap/bin/activate').is_file():raise ValueError('Missing preserved Narval environment')
    spec=MODELS[key];folder=legacy/'models'/key;stamp=read_json(folder/'mathcraft-stage.json')
    if stamp.get('repo')!=spec['repo'] or stamp.get('revision')!=spec['revision'] or not stamp.get('weights_present'):
        raise ValueError('Model staging stamp mismatch')
    index=read_json(folder/'model.safetensors.index.json')
    if any(not (folder/name).is_file() for name in set(index['weight_map'].values())):raise ValueError('Missing staged shard')
    suffix='confirmation' if len(bases)==3 else 'pilot';out=work/'results'/stage/key/suffix
    identity={**meta,'software':read_json(lock)}
    if (out/'run.json').exists():
        if read_json(out/'run.json')!=identity:raise ValueError('Changed run identity; preserve old output')
        rows=read_jsonl(out/'records.jsonl');validate_saved(identity,rows)
        if len(rows)==len(meta['requests']):return {'state':'already_complete','output':str(out)}
    work.mkdir(parents=True,exist_ok=True);(work/'logs').mkdir(exist_ok=True)
    name=f'mc-v3obs-{stage}-{key}-{suffix}'
    with exclusive_lock(work/'submit.lock'):
        active=subprocess.check_output(['squeue','--noheader','--user',os.environ['USER'],'--name',name,'--format=%A'],text=True).split()
        if active:return {'state':'already_running_or_queued','jobs':active}
        env=dict(os.environ,MATHCRAFT_V3_WORK=str(work),MATHCRAFT_MODEL=key,MATHCRAFT_STAGE=stage,
                 MATHCRAFT_CONFIRMATION='1' if len(bases)==3 else '0')
        # Preserve the v2 request ceilings. Confirmation has three times the cases,
        # so use one Slurm allocation per seed? Instead retain resumable first attempts
        # under the same seven-hour ceiling, then explicitly resubmit missing cases.
        command=['sbatch','--parsable','--account=def-nikkilob','--nodes=1','--ntasks=1',
                 f"--gpus-per-node=a100:{spec['gpus']}",f"--cpus-per-task={spec['cpus']}",f"--mem={spec['ram_gb']}G",'--time=7:00:00',
                 '--export=ALL',f'--chdir={work}/repo',f'--job-name={name}',f'--output={work}/logs/%x-%j.out',
                 str(work/'repo/benchmarks/mathcraft_v3/narval/job.sh')]
        job=subprocess.check_output(command,env=env,text=True).strip()
        entry={'state':'submitted','job_id':job,'stage':stage,'model':key,'output':str(out),'bases':list(bases)}
        append_record(work/'submitted-jobs.jsonl',entry)
        return entry
