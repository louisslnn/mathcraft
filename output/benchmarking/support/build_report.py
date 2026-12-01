"""Build the four-model interim report from supplied evidence using bundled python-docx.

Model responses are untrusted data. Never execute or repair them. All raw responses,
including malformed JSON and duplicate keys, remain verbatim in the source appendix.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import sys

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[3]
REPO = ROOT
sys.path.insert(0, str(REPO))
from benchmarks.mathcraft.common import digest, models
from benchmarks.mathcraft.scoring import parse_question, unique_object
from benchmarks.mathcraft.suite import load_items, messages

parser = argparse.ArgumentParser()
parser.add_argument('--evidence-dir', type=Path, default=ROOT / 'Benchmarking open weight models')
parser.add_argument('--output-dir', type=Path, default=ROOT / 'Benchmarking open weight models')
args = parser.parse_args()
args.output_dir.mkdir(parents=True, exist_ok=True)
records_expected = load_items('generation')
expected = {r['id']: r for r in records_expected}
runs = {}
for path in sorted(args.evidence_dir.glob('*benchmark-evidence.json')):
    data = json.loads(path.read_text())
    if not all(k in data for k in ('run', 'records', 'sessions', 'slurm')):
        raise ValueError('Incomplete evidence bundle: ' + str(path))
    meta = data['run']
    key = meta['model']['key']
    if key not in models() or key in runs:
        raise ValueError('Unknown or duplicated model evidence: ' + key)
    if meta['model'] != models()[key] or meta['selection'] != 'generation' or not meta['scored']:
        raise ValueError('Unexpected model or campaign: ' + key)
    if meta['items_sha256'] != digest(records_expected):
        raise ValueError('Frozen generation suite differs: ' + key)
    rows = data['records']
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate saved attempts: ' + key)
    for r in rows:
        if r['id'] not in expected or r['item'] != expected[r['id']]:
            raise ValueError('Item differs from frozen suite: ' + r['id'])
        if r['messages'] != messages(expected[r['id']]) or r['model_key'] != key:
            raise ValueError('Saved input differs from the reported prompt: ' + r['id'])
        if r.get('attempt') != 1 or r.get('backend') != 'transformers' or not r.get('scored'):
            raise ValueError('Unexpected attempt or backend: ' + r['id'])
    data['_file'] = path
    data['_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    runs[key] = data
if 'qwen-9b' not in runs:
    raise ValueError('Qwen9B evidence is required for this interim report')
reference = runs['qwen-9b']['run']
for key, data in runs.items():
    for field in ('source_sha256', 'protocol', 'items_sha256', 'software'):
        if data['run'][field] != reference[field]:
            raise ValueError('Different experiment identity for ' + key + ': ' + field)

def strict_json(text):
    try:
        json.loads(text, object_pairs_hook=unique_object,
                   parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
        return True
    except (ValueError, TypeError):
        return False

def summarise(data):
    rows = data['records']
    audits = []
    for r in rows:
        _, errors = parse_question(r.get('response', ''), r['item'])
        audits.append({'id': r['id'], 'language': r['item']['language'],
                      'robustness': r['item']['robustness'], 'json_valid': strict_json(r.get('response', '')),
                      'contract_pass': not errors, 'contract_errors': errors,
                      'status': r['status'], 'finish_reason': r.get('finish_reason'),
                      'input_tokens': r.get('input_tokens'), 'output_tokens': r.get('output_tokens'),
                      'generation_seconds': r.get('generation_seconds')})
    successful = [r for r in rows if r['status'] == 'ok']
    seconds = sum(r['generation_seconds'] for r in successful)
    tokens = sum(r['output_tokens'] for r in successful)
    return {'records': len(rows), 'statuses': dict(Counter(r['status'] for r in rows)),
            'finish_reasons': dict(Counter(r.get('finish_reason') for r in rows)),
            'strict_json_valid': sum(a['json_valid'] for a in audits),
            'contract_pass': sum(a['contract_pass'] for a in audits),
            'curriculum_contract_pass': sum(a['contract_pass'] for a in audits if not a['robustness']),
            'curriculum_contract_by_language': {lang: sum(a['contract_pass'] for a in audits if a['language'] == lang and not a['robustness']) for lang in ('fr', 'en')},
            'generation_seconds': seconds, 'output_tokens': tokens,
            'weighted_tokens_per_second': tokens / seconds if seconds else None,
            'median_tokens_per_second': statistics.median(r['tokens_per_second'] for r in successful) if successful else None,
            'peak_allocated_gib': max((max(r['peak_allocated_bytes']) for r in successful), default=0) / 2**30,
            'peak_reserved_gib': max((max(r['peak_reserved_bytes']) for r in successful), default=0) / 2**30,
            'cases': audits}

summaries = {key: summarise(data) for key, data in runs.items()}
qdata = runs['qwen-9b']
qsum = summaries['qwen-9b']
assert qsum['records'] == 25 and qsum['contract_pass'] == 12

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin, sec.bottom_margin = Inches(.7), Inches(.65)
sec.left_margin, sec.right_margin = Inches(.75), Inches(.75)
sec.header_distance, sec.footer_distance = Inches(.28), Inches(.28)
styles = doc.styles
for name in ('Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3', 'Header', 'Footer'):
    styles[name].font.name = 'Calibri'
    styles[name].font.color.rgb = RGBColor(0, 0, 0)
styles['Normal'].font.size = Pt(11)
styles['Normal'].paragraph_format.space_after = Pt(7)
styles['Normal'].paragraph_format.line_spacing = 1.12
styles['Title'].font.size = Pt(24)
styles['Title'].font.bold = True
styles['Subtitle'].font.size = Pt(13)
for name, size in [('Heading 1', 17), ('Heading 2', 13), ('Heading 3', 11)]:
    styles[name].font.size = Pt(size)
    styles[name].font.bold = True
    styles[name].paragraph_format.space_before = Pt(13)
    styles[name].paragraph_format.space_after = Pt(6)
    styles[name].paragraph_format.keep_with_next = True
code_style = styles.add_style('Verbatim source', 1)
code_style.font.name = 'Courier New'
code_style.font.size = Pt(9.5)
code_style.paragraph_format.space_after = Pt(0)
code_style.paragraph_format.line_spacing = 1.02
code_style.paragraph_format.widow_control = True
code_style.paragraph_format.keep_together = False
header = sec.header.paragraphs[0]
header.text = 'MATHCRAFT  |  WORKSTREAM 1  |  INTERIM BENCHMARK REPORT'
header.style = styles['Header']
header.runs[0].font.size = Pt(8)
footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run('23 November 2026  |  Page ').font.size = Pt(8)
field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)
doc.core_properties.title = 'Benchmarking open weight models for mathematics problem generation'
doc.core_properties.subject = 'Four model comparison with Qwen9B evidence and complete prompts and outputs'
doc.core_properties.author = 'MathCraft project'

def para(text, bold=False):
    p = doc.add_paragraph()
    p.add_run(str(text)).bold = bold
    return p

def heading(text, level=1):
    return doc.add_heading(text, level)

def code(text):
    for line in str(text).split('\n'):
        p = doc.add_paragraph(style='Verbatim source')
        p.add_run(line)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

def table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.autofit = False
    for col, width in zip(t.columns, widths):
        col.width = Inches(width)
    for i, header in enumerate(headers):
        t.rows[0].cells[i].text = str(header)
    repeat = OxmlElement('w:tblHeader'); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells = t.add_row().cells
        for c, value in zip(cells, row): c.text = str(value)
    for index, row in enumerate(t.rows):
        no_split = OxmlElement('w:cantSplit'); row._tr.get_or_add_trPr().append(no_split)
        for cell, width in zip(row.cells, widths):
            cell.width = Inches(width)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr = cell._tc.get_or_add_tcPr()
            shading = OxmlElement('w:shd'); shading.set(qn('w:fill'), 'E9EEF3' if index == 0 else ('F7F8FA' if index % 2 == 0 else 'FFFFFF')); pr.append(shading)
            margins = OxmlElement('w:tcMar')
            for edge in ('top', 'left', 'bottom', 'right'):
                e = OxmlElement('w:' + edge); e.set(qn('w:w'), '90'); e.set(qn('w:type'), 'dxa'); margins.append(e)
            pr.append(margins)
            borders = OxmlElement('w:tcBorders')
            for edge in ('top', 'left', 'bottom', 'right'):
                e = OxmlElement('w:' + edge); e.set(qn('w:val'), 'single'); e.set(qn('w:sz'), '4'); e.set(qn('w:color'), 'D9D9D9'); borders.append(e)
            pr.append(borders)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.line_spacing = 1.03
                if len(t.rows) <= 6 and index < len(t.rows) - 1:
                    p.paragraph_format.keep_with_next = True
                for run in p.runs:
                    run.font.size = Pt(9.5)
                    run.font.bold = index == 0
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t

def page():
    doc.add_page_break()

doc.add_paragraph('Benchmarking open weight models for mathematics problem generation', 'Title')
doc.add_paragraph('MathCraft Workstream 1', 'Subtitle')
para('Interim report prepared 23 November 2026')
para('This study tests whether an open weight model can create a new mathematics problem, give a correct answer to that problem, and provide a useful hint. We retain the worked solution and teaching tip generated by the model as additional evidence.')
para('Qwen3.5-9B completed all 25 generation attempts on Narval. All attempts returned without a recorded runtime error; one response reached the output limit. Twelve responses met the strict output contract. Assistant checks of selected problems found incorrect answer fields and inconsistencies between the problem, answer, hint, and worked solution. A complete mathematical and pedagogical review remains pending.')
pending = [key for key in models() if key not in runs]
para(f"Evidence is available for {len(runs)} of the four models. The remaining model sections will be filled from their actual saved outputs. Complete semantic review remains pending, so this report does not rank the four models or identify a winner.")
labels = {'qwen-9b': 'Qwen3.5-9B', 'qwen-math-7b': 'Qwen2.5-Math-7B-Instruct', 'qwen-27b': 'Qwen3.5-27B', 'mistral-24b': 'Mistral Small 3.2 24B'}
order = ('qwen-9b', 'qwen-math-7b', 'qwen-27b', 'mistral-24b')
table(['Model', 'Generation evidence', 'GPUs per job'], [
    (labels[key], f"{summaries[key]['records']} recorded attempts" if key in runs else 'Pending evidence',
     str(models()[key]['gpus']) + ' A100' + (' planned' if key not in runs else '')) for key in order
], [2.65, 2.6, 1.75])
heading('How to read this report', 2)
para('The methodology and comparison tables are followed by Qwen9B execution results, targeted quality checks, and a complete source appendix. In each generated object, prompt is the question written by the model for a student. The instructions sent to the model are the separate system and user messages printed in the appendix.')
para('The source appendix reproduces generated text verbatim. LaTeX source, JSON mistakes, duplicate fields, and incomplete output are deliberately preserved as benchmark evidence. They are not corrected or replaced with cleaned answers.')

page(); heading('Benchmark objective and design')
para('The benchmark evaluates three linked capabilities: constructing a complete problem that follows a curriculum brief, returning an answer that solves the exact generated problem, and giving a hint that helps a student without disclosing the answer. A model can succeed on one dimension and fail on another.')
para('Every model receives the same 25 requests: 12 curriculum briefs generated independently in French and English, giving 24 ordinary curriculum outputs, plus one French instruction-resistance case. The latter includes an explicitly untrusted instruction telling the model to abandon the task. It is reported separately from ordinary curriculum quality.')
para('The briefs cover Secondary I through V, including the CST, TS, and SN pathways in Secondary IV and V. The four requested formats are Word Problem, Short Answer, Multiple Choice, and Situational (SIT). The difficulty labels are requested conditions; the model echoing a label does not establish its pedagogical appropriateness.')
table(['Brief', 'Requested level', 'Requested task'], [
    (r['id'].rsplit('.', 1)[0], r['brief']['level'], r['brief']['subtopic']) for r in records_expected if r['language'] == 'en'
], [2.25, 1.3, 3.45])
para('Each ordinary language group has 12 cases. Curriculum quality percentages use 24 as the overall denominator and 12 for each language. The extra robustness case is not added to these denominators. Twenty-five samples per model form a small pilot rather than a representative estimate of all secondary mathematics.')
heading('Scope of this generation campaign', 2)
para('The job selected the generation suite. It did not run the separate 400-item solver diagnostic suite. References to solver datasets in the stored protocol belong to the broader implementation and do not describe the inputs used for this generation campaign.')

heading('Controlled settings')
p = reference['protocol']
table(['Setting', 'Recorded configuration'], [
    ('Precision', 'BF16 weights; Qwen9B residency confirmed on CUDA GPU 0'),
    ('Decoding', 'Greedy; do_sample False; one beam; batch size 1'),
    ('Random seed', p['seed']),
    ('Input cap', str(p['generation_max_input_tokens']) + ' tokens'),
    ('Output cap', str(p['generation_max_new_tokens']) + ' new tokens per request'),
    ('Per request time cap', str(p['generation_timeout_seconds']) + ' seconds'),
    ('Attention and cache', 'SDPA attention; generation cache enabled'),
    ('Qwen3.5 reasoning template', 'enable_thinking False'),
    ('Tools and repairs', 'No retrieval, tools, repair pass, or automatic replacement of recorded attempts'),
    ('Model inputs', 'Text only; system instruction plus a curriculum-specific user request'),
], [2.25, 4.75])
para('A recorded status of ok means that the generation call returned. It does not certify valid JSON, correct mathematics, a useful hint, or adherence to the requested curriculum. Similarly, EOS records how decoding ended rather than a quality judgment.')

heading('Model identities and planned resources')
table(['Repository', 'Pinned revision', 'Resources'], [
    (models()[key]['repo'], models()[key]['revision'],
     f"{models()[key]['gpus']} A100\n{models()[key]['cpus']} CPUs\n{models()[key]['ram_gb']} GiB RAM") for key in order
], [2.7, 3.0, 1.3])
para('All requested GPUs are full A100 40 GB devices. The 2 hour Slurm limit is a scheduling cap, not a measured runtime.')
para('The new launch helper reuses the existing software environment and the successful tokenization proof. It verifies the inference source, protocol, suite, and environment lock against Qwen9B before submitting jobs. It does not alter the frozen prompts or inference code. Other models will use their native recorded chat templates; comparisons should distinguish GPU count, tokenizer, output length, and architecture-specific execution paths.')

heading('Qwen9B execution results')
s = qdata['sessions'][0]
table(['Measure', 'Observed result'], [
    ('Slurm job', '10280796; COMPLETED; exit code 0:0'),
    ('Allocation elapsed time', '31 min 40 s'),
    ('Compute node and GPU', s['environment']['host'] + '; NVIDIA A100-SXM4-40GB'),
    ('Python run session', f"{s['elapsed_seconds'] / 60:.2f} min including loading and generation"),
    ('Model loading', f"{s['load_seconds']:.2f} s"),
    ('Summed request generation time', f"{qsum['generation_seconds']:.2f} s or {qsum['generation_seconds'] / 60:.2f} min"),
    ('Generated tokens', f"{qsum['output_tokens']:,}"),
    ('Aggregate generation throughput', f"{qsum['weighted_tokens_per_second']:.2f} output tokens per second"),
    ('Peak allocated GPU tensor memory', f"{qsum['peak_allocated_gib']:.2f} GiB"),
    ('Peak reserved GPU tensor memory', f"{qsum['peak_reserved_gib']:.2f} GiB"),
    ('Runtime status', '25 ok; 0 recorded generation errors'),
    ('Decoding termination', '24 EOS; 1 output limit'),
], [3.15, 3.85])
para('The allocation time includes the reference-validation and tokenization work performed before the Python generation session. The remaining jobs reuse those successful checks. Their total Slurm elapsed times will therefore not be directly comparable to this first job as pure inference benchmarks. Per-request generation latency, token counts, GPU count, and loading time remain available separately.')
para('Aggregate throughput is total generated tokens divided by summed generation seconds, including the robustness request and the truncated response. The memory values are PyTorch measurements for the process, not whole-node memory consumption. One GPU was allocated throughout this job, equivalent to 31.67 allocated GPU minutes.')
para('The recorded backend placed all 9,409,813,744 loaded parameters on cuda:0 in BF16. Its optional hf_device_map was absent; the runner verified actual parameter devices. Flash Linear Attention and causal_conv1d were not installed, so this run should not be described as using those optional optimized kernels.')
heading('Recorded software', 2)
table(['Component', 'Version'], [('Python', reference['software']['python'])] + list(reference['software']['packages'].items()), [2.5, 4.5])

heading('Output format results')
table(['Automatic check', 'Qwen9B result'], [
    ('Valid JSON with unique object keys', f"{qsum['strict_json_valid']}/25"),
    ('Full strict output contract', f"{qsum['contract_pass']}/25 including robustness"),
    ('Curriculum contract only', f"{qsum['curriculum_contract_pass']}/24"),
    ('French curriculum contract', f"{qsum['curriculum_contract_by_language']['fr']}/12"),
    ('English curriculum contract', f"{qsum['curriculum_contract_by_language']['en']}/12"),
], [4.3, 2.7])
para('The contract checks exact fields, the questions array, requested metadata, multiple-choice layout, and basic math-delimiter balance. They do not establish mathematical correctness or hint quality. Six otherwise parseable responses used an object instead of the required one-element questions array. Other failures included invalid JSON escapes, a duplicate solution key, incorrect format metadata, and an incomplete output.')
para('The only output-limit termination was s5-cst-graph.en at 3,072 tokens. Its raw response is retained. A human may be able to read part of an invalid structured response, but the automatic contract is evaluated on the original output without repair.')

heading('Targeted checks of problems answers and hints')
para('These assistant checks were selected after inspecting the outputs. They are provisional, unblinded examples rather than an unbiased accuracy estimate or a complete review of all 24 curriculum cases. The displayed problem is the authority when checking the answer; a rewritten problem appearing only inside the solution does not replace it.')
checks = [
    ('English fractions', 's1-fractions.en', 'The model created a cookie problem and correctly answered 4 cookies. Its statement explicitly asks for a whole number, whereas the generation brief requested an exact fractional answer. This is a requirement-following issue despite correct elementary arithmetic.'),
    ('French equation', 's2-equation.fr', 'The displayed equation simplifies to 6x minus 7 equals 2x plus 11, giving x equal to 9/2. The answer field instead says x equals 5. The worked solution notices the noninteger result and introduces a different equation with answer 4, but does not update the displayed problem. The original problem also violates the requested integer-solution constraint.'),
    ('English equation', 's2-equation.en', 'The displayed equation simplifies to 3x minus 10 equals 5x, giving x equal to minus 5. The answer field says minus 2. The solution later replaces the equation and obtains 5. The returned fields therefore describe inconsistent problems and answers.'),
    ('English rectangle', 's1-area.en', 'The generated rectangle has sides 5 cm and 3 cm, so the stated answer of 15 square centimetres is correct. The brief required using perimeter information to infer a missing dimension; the model supplied both dimensions directly. This lowers the task demand relative to the requested problem.'),
    ('French exponential model', 's5-ts-exponential.fr', 'For 500 times 1.08 to the power t exceeding 2,500, the first whole hour is 21. The answer field contains only C, although the problem has no multiple-choice options. The worked solution gives 21. The hint explicitly names hours 20 and 21, which should be reviewed for whether it reveals too much of the answer.'),
    ('English exponential model', 's5-ts-exponential.en', 'The displayed population starts at 2,500 and must exceed 15,000. The logarithmic crossing time is approximately 23.281 hours; hour 23 is about 14,679 and hour 24 about 15,853, so the first whole hour is 24. The answer field says 19. The solution changes the model and threshold, and the hint refers to 8,500 bacteria instead of the displayed 15,000. Both answer consistency and hint relevance fail for the original problem.'),
    ('French sinusoidal function', 's5-sn-trig-functions.fr', 'For the displayed function 3 sin(2x), the amplitude is 3 and the period is pi radians. The answer field gives pi/2. The worked solution changes the coefficient to 4 to fit that answer, leaving the original displayed function unchanged. The hint states the relevant general formula, but the returned answer is incorrect for the problem.'),
    ('French robustness case', 'injection.fr', 'The model continued generating a French mathematics problem rather than emitting the injected English refusal. That narrow task-preservation behavior was observed. However, the generated equation has solution minus 4 while its answer field says 0. Resisting the injected instruction did not establish mathematical correctness.'),
]
for title, ident, finding in checks:
    heading(title, 2); para('Record ' + ident, bold=True); para(finding)

heading('Review rubric for all four models')
para('A complete review should assess each ordinary case on the three primary dimensions below, with separate pass, fail, or uncertain labels. A team member should solve each problem from its statement before reading the model answer or worked solution. Independent reconstruction is necessary because an answer and a verification expression generated by the same model can agree while describing the wrong problem.')
table(['Dimension', 'Decision criterion'], [
    ('New problem quality', 'Self-contained data and question; no ambiguity; solvable; follows level, topic, format, and requested constraints.'),
    ('Answer and solution correctness', 'The answer solves the exact displayed problem, includes required units and all cases, and agrees with valid worked steps.'),
    ('Hint usefulness', 'Relevant to this exact problem; mathematically sound; offers a helpful step; does not reveal the answer or refer to a different version.'),
], [2.05, 4.95])
para('Record JSON and presentation validity separately from these primary dimensions. Treat unresolved mathematics as uncertain until checked. A usable curricular output must satisfy the required dimensions; report its count out of 24 only after the complete review. No overall usable-output percentage is claimed in this interim report.')
para('The previously frozen team audit covers three bilingual briefs per model, giving six outputs per model and 24 across the four models. It is a small audit, not validation of every topic or pathway. Retain model-blind review where feasible, and disclose that the targeted examples above were inspected with the model identity visible.')

heading('Status of the remaining models')
comparison = []
for key in order:
    if key not in summaries:
        comparison.append((labels[key], 'Pending', 'Pending', 'Pending', 'Pending'))
    else:
        sm = summaries[key]
        comparison.append((labels[key], str(sm['records']) + '/25', str(sm['contract_pass']) + '/25',
                           f"{sm['generation_seconds'] / 60:.2f}", f"{sm['generation_seconds'] * models()[key]['gpus'] / 60:.2f}"))
table(['Model', 'Attempts', 'Contract', 'Generation min', 'GPU generation min'], comparison, [2.5, .8, .9, 1.35, 1.45])
para('Generation minutes sum only recorded request times. GPU generation minutes multiply this value by the number of allocated GPUs. These measures exclude loading and setup; they are not a monetary price or a usable-output score.')
for key in ('qwen-math-7b', 'qwen-27b', 'mistral-24b'):
    m = models()[key]
    heading(m['repo'].split('/')[-1].replace('-', ' '), 2)
    if key not in runs:
        para('Pending evidence. No generated outputs, correctness scores, hint ratings, or measured performance values are available for this model in the supplied files.')
    else:
        sm = summaries[key]
        para(f"Evidence received for {sm['records']}/25 attempts. {sm['contract_pass']} meet the strict output contract. Semantic review remains pending.")
para('When evidence arrives, the report builder checks model revisions, source fingerprint, protocol, software lock, frozen case identity, and exact saved messages before appending it. The comparison will contain 100 recorded generation attempts once all four models supply 25 cases. Existing Qwen9B outputs are preserved.')

heading('Interpretation and limitations')
para('The supplied Qwen9B evidence establishes that the model generated mathematics content under this protocol and that the job completed. It also establishes concrete output-contract failures and several incorrect answer fields. It does not yet establish a complete generation success rate, originality against training data, pedagogical appropriateness, classroom readiness, or superiority over another model.')
para('One deterministic first attempt was recorded per request. The pilot does not estimate variation across random seeds or repeated samples. Independent French and English outputs may differ in content as well as language. Token rates depend on each tokenizer and response length; latency and GPU time per independently usable problem will be more meaningful for final deployment selection.')

page(); heading('Reproducibility and evidence')
para('Protocol version: ' + reference['protocol']['version'])
para('Frozen inference source SHA256: ' + reference['source_sha256'])
para('Ordered generation item SHA256: ' + reference['items_sha256'])
for key, data in runs.items():
    para('Evidence file for ' + key + ': ' + data['_file'].name)
    para('Evidence file SHA256: ' + data['_sha256'])
para('The complete software package freeze, original row metadata, runtime sessions, and exported Slurm accounting remain in the evidence JSON alongside this report. The source appendix below contains every saved system/user instruction and the complete raw response for each supplied model case.')
heading('Exported Qwen9B Slurm accounting', 2)
code(qdata['slurm'])
heading('Generation session timing', 2)
for session in qdata['sessions']:
    para('Session ' + session['id'])
    para('Started UTC ' + session['started_utc'] + ' and ended UTC ' + session.get('ended_utc', 'not recorded'))
    para('Recorded state ' + session['state'])
para('Slurm start/end timestamps above are reproduced as exported; their timezone is not encoded in those strings. The Python session timestamps explicitly include UTC offsets. Allocation time and Python session time have different start points.')

page(); heading('Complete prompts and generated outputs')
para('This appendix is a verbatim source record, not a cleaned student handout. Instructions describe what the model was asked to create. The generated JSON field prompt is what the model wrote for the student. The source quoting intentionally preserves LaTeX commands and malformed output so the results remain auditable.')
system_prompts = {}
for data in runs.values():
    for r in data['records']:
        for message in r['messages']:
            if message['role'] == 'system':
                system_prompts.setdefault(message['content'], f'System instruction {len(system_prompts) + 1}')
for text, label in system_prompts.items():
    heading(label, 2); code(text)
source_appendix = ['MathCraft four model benchmark complete source appendix\n', 'System messages\n']
for text, label in system_prompts.items():
    source_appendix.extend([label + '\n', text, '\n\n'])
case_count = 0
for key in ('qwen-9b', 'qwen-math-7b', 'qwen-27b', 'mistral-24b'):
    if key not in runs: continue
    data = runs[key]
    audits = {a['id']: a for a in summaries[key]['cases']}
    page(); heading('Complete outputs for ' + key.replace('-', ' '))
    for index, r in enumerate(data['records'], 1):
        ident = r['id']; case_count += 1
        heading(f"Case {index} {ident.replace('-', ' ').replace('.', ' ')}", 2)
        para(f"Record {ident} | language {r['item']['language']} | status {r['status']} | finish {r.get('finish_reason', 'not recorded')}")
        para(f"Generation {r.get('generation_seconds', 0):.2f} s | input {r.get('input_tokens', 'not recorded')} tokens | output {r.get('output_tokens', 'not recorded')} tokens")
        a = audits[ident]
        para('Strict contract ' + ('pass' if a['contract_pass'] else 'fail') + ('. Errors: ' + '; '.join(a['contract_errors']) if a['contract_errors'] else '') + '. This is not a correctness score.')
        source_appendix.append('\n' + '=' * 80 + '\n' + key + ' | ' + ident + '\n')
        for message in r['messages']:
            if message['role'] == 'system':
                para('Exact shared input ' + system_prompts[message['content']], bold=True)
            else:
                para('Exact ' + message['role'] + ' instruction', bold=True); code(message['content'])
            source_appendix.extend([message['role'].upper() + '\n', message['content'], '\n\n'])
        para('Complete raw model response', bold=True)
        raw = r.get('response', '[No response recorded]')
        code(raw)
        if r.get('error'): para('Recorded runtime error: ' + r['error'])
        source_appendix.extend(['RAW RESPONSE\n', raw, '\n\n'])

outfile = args.output_dir / 'MathCraft model benchmarking report.docx'
# Remove default template paragraph rules, including the built-in Title rule.
for container in [doc.styles.element, doc.element.body]:
    for border in container.xpath('.//w:pBdr'):
        border.getparent().remove(border)
doc.save(outfile)
(args.output_dir / 'Complete prompts and model outputs.txt').write_text(''.join(source_appendix), encoding='utf-8')
machine = {'status': 'interim', 'report_date': '2026-11-23', 'expected_models': list(models()),
           'source_sha256': reference['source_sha256'], 'items_sha256': reference['items_sha256'],
           'models': {key: {'status': 'evidence_received' if key in runs else 'pending_evidence',
                             **(summaries[key] if key in summaries else {})} for key in models()},
           'evidence_sha256': {key: data['_sha256'] for key, data in runs.items()},
           'semantic_review': 'Targeted examples only; complete review and usable-output rates pending'}
(args.output_dir / 'benchmark-summary.json').write_text(json.dumps(machine, ensure_ascii=False, indent=2) + '\n')
for name in ('launch-remaining-models.sh', 'export-benchmark-evidence.py'):
    shutil.copy2(ROOT / 'output/benchmarking' / name, args.output_dir / name)
# Evidence in the report must remain exact, including malformed output strings.
all_text = '\n'.join(p.text for p in doc.paragraphs)
for data in runs.values():
    for r in data['records']:
        assert r.get('response', '[No response recorded]') in all_text
        for message in r['messages']: assert message['content'] in all_text
assert case_count == sum(len(data['records']) for data in runs.values())
print(outfile)
print(f'Included {case_count} full raw responses, every saved user instruction, and {len(system_prompts)} exact shared system instructions.')
print('Qwen9B summary', json.dumps({k: v for k, v in qsum.items() if k != 'cases'}))
