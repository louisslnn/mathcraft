from __future__ import annotations
import json
import os
import time
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest, exclusive_lock, read_json, read_jsonl
from benchmarks.mathcraft_v2.runner import append_record
from benchmarks.mathcraft_v3.assembly import parse
from .protocol import DIMENSIONS, JUDGE, MODELS, SETTINGS, identity, messages
from .data import load_audit


def parse_judgment(text, fmt):
    d = parse(text)
    if not isinstance(d, dict) or set(d) != {'labels','independent_answer','evidence'}:
        raise ValueError('Judge output must have exactly labels, independent_answer, evidence')
    if not isinstance(d['independent_answer'],str) or not d['independent_answer'].strip():
        raise ValueError('Independent answer required')
    for field in ('labels','evidence'):
        if not isinstance(d[field],dict) or set(d[field]) != set(DIMENSIONS): raise ValueError('All eight dimensions required')
    for dim in DIMENSIONS:
        allowed = ('not_applicable',) if dim == 'multiple_choice' and fmt != 'Multiple Choice' else ('pass','fail','uncertain')
        if d['labels'][dim] not in allowed: raise ValueError('Invalid label: '+dim)
        if not isinstance(d['evidence'][dim],str) or not d['evidence'][dim].strip(): raise ValueError('Evidence required: '+dim)
    return d


class JudgeBackend:
    def __init__(self, cache):
        from benchmarks.mathcraft.inference import Backend
        self.loader = Backend(MODELS[JUDGE], cache)
        self.details = self.loader.details

    def generate(self, chat):
        import transformers
        b = self.loader; t = b.torch; ids = b.tokenizer.encode(chat)
        if len(ids) > 8192: raise ValueError('Judge input exceeds 8192 tokens; never truncate')
        inp = t.tensor([ids], dtype=t.long, device=b.model.get_input_embeddings().weight.device)
        eos = b.model.generation_config.eos_token_id
        if eos is None: raise ValueError('Missing EOS token')
        eos_ids = eos if isinstance(eos,list) else [eos]
        cfg = transformers.GenerationConfig(**SETTINGS, eos_token_id=eos,
            pad_token_id=b.model.generation_config.pad_token_id or eos_ids[0])
        b.sync(); start = time.perf_counter()
        with t.inference_mode():
            out = b.model.generate(input_ids=inp, attention_mask=t.ones_like(inp), generation_config=cfg)
        b.sync(); seconds = time.perf_counter()-start; tokens = out[0,len(ids):].tolist()
        finish = 'timeout' if seconds >= SETTINGS['max_time'] else 'eos' if tokens and tokens[-1] in eos_ids else 'length' if len(tokens)>=SETTINGS['max_new_tokens'] else 'other'
        return dict(response=b.tokenizer.decode(tokens[:-1] if tokens and tokens[-1] in eos_ids else tokens), finish_reason=finish,
                    input_tokens=len(ids), output_tokens=len(tokens), generation_seconds=seconds)


def run(folder, cache, output, environment_lock, backend_factory=JudgeBackend):
    if not os.environ.get('SLURM_JOB_ID'): raise RuntimeError('Judge inference requires a Slurm allocation')
    folder = Path(folder); output = Path(output)
    audit, _ = load_audit(folder)
    from benchmarks.mathcraft_v2.runner import software
    if software() != read_json(environment_lock): raise ValueError('Preserved environment differs')
    output.mkdir(parents=True, exist_ok=True)
    frozen = dict(protocol=identity(), audit_sha256=digest(audit), software=read_json(environment_lock))
    with exclusive_lock(output/'run.lock'):
        if (output/'run.json').exists() and read_json(output/'run.json') != frozen: raise ValueError('Changed judge run identity')
        atomic_json(output/'run.json', frozen)
        expected = {r['request_id']:r for r in audit['requests']}
        rows = read_jsonl(output/'records.jsonl'); starts = read_jsonl(output/'started.jsonl')
        seen = set()
        for row in rows:
            rid = row['request_id']
            if rid in seen or rid not in expected or row['request_sha256'] != digest(expected[rid]) or row['run_sha256'] != digest(frozen):
                raise ValueError('Duplicate or changed judge record')
            seen.add(rid)
        start_ids=set()
        for row in starts:
            rid=row['request_id']
            if rid in start_ids or rid not in expected or row['request_sha256'] != digest(expected[rid]) or row['run_sha256'] != digest(frozen):
                raise ValueError('Changed judge start journal')
            start_ids.add(rid)
            if rid not in seen:
                append_record(output/'records.jsonl', {**row, 'status':'interrupted','error':'Started attempt interrupted; no retry'})
                seen.add(rid)
        if set(expected) <= seen: return dict(already_complete=True, records=len(seen))
        session = dict(slurm_job_id=os.environ['SLURM_JOB_ID'], started_unix=time.time())
        atomic_json(output/f"session-{os.environ['SLURM_JOB_ID']}.json", session)
        backend = backend_factory(cache)
        session['backend'] = backend.details; session['loaded_unix'] = time.time()
        atomic_json(output/f"session-{os.environ['SLURM_JOB_ID']}.json", session)
        deadline = time.monotonic()+50*60  # leave room for allocation shutdown after loading
        for rid, req in expected.items():
            if rid in seen: continue
            if time.monotonic()+SETTINGS['max_time']+10 > deadline: break
            row = dict(request_id=rid, request_sha256=digest(req), run_sha256=digest(frozen),
                       slurm_job_id=os.environ['SLURM_JOB_ID'], started_unix=time.time())
            append_record(output/'started.jsonl', row)
            try:
                row.update(backend.generate(messages(req['case'])))
                if row['finish_reason'] != 'eos': row['status'] = row['finish_reason']
                else:
                    row['judgment'] = parse_judgment(row['response'],req['case']['format']); row['status']='ok'
            except Exception as e:
                row.update(status='error', error_type=type(e).__name__, error=str(e))
            append_record(output/'records.jsonl', row); seen.add(rid)
            print(json.dumps(dict(request_id=rid,status=row['status'])),flush=True)
        session['ended_unix']=time.time()
        atomic_json(output/f"session-{os.environ['SLURM_JOB_ID']}.json", session)
        return dict(records=len(seen), expected=len(expected), complete=len(seen)==len(expected))
