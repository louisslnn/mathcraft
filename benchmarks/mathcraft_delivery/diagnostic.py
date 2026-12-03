"""Offline delivery ablation: original scores versus explicit layout adaptation."""
import collections
import hashlib
import json
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest
from benchmarks.mathcraft_v3.assembly import assemble, evaluate
from benchmarks.mathcraft_v3.evaluation import load_evidence
from benchmarks.mathcraft_v3.rendering import Renderer
from .formatting import format_question
from . import VERSION


def analyze(files, output, node='node'):
    output = Path(output)
    if output.exists():
        raise ValueError('Preserve previous diagnostics; choose a new output directory')
    sources = {}; models = []; details = []
    renderer = Renderer(node)
    try:
        for file in files:
            file = Path(file); data = load_evidence(file)
            if data['run']['stage'] != 'c-content':
                raise ValueError('This diagnostic requires Stage C evidence')
            key = data['run']['model']['key']
            if key in sources:
                raise ValueError('Duplicate model')
            sources[key] = dict(path=str(file), sha256=hashlib.sha256(file.read_bytes()).hexdigest())
            counts = collections.Counter({name:0 for name in ('curriculum','original_technical_pass','runtime_errors','strictly_assembled','layout_adapted_pass')}); reasons = collections.Counter(); remaining = collections.Counter()
            for row in data['records']:
                if row['item']['robustness']:
                    continue
                counts['curriculum'] += 1
                original = evaluate(row, True)
                original_render = row.get('renderer', {}).get('render_pass', False)
                counts['original_technical_pass'] += bool(original['technical_pass'] and original_render)
                entry = dict(model=key, id=row['id'], original_technical_pass=bool(original['technical_pass'] and original_render),
                             model_response_sha256=hashlib.sha256(row.get('response','').encode()).hexdigest())
                if row['status'] != 'ok':
                    counts['runtime_errors'] += 1
                    reasons[row.get('error', 'unknown runtime error')] += 1
                    entry.update(status='runtime_error', error=row.get('error'), layout_adapted_pass=False)
                else:
                    try:
                        # Strict assembly still rejects invalid JSON, metadata,
                        # missing fields and invalid multiple-choice semantics.
                        question = assemble(row['response'], row['item'])['questions'][0]
                        counts['strictly_assembled'] += 1
                        normalized, changes = format_question(question)
                        adapted = evaluate({**row, 'response':json.dumps({'questions':[normalized]}, ensure_ascii=False)})
                        rendered = renderer.render(adapted)
                        passed = bool(adapted['technical_pass'] and rendered['render_pass'])
                        counts['layout_adapted_pass'] += passed
                        if not passed:
                            check = adapted['checks']
                            remaining.update(set(check['contract_errors'] +
                                [field+':'+error for field, result in check['latex'].items() for error in result['errors']] +
                                rendered['errors']))
                        entry.update(status='layout_adapted', layout_adapted_pass=passed, changes=changes,
                                     question=normalized, assessment=adapted, renderer=rendered)
                    except (ValueError, TypeError, KeyError) as error:
                        reasons[str(error)] += 1
                        entry.update(status='not_adaptable', error=str(error), layout_adapted_pass=False)
                details.append(entry)
            models.append(dict(model=key, **counts, reasons=dict(reasons), remaining_check_errors=dict(remaining)))
    finally:
        renderer.close()
    for key, source in sources.items():
        if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest() != source['sha256']:
            raise ValueError('Source evidence changed during analysis: '+key)
    output.mkdir(parents=True)
    summary = dict(version=VERSION, adapter_source_sha256=digest({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob('*.py'))}), scope='Offline formatting ablation; no new generation, no changed original scores, no mathematical correctness verdict',
                   sources=sources, renderer=renderer.details, models=models,
                   limitations=['Invalid JSON is not repaired.', 'Mistral output cannot be recovered: failed v3 decode did not save generated token IDs.',
                                'Formatting success does not validate answers, options, hints or pedagogical quality.'])
    atomic_json(output/'summary.json', summary)
    atomic_json(output/'layout-adapted-details.json', details)
    return summary
