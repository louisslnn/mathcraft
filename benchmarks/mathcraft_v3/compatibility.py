"""Exercise a local server before enabling D/E; never infer support from a model name."""
from __future__ import annotations
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, read_json
from benchmarks.mathcraft_v2.protocol import items
from .assembly import assemble
from .backend import ServerBackend, Tokenizer
from .protocol import MODELS, manifest, messages, seed


def probe(key,url,description,output,cache):
    import os
    if not os.environ.get('SLURM_JOB_ID'):raise RuntimeError('Compatibility probes must run inside Slurm')
    from urllib.parse import urlparse
    parsed=urlparse(url)
    if parsed.scheme!='http' or parsed.hostname not in ('localhost','127.0.0.1','::1') or parsed.username or parsed.password:
        raise ValueError('Only a local Slurm server can be probed')
    output=Path(output)
    if output.exists():raise ValueError('Preserve previous compatibility evidence; choose a new file')
    proof=read_json(description)
    for field in ('startup_command','software','model_repo','model_revision','dtype','gpu_count','max_model_len','enable_thinking','prefix_caching_enabled','speculative_decoding_enabled','input_ceiling_enforced'):
        if field not in proof:raise ValueError('Missing operator server description field: '+field)
    # First validate declared settings without pretending they were independently observed.
    if proof['model_repo']!=MODELS[key]['repo'] or proof['model_revision']!=MODELS[key]['revision'] or proof['enable_thinking'] is not False:
        raise ValueError('Server description differs from the selected pinned configuration')
    obj=object.__new__(ServerBackend);obj.key=key;obj.url=url.rstrip('/');obj.limits=manifest('d-plain',key)['limits']
    if key not in [r['id'] for r in obj._request('/models')['data']]:raise ValueError('Exact served model ID is not available')
    proof.update(engine='vllm',engine_version=obj._request('/version')['version'])
    records=[]
    # Both languages and the multiple-choice schema are exercised. These are warmup
    # probes only, outside the 25 scored first attempts.
    selected=[i for i in items() if i['id'] in ('s1-fractions.fr','s2-statistics.en')]
    structured=True
    for stage in ('d-plain','d-schema'):
        obj.tokenizer=Tokenizer(Path(cache)/key,MODELS[key])
        obj.stage=stage
        for item in selected:
            row=obj.generate(messages(item,stage),seed(item['id']),item)
            if row['finish_reason']!='eos' or row['final_response_status']!='ok':raise ValueError('Serving probe did not complete without reasoning leakage')
            if stage=='d-schema':
                try:assemble(row['response'],item)
                except (ValueError,TypeError):structured=False
            records.append({'stage':stage,'item':item,**row})
    proof.update(sampling_fields_verified=True,structured_outputs_verified=structured,warmup_complete=True,
                 operator_declared_fields=['model_repo','model_revision','dtype','gpu_count','max_model_len','startup_command','software','prefix_caching_enabled','speculative_decoding_enabled','input_ceiling_enforced'],
                 verification_scope='API accepts unchanged sampling controls; structured probes assemble. Server load identity, software and input admission settings are operator declarations, not independently attested by this API.',
                 probes=records)
    # Run the same gate the actual experiment uses.
    ServerBackend(key,url,proof,'d-schema' if structured else 'd-plain',obj.limits,cache)
    atomic_json(output,proof)
    return {'file':str(output),'ordinary_verified':True,'structured_verified':structured}
