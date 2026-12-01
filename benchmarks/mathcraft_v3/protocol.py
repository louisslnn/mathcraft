from __future__ import annotations
import hashlib
import json
from pathlib import Path
from benchmarks.mathcraft.common import digest
from benchmarks.mathcraft_v2 import protocol as v2

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
MODELS = v2.models()
PROTOCOL_VERSION = 'ws1-generation-v3-observational-v1'
CAMPAIGN = 'benchmark-v3-observational'
ARCHIVE = 'mathcraft-benchmark-v3-observational.tar.gz'
STAGES = {
    'a-no-thinking': {'engine': 'transformers', 'content_only': False, 'constrained': False},
    'c-content': {'engine': 'transformers', 'content_only': True, 'constrained': False},
    'd-plain': {'engine': 'vllm', 'content_only': True, 'constrained': False},
    'd-schema': {'engine': 'vllm', 'content_only': True, 'constrained': True},
}
# E is a matched comparison of c-content and d-plain, not another generation task.
BASES = (551, 552, 553)
CONTENT = ('prompt', 'solution', 'answer', 'hint', 'teacherTip')
DIMENSIONS = ('problem', 'answer', 'solution', 'hint', 'teacherTip', 'language', 'brief_compliance', 'multiple_choice')

def profile(model):
    result = v2.profile(model)
    result['enable_thinking'] = False
    return result

def seed(case_id, base=551):
    if base not in BASES:
        raise ValueError('Supported fixed seed bases: 551, 552, 553')
    return int.from_bytes(hashlib.sha256(f'{base}:{case_id}'.encode()).digest()[:4], 'big')

def schema(item):
    props = {k: {'type': 'string', 'minLength': 1} for k in CONTENT}
    if item['brief']['format'] == 'Multiple Choice':
        props.update(options={'type': 'array', 'minItems': 4, 'maxItems': 4,
                              'items': {'type': 'string', 'minLength': 1}},
                     correct_option_index={'type': 'integer', 'minimum': 0, 'maximum': 3})
    return {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}

def messages(item, stage):
    original = v2.messages(item)
    if not STAGES[stage]['content_only']:
        return original
    lines = original[0]['content'].splitlines()
    # Preserve the mathematical/teaching instructions, replacing only the contract.
    system = [lines[0].replace('; retain canonical metadata values exactly as supplied', '')]
    system += [lines[1]]
    system += ['Return ONLY valid JSON for the content object described below. No metadata, verification_expression, wrapper, code fences, preamble or trailing prose. Application code supplies known metadata and the final application schema. Field order is handled by application code.']
    system += lines[3:6]
    if item['brief']['format'] == 'Multiple Choice':
        system += ['Supply exactly four distinct option contents in options, without A/B/C/D labels. Exactly one must be mathematically correct, including after simplification. Supply its zero-based correct_option_index and its value in answer without a letter. Do not put options in prompt; application code labels and formats them.']
    else:
        system += ['Do not include lettered answer options.']
    system += [lines[7], lines[9].replace(', as in the example', '')]
    system += ['Content JSON schema: ' + json.dumps(schema(item), ensure_ascii=False)]
    # Teacher-selected metadata remains context, but is never requested as output.
    return [{'role': 'system', 'content': '\n'.join(system)}, original[1]]

def source_files():
    return sorted(set(v2.source_files() + list(ROOT.glob('*.py')) + list(ROOT.glob('*.mjs')) + list((ROOT/'narval').glob('*.sh'))))

def fingerprint():
    return digest({str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files()})

def manifest(stage, model, bases=(551,), concurrency=1):
    if stage not in STAGES or model not in MODELS:
        raise ValueError('Unknown stage or model')
    if stage == 'a-no-thinking' and model == 'mistral-24b':
        raise ValueError('A tests Qwen thinking only; Mistral uses the preserved v2 baseline')
    if tuple(bases) not in ((551,), BASES):
        raise ValueError('Use the pilot base 551 or all three confirmation bases')
    if concurrency < 1:
        raise ValueError('Concurrency must be positive')
    return {'protocol': PROTOCOL_VERSION, 'stage': stage, **STAGES[stage],
            'source_sha256': fingerprint(), 'model': MODELS[model], 'profile': profile(model),
            'limits': {k: v2.config()[k] for k in ('dtype','batch_size','max_input_tokens','max_new_tokens','timeout_seconds')},
            'bases': list(bases), 'concurrency': concurrency, 'retries': 0,
            'latency_analysis': {'mode': 'descriptive', 'pass_fail_thresholds': None},
            'requests': [{'id': i['id'], 'item': i, 'base_seed': b, 'seed': seed(i['id'], b),
                          'messages': messages(i,stage)} for b in bases for i in v2.items()]}
