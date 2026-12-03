from __future__ import annotations
import os
import subprocess
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest, exclusive_lock, read_json, read_jsonl
from benchmarks.mathcraft_v3.protocol import MODELS, manifest, fingerprint
from benchmarks.mathcraft_v3.runner import export, validate_saved
from benchmarks.mathcraft_v2.runner import append_record
from .protocol import identity

CAMPAIGN = 'midreport-20261202'


def workpath(work):
    work=Path(work).resolve()
    if work != (Path(os.environ['SCRATCH'])/'mathcraft'/CAMPAIGN).resolve(): raise ValueError('Use isolated $SCRATCH/mathcraft/'+CAMPAIGN)
    return work


def preflight(work, node='node'):
    work=workpath(work); legacy=Path(os.environ['SCRATCH'])/'mathcraft/benchmark-v1'
    from benchmarks.mathcraft_v2.runner import software
    if software()!=read_json(legacy/'environment.narval.json'): raise ValueError('Environment differs from preserved lock')
    from benchmarks.mathcraft_v3.rendering import Renderer
    renderer=Renderer(node); renderer.close()
    from benchmarks.mathcraft.inference import Tokenizer
    for key,spec in MODELS.items():
        folder=legacy/'models'/key; stamp=read_json(folder/'mathcraft-stage.json')
        if stamp.get('repo')!=spec['repo'] or stamp.get('revision')!=spec['revision'] or not stamp.get('weights_present'):
            raise ValueError('Wrong staged model: '+key)
        idx=read_json(folder/'model.safetensors.index.json')
        if any(not (folder/n).is_file() for n in set(idx['weight_map'].values())):raise ValueError('Missing shard: '+key)
        tokenizer=Tokenizer(folder,spec)
        for req in manifest('c-content',key)['requests']:
            if len(tokenizer.encode(req['messages']))>4096:raise ValueError('Input ceiling exceeded: '+key)
    return dict(status='ready',source_sha256=fingerprint(),protocol=identity())


def submit_generation(work, node='node'):
    work=workpath(work); preflight(work,node)
    (work/'logs').mkdir(parents=True,exist_ok=True)
    legacy=Path(os.environ['SCRATCH'])/'mathcraft/benchmark-v1'
    results=[]
    with exclusive_lock(work/'submit.lock'):
        for key,spec in MODELS.items():
            name='mc-midreport-c-'+key
            active=subprocess.check_output(['squeue','--noheader','--user',os.environ['USER'],
                '--format=%A|%j'],text=True).splitlines()
            active=[r for r in active if r.split('|')[-1] in (name,f'mc-v3obs-c-content-{key}-pilot')]
            if active:
                results.append(dict(model=key,state='already_active',jobs=active));continue
            old=Path(os.environ['SCRATCH'])/'mathcraft/benchmark-v3-observational/results/c-content'/key/'pilot'
            out=work/'results/c-content'/key/'pilot'
            if (old/'run.json').exists(): raise ValueError('Existing Stage C evidence at '+str(old)+'; reuse it rather than duplicate inference')
            if (out/'run.json').exists():
                meta=read_json(out/'run.json'); expected={**manifest('c-content',key),'software':read_json(legacy/'environment.narval.json')}
                if meta!=expected:raise ValueError('Changed generation identity')
                rows=read_jsonl(out/'records.jsonl');validate_saved(meta,rows)
                results.append(dict(model=key,state='existing_attempts_preserved',records=len(rows),expected=25));continue
            # Journal blocks accidental duplicate submission while scheduler visibility catches up.
            prior=[r for r in read_jsonl(work/'submitted-jobs.jsonl') if r['model']==key]
            if prior:
                results.append(dict(model=key,state='previous_submission_preserved',job_id=prior[-1]['job_id']));continue
            env=dict(os.environ,MATHCRAFT_V3_WORK=str(work),MATHCRAFT_MODEL=key,MATHCRAFT_STAGE='c-content',MATHCRAFT_CONFIRMATION='0',MATHCRAFT_NODE=node)
            cmd=['sbatch','--parsable','--account=def-nikkilob','--nodes=1','--ntasks=1',
                f"--gpus-per-node=a100:{spec['gpus']}",f"--cpus-per-task={spec['cpus']}",f"--mem={spec['ram_gb']}G",
                '--time=01:30:00','--export=ALL',f'--job-name={name}',f'--output={work}/logs/%x-%j.out',
                str(work/'repo/benchmarks/mathcraft_v3/narval/job.sh')]
            job=subprocess.check_output(cmd,env=env,text=True).strip()
            entry=dict(model=key,job_id=job,state='submitted');append_record(work/'submitted-jobs.jsonl',entry);results.append(entry)
    return results


def collect(work):
    work=workpath(work); evidence=work/'evidence';evidence.mkdir(exist_ok=True)
    complete=[];partial=[]
    for key in MODELS:
        out=work/'results/c-content'/key/'pilot'
        if not (out/'run.json').exists():partial.append(dict(model=key,status='not_started'));continue
        rows=read_jsonl(out/'records.jsonl');meta=read_json(out/'run.json');validate_saved(meta,rows)
        if len(rows)==len(meta['requests']):
            dest=evidence/(key+'-c.json');export(out,dest);complete.append(str(dest))
        else:
            # Unfinished requests are missing observations, never fabricated model failures.
            payload=dict(partial=True,run=meta,records=rows,started=read_jsonl(out/'started.jsonl'),
                record_sha256=[digest(r) for r in rows],note='Raw partial snapshot; not a completed v3 export; preserve original results and logs.')
            atomic_json(evidence/(key+'-partial.json'),payload)
            partial.append(dict(model=key,status='partial',recorded=len(rows),expected=len(meta['requests'])))
    return dict(complete=complete,partial=partial,ready_for_audit=not partial)


def submit_judge(work):
    work=workpath(work)
    from .data import load_audit
    load_audit(work/'audit')
    with exclusive_lock(work/'judge-submit.lock'):
        if (work/'judge-submitted.json').exists():return read_json(work/'judge-submitted.json')
        active=subprocess.check_output(['squeue','--noheader','--user',os.environ['USER'],'--name','mc-midreport-judge','--format=%A'],text=True).split()
        if active: return dict(state='already_active',jobs=active)
        env=dict(os.environ,MATHCRAFT_MIDREPORT_WORK=str(work))
        job=subprocess.check_output(['sbatch','--parsable','--account=def-nikkilob','--nodes=1','--ntasks=1',
            '--gpus-per-node=a100:2','--cpus-per-task=12','--mem=128G','--time=01:00:00','--export=ALL',
            '--job-name=mc-midreport-judge',f'--output={work}/logs/%x-%j.out',
            str(work/'repo/benchmarks/mathcraft_midreport/narval/judge.sh')],env=env,text=True).strip()
        result=dict(state='submitted',job_id=job);atomic_json(work/'judge-submitted.json',result);return result


def prepare_work(work, node='node'):
    work=workpath(work); result=collect(work)
    if not result['ready_for_audit']:raise ValueError('Generation incomplete; partial snapshots saved. Do not submit the judge or claim a completed campaign.')
    from .data import prepare
    files=[work/'evidence'/n for n in ('qwen-9b-a.json','qwen-27b-a.json','mistral-24b-v2.json')]
    return prepare(files+[Path(p) for p in result['complete']],work/'audit',node)
