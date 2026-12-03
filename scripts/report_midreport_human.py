"""Report the frozen mid-project campaign using one human reviewer only.

This companion script is outside the generation/pilot fingerprint. It reads the
original sealed audit and never submits jobs, loads weights, or reads judge runs.
"""
from __future__ import annotations
import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.mathcraft.common import atomic_json, read_json
from benchmarks.mathcraft_midreport.analysis import students, summarize
from benchmarks.mathcraft_midreport.data import load_audit


def report(audit_dir, output):
    audit_dir, output = Path(audit_dir), Path(output)
    if output.exists():
        raise ValueError('Choose a new output directory; preserve previous reports')
    audit, keys = load_audit(audit_dir)
    cases = {c['review_id']: c for c in audit['cases']}
    reviews = students(audit_dir / 'student-review.csv', keys, cases)
    reviewers = sorted({r['reviewer'].strip() for r in reviews.values()})
    if len({name.casefold() for name in reviewers}) > 1:
        raise ValueError('This human-only protocol requires one reviewer; preserve and resolve differing reviewer identities explicitly')
    # Reuse frozen parsing, checks and aggregations against an intentionally
    # nonexistent temporary location. No submitted/recorded judge is consulted.
    with tempfile.TemporaryDirectory(prefix='mathcraft-human-report-') as tmp:
        tmp = Path(tmp)
        summary = summarize(audit_dir, tmp / 'no-judge-input', tmp / 'derived')
        examples = read_json(tmp / 'derived/failure-examples.json')
    for field in ('agreement', 'agreement_confusion', 'repeat_consistency', 'controls', 'judge_coverage'):
        summary.pop(field, None)
    summary['allocation_by_phase'].pop('judge', None)
    for counts in summary['audit'].values():
        for field in list(counts):
            if field.startswith('judge'):
                del counts[field]
    summary.update(evaluation_mode='human_only', reviewers=reviewers,
                   review_coverage={'selected': len(cases), 'reviewed': len(reviews), 'remaining': len(cases)-len(reviews)},
                   status='complete single-reviewer pilot' if len(reviews)==len(cases) else 'incomplete human review')
    summary['limitations'] = [
        'One student reviewer; no independent teacher validation, inter-rater agreement, or learning-outcome evidence.',
        'Four fixed requests per generator/condition; content judgments apply to this audit, not all generated outputs or the full curriculum.',
        'One generation seed; broader generation reliability is unestablished.',
        'Missing, uncertain, unassessable and unsupported results are not passes.',
        'Technical checks and human content judgments remain separate. Latency is descriptive; no model promotion is implied.'
    ]
    lines = ['# Mid-project experiment: human-only evaluation', '', summary['status'], '',
             'Reviewer: '+(', '.join(reviewers) or 'not yet recorded'),
             f"Reviewed: {len(reviews)}/{len(cases)} selected outputs.", '',
             '## Technical results', '', '| Model | Condition/view | Technical passes | Curriculum requests |', '|---|---|---:|---:|']
    for r in summary['generation']:
        lines.append(f"| {r['model']} | {r['condition']}/{r['view']} | {r['technical_pass']} | {r['n']} |")
    lines += ['', '## Human content review', '', '| Model/condition | Reviewed | Content passes | Combined passes | Selected |', '|---|---:|---:|---:|---:|']
    for group, r in sorted(summary['audit'].items()):
        lines.append(f"| {group} | {r.get('human_reviewed',0)} | {r.get('human_content_pass',0)} | {r.get('combined_pass',0)} | {r['selected']} |")
    lines += ['', 'Content pass requires every applicable human dimension to pass. Combined pass also requires technical compliance and no independently detected mathematical failure.',
              '', '## Timing and resources', '',
              'summary.json contains descriptive latency, token counts, checker coverage, separate robustness probes and dimension-level human labels.']
    for phase, r in summary['allocation_by_phase'].items():
        lines.append(f"- {phase}: {r['allocated_gpu_hours']} allocated GPU-hours across {len(r['jobs'])} recorded parent jobs; unavailable accounting is not zero.")
    lines += ['', '## Representative human-identified failures', '']
    lines += [f"- {r['review_id']} ({r['model']}, {r['condition']}): {r['student_evidence']}" for r in examples] or ['No reviewed failures recorded.']
    lines += ['', '## Interpretation limits', ''] + ['- '+text for text in summary['limitations']]
    output.mkdir(parents=True)
    atomic_json(output / 'summary.json', summary)
    atomic_json(output / 'failure-examples.json', examples)
    (output / 'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return {'status':summary['status'], 'review_coverage':summary['review_coverage'], 'output':str(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.audit, args.output), indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        parser.exit(1, f'{type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
