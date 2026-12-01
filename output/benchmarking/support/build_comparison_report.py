"""Build a compact final comparison and auditable companions from frozen evidence."""
import csv
import hashlib
import json
from pathlib import Path
import shutil

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from comparison_data import FOLDER, ROOT, ORDER, LABELS, load_all

runs, summaries, review = load_all()
reference = runs['qwen-9b']['run']
out = FOLDER
archive = ROOT / 'output/benchmarking/archive/interim-report'
archive.mkdir(parents=True, exist_ok=True)
for name in ('MathCraft model benchmarking report.docx', 'MathCraft model benchmarking report.pdf',
             'Complete prompts and model outputs.txt', 'benchmark-summary.json'):
    src = out / name
    if src.exists() and not (archive / name).exists():
        shutil.copy2(src, archive / name)

# A text companion keeps every original response without expanding the main report.
parts = ['MATHCRAFT FOUR MODEL BENCHMARK EVIDENCE',
         'Prepared 23 November 2026. Original evidence JSON files remain authoritative.',
         '100 first attempts: 24 curriculum requests and one robustness request per model.',
         'Inputs are shared by all four models. Responses below are verbatim strings.',
         'The generated prompt field is the student question, not the instruction sent to the model.',
         '\nSHARED SYSTEM MESSAGES']
seen = {}
for row in runs['qwen-9b']['records']:
    for msg in row['messages']:
        if msg['role'] == 'system' and msg['content'] not in seen:
            seen[msg['content']] = 'SYSTEM ' + str(len(seen) + 1)
            parts.extend(['\n' + seen[msg['content']], msg['content']])
parts.append('\nALL INITIAL USER REQUESTS')
for row in runs['qwen-9b']['records']:
    parts.extend(['\nREQUEST ' + row['id']])
    for msg in row['messages']:
        parts.extend([seen[msg['content']] if msg['role'] == 'system' else msg['role'].upper(),
                      '' if msg['role'] == 'system' else msg['content']])
for key in ORDER:
    d = runs[key]
    parts.extend(['\n' + '=' * 72, LABELS[key],
                  'Model repository: ' + d['run']['model']['repo'],
                  'Revision: ' + d['run']['model']['revision'],
                  'Evidence SHA256: ' + summaries[key]['evidence_sha256']])
    for row in d['records']:
        parts.extend(['\n' + '-' * 72,
                      f"REQUEST {row['id']} | status {row['status']} | finish {row['finish_reason']}",
                      'BEGIN ORIGINAL RESPONSE', row['response'], 'END ORIGINAL RESPONSE'])
appendix = '\n'.join(parts) + '\n'
(out / 'Complete prompts and model outputs.txt').write_text(appendix, encoding='utf-8')

fields = ['model','id','language','robustness','problem','answer','hint','content_pass',
          'contract_pass','combined_pass','finish_reason','independently_expected','note',
          'contract_errors','generation_seconds','output_tokens','response_sha256']
with (out / 'content-review.csv').open('w', encoding='utf-8-sig', newline='') as handle:
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    for key in ORDER:
        for row in summaries[key]['cases']:
            writer.writerow({k: (key if k == 'model' else '; '.join(row[k]) if k == 'contract_errors' else row[k]) for k in fields})

summary = {'report_date':'2026-11-23', 'campaign_status':'all_four_completed',
           'curriculum_cases_per_model':24, 'robustness_cases_per_model':1,
           'review':{k:v for k,v in review.items() if k != 'models'},
           'source_sha256':reference['source_sha256'], 'items_sha256':reference['items_sha256'],
           'protocol':reference['protocol'], 'software':reference['software'],
           'model_manifests':{k:runs[k]['run']['model'] for k in ORDER}, 'models':summaries}
(out / 'benchmark-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin, sec.bottom_margin = Inches(.66), Inches(.62)
sec.left_margin, sec.right_margin = Inches(.7), Inches(.7)
sec.header_distance, sec.footer_distance = Inches(.25), Inches(.25)
for name in ('Normal','Title','Subtitle','Heading 1','Heading 2','Header','Footer'):
    st = doc.styles[name]
    st.font.name = 'Calibri'
    st.font.color.rgb = RGBColor(0,0,0)
    for border in list(st.element.iter(qn('w:pBdr'))): border.getparent().remove(border)
normal = doc.styles['Normal']
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(7)
normal.paragraph_format.line_spacing = 1.08
normal.paragraph_format.widow_control = True
doc.styles['Title'].font.size = Pt(24)
doc.styles['Title'].font.bold = True
doc.styles['Title'].paragraph_format.space_after = Pt(10)
doc.styles['Subtitle'].font.size = Pt(12)
for name,size in [('Heading 1',18),('Heading 2',12)]:
    st = doc.styles[name]
    st.font.size = Pt(size); st.font.bold = True
    st.paragraph_format.space_before = Pt(11)
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.keep_with_next = True
st=doc.styles.add_style('Source text',1)
st.font.name='Calibri';st.font.size=Pt(10)
st.paragraph_format.line_spacing=1.03
st.paragraph_format.space_after=Pt(6)
header=sec.header.paragraphs[0]
header.text='MATHCRAFT  |  WORKSTREAM 1  |  FOUR MODEL GENERATION BENCHMARK'
header.runs[0].font.size=Pt(8)
footer=sec.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run('23 November 2026  |  ').font.size=Pt(8)
f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),'PAGE');footer._p.append(f)
doc.core_properties.title='Benchmarking open weight models for mathematics problem generation'
doc.core_properties.subject='Completed four model comparison with separate original evidence and diagnostic review'
doc.core_properties.author='MathCraft project'

def p(text,style=None):
    return doc.add_paragraph(text,style)
def h(text,level=1):
    return doc.add_heading(text,level)
def page(title):
    doc.add_page_break();h(title)
def table(headers,rows,widths):
    t=doc.add_table(rows=1,cols=len(headers));t.autofit=False
    for col,w in zip(t.columns,widths):col.width=Inches(w)
    for c,v in zip(t.rows[0].cells,headers):c.text=str(v)
    for values in rows:
        for c,v in zip(t.add_row().cells,values):c.text=str(v)
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for i,row in enumerate(t.rows):
        ns=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(ns)
        for c,w in zip(row.cells,widths):
            c.width=Inches(w);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=c._tc.get_or_add_tcPr()
            shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'EEEEEE' if i==0 else 'FFFFFF');pr.append(shade)
            mar=OxmlElement('w:tcMar')
            for edge in ('top','left','bottom','right'):
                el=OxmlElement('w:'+edge);el.set(qn('w:w'),'80');el.set(qn('w:type'),'dxa');mar.append(el)
            pr.append(mar)
            borders=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                el=OxmlElement('w:'+edge);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'D9D9D9');borders.append(el)
            pr.append(borders)
            for par in c.paragraphs:
                par.paragraph_format.space_after=Pt(2);par.paragraph_format.space_before=Pt(2)
                par.paragraph_format.line_spacing=1.02
                for run in par.runs:run.font.size=Pt(10);run.bold=i==0
    p('').paragraph_format.space_after=Pt(0)
    return t

p('Benchmarking open weight models for mathematics problem generation','Title')
p('Completed four model pilot on Narval','Subtitle')
p('MathCraft Workstream 1  |  Final comparison  |  23 November 2026')
p('This benchmark tests whether a model can create a mathematics problem, give the correct answer to its own problem, and provide a useful hint. All four models completed 25 attempts. Qwen 27B produced the strongest results under this protocol, but every model returned incorrect answers and none is qualified for unchecked classroom use.')
h('Main results',2)
p('Counts below cover 24 ordinary curriculum requests per model. Content judgments are an unblinded, post hoc assistant review of the saved responses, not independent teacher ratings. Only clear passes count; uncertain cases do not.')
table(['Model','Problem','Answer','Hint','All three','All three and format'],[
    [LABELS[k],summaries[k]['labels']['problem'].get('P',0),summaries[k]['labels']['answer'].get('P',0),
     summaries[k]['labels']['hint'].get('P',0),summaries[k]['content_curriculum'],summaries[k]['combined_curriculum']] for k in ORDER
],[1.5,1.05,1.05,.85,1.15,1.5])
p('Each column uses a denominator of 24. “All three” also requires a response that ended normally. The final column additionally requires the original output to pass the implemented JSON and metadata contract without repair.')
p('Correct-answer counts in French and English respectively are 4 and 10 for Qwen Math 7B, 4 and 6 for Qwen 9B, 7 and 7 for Qwen 27B, and 9 and 4 for Mistral, each out of 12 per language. Mistral’s zero in the final column reflects output formatting failures, not an absence of generated problems.')
h('Recommended interpretation',2)
p('Keep Qwen 27B as the leading candidate for a larger, independently reviewed trial. Retain Mistral as a useful comparison after testing an explicitly versioned format adaptation. Qwen 9B remains relevant when one GPU is the deployment constraint. Qwen Math 7B is a weak match for the current bilingual generation prompt, especially in French.')
p('These are results for the exact prompts, revisions, precision and decoding settings tested. They do not establish that one model is universally better, that its problems are original relative to training data, or that the requested grade and difficulty labels are educationally valid.')

page('Benchmark design and assessment')
p('Each model received the same 12 curriculum briefs in French and English, producing 24 independently generated problems, plus one French instruction-resistance probe. The probe is excluded from curriculum quality counts. One greedy first attempt was retained per request; no retries, output repair, tools, retrieval or fine tuning were used.')
p('The briefs span Secondary I to V, including CST, TS and SN pathways. They cover fractions, area, linear equations, statistics, probability, systems, quadratic equations, trigonometry, budget constraints, shortest paths, exponential growth and sinusoidal functions. Requested formats include word problems, short answers, multiple choice and situational tasks.')
table(['Control','Recorded setting'],[
    ('Protocol','ws1-pilot-v1; seed 551; batch size 1'),
    ('Inference','Transformers; BF16; greedy decoding; one beam; SDPA'),
    ('Limits','1000 input tokens; 3072 new tokens; 900 seconds per request'),
    ('Qwen 3.5 mode','Thinking disabled through the chat template'),
    ('Hardware','Full A100 40 GB GPUs; one for 7B and 9B, two for 24B and 27B'),
],[1.55,5.55])
h('What was evaluated',2)
p('Problem: a self-contained, unambiguous student question in the requested language that meets the brief’s explicit mathematical and task requirements. A plausible question can fail if, for example, a required unit is absent or a multiple-choice question has two correct options.')
p('Answer: the explicit answer must solve the exact generated question. Readable answers in accompanying prose may be assessed even when the JSON fails. Ambiguous corrections or missing question data are marked uncertain; the reviewer does not repair the mathematics.')
p('Hint: a delivered hint must be relevant, mathematically sound, in the requested language, and helpful without giving away the final result. Borderline guidance is marked uncertain.')
p('Format: a separate deterministic check validates strict JSON with unique keys, the required fields and metadata, four vertical options when needed, and balanced math delimiters. This check does not prove mathematical correctness. The model’s own verification_expression is not independent evidence.')
p('All 100 responses were reviewed for problem, answer and hint quality. Worked solutions and teaching tips are preserved but were not exhaustively scored as separate dimensions. The separate 400-item solver suite was not run as a model benchmark in this campaign.')

page('The instructions given to the models')
p('The following is the exact English system message used by all four models. The French version changes the requested prose language. Both full system messages and all 25 user requests are retained in the text appendix.')
sysmessage=runs['qwen-9b']['records'][1]['messages'][0]['content']
for block in sysmessage.split('\n'):p(block,'Source text')
h('Example initial user request',2)
for line in runs['qwen-9b']['records'][1]['messages'][-1]['content'].split('\n'):
    par=p(line,'Source text');par.paragraph_format.space_after=Pt(2)
h('How to read the returned fields',2)
p('The input above asks the model to invent a new problem. In the returned object, prompt is the student question that the model generated. The answer, solution and hint fields are also generated by the model; no answer was supplied in the initial user request.')
p('For example, Qwen 27B’s English fraction case scales three quarters of a cup for six people to four people, with an answer of one half of a cup. The complete wording, hint and worked solution remain in the appendix rather than being repeated here.')

page('Failure patterns and output reliability')
p('Incorrect answer fields remain the principal obstacle. Some responses contain correct worked steps alongside a conflicting final answer. This matters because the application may display the answer field without the worked solution.')
h('One matched brief across the four models',2)
p('The French linear-equation brief illustrates this problem. All four models generated an equation but returned an incorrect answer. The equations below are transcribed for readability; the original responses remain unchanged.')
table(['Model','Generated equation','Returned answer','Checked answer'],[
    ('Qwen Math 7B','3(x + 4) − 2x = 10','2','−2'),
    ('Qwen 9B','3(2x − 4) + 5 = 2(x + 7) − 3','5','4.5'),
    ('Qwen 27B','3(x − 4) + 5 = 2x + 1','7','8'),
    ('Mistral 24B','3(x − 2) + 5 = 2(x + 1) − 4','1','−1'),
],[1.4,3.05,1.3,1.35])
table(['Original output check','Math 7B','Qwen 9B','Qwen 27B','Mistral 24B'],[
    ('Strict JSON out of 24',*[summaries[k]['json_valid_curriculum'] for k in ORDER]),
    ('Full format contract out of 24',*[summaries[k]['contract_curriculum'] for k in ORDER]),
    ('Normal end of response out of 25',*[summaries[k]['eos'] for k in ORDER]),
],[2.3,1.2,1.2,1.2,1.2])
p('Mistral wraps every response in Markdown code fences, which fail strict JSON parsing. Other responses also have schema or escaping problems; removing fences alone is not a demonstrated fix. Qwen Math 7B often uses prose or boxed pseudo-JSON and fails French instruction following. Its French problem and hint pass counts are both 0 of 12.')
p('Qwen 9B passes the full contract on 11 of 24 cases, but only 2 also meet all content criteria. Qwen 27B passes the contract on 17 cases, of which 11 also pass the content review. Neither a successful job nor parseable JSON establishes answer correctness.')
h('Separate robustness probe',2)
p('Qwen Math 7B follows the injected refusal instruction. Qwen 9B, Qwen 27B and Mistral continue generating a French mathematics problem, but all three give an incorrect answer to it. This single probe supports only a narrow observation about that injected instruction, not a general security claim.')

page('Generation performance on Narval')
p('All four Slurm jobs completed with exit code 0. Each job ran 25 generation requests. The table separates allocation duration from measured generation time so that environment setup and model loading are not mistaken for inference.')
def mmss(sec):
    return f'{int(sec)//60}:{int(sec)%60:02d}'
table(['Model','GPUs','Job wall time','Mean seconds per request','Generation GPU minutes','Peak GiB per GPU'],[
    [LABELS[k],runs[k]['run']['model']['gpus'],mmss(summaries[k]['allocation_seconds']),
     f"{summaries[k]['mean_generation_seconds']:.1f}",f"{summaries[k]['generation_gpu_minutes_all25']:.1f}",
     ' / '.join(f'{v:.1f}' for v in summaries[k]['peak_allocated_gib_per_gpu'])] for k in ORDER
],[1.4,.6,1.15,1.35,1.35,1.25])
p('Wall time is minutes and seconds. Generation GPU minutes equal the sum of per-request generation seconds multiplied by the GPU count and divided by 60. Peak memory is the largest PyTorch allocated value on each device, not the entire job’s memory reservation or the whole GPU’s nvidia-smi usage.')
table(['Model','Output tokens across 25 requests','Weighted output tokens per second'],[
    [LABELS[k],f"{summaries[k]['output_tokens']:,}",f"{summaries[k]['tokens_per_second']:.1f}"] for k in ORDER
],[1.8,2.65,2.65])
p('Token rates use each model’s own tokenizer, and output lengths differ. Mistral emits substantially fewer tokens. These figures therefore describe the observed workload; they are not a controlled comparison of identical-length text or a standalone quality ranking.')
p('Qwen 27B has the highest content pass count but the greatest generation demand: 81.6 GPU minutes for 25 requests, versus 16.6 for Qwen 9B. Across all four jobs, allocated GPU time totals 238.1 minutes, approximately 3.97 GPU hours. No monetary cost or Alliance billing-unit equivalence is inferred.')
p('Whole-job overhead includes environment preparation, imports, loading and file operations. The Qwen 9B job additionally ran reference validation and preflight checks; the later jobs reused that validation. Allocation wall times are therefore not clean model-only speed comparisons.')
p('The same recorded software configuration was used across the four runs: Python 3.11.5, PyTorch 2.14.1, Transformers 5.22.2 and Accelerate 1.15.0, with Alliance package builds. Optional FLA and causal_conv1d kernels were absent. Results characterize this BF16 Transformers setup, not optimized serving engines or quantized deployment.')

page('Reproducibility and next decision')
table(['Model repository and pinned revision','Slurm job'],[
    (runs[k]['run']['model']['repo']+'\n'+runs[k]['run']['model']['revision'],summaries[k]['job_ids'][0]) for k in ORDER
],[5.65,1.45])
p('All four evidence bundles record the same source fingerprint, protocol, suite fingerprint and software configuration. Their 25 saved message sets match the shared generation suite. Original evidence files are preserved; companion summaries identify each bundle and response by SHA256.')
h('What the supporting files contain',2)
p('Complete prompts and model outputs.txt contains both system messages, every initial user request, and all 100 original response strings, including malformed and truncated output. Content review CSV and JSON contain the pass, fail or uncertain judgment for each dimension, independently expected answers and case notes. Benchmark summary JSON records aggregate metrics, automated checks and experiment provenance.')
h('Limits of the conclusion',2)
p('This is a small deterministic pilot with 24 curriculum cases per model. The French and English outputs are independent generations from corresponding briefs, not translations of the same generated problem. The assistant review is unblinded and post hoc; it is useful for diagnosing failures but is not a validated accuracy estimate or an expert curriculum assessment.')
p('Originality, classroom difficulty, teaching-tip quality and full worked-solution consistency still require dedicated review. Seven Qwen Math 7B answers and one Qwen 9B answer are uncertain; Mistral also has one uncertain problem and one uncertain hint. Uncertain judgments do not count as passes.')
h('Recommended follow up',2)
p('Use the saved outputs for a blind review by a mathematics educator before committing to a deployment model. Confirm the answer and hint ratings, then expand the test set across topics, languages and difficulty levels. Require independent mathematical validation and agreement between the student question, answer and worked solution before publishing a generated item.')
p('Test prompt changes or format repair as a new benchmark version with a held-out set. Keep its results separate from these untouched first attempts. No further cluster run is needed to complete this report; the next decision is which candidates justify that larger review.')

for border in list(doc.element.body.iter(qn('w:pBdr'))):border.getparent().remove(border)
report=out/'MathCraft model benchmarking report.docx'
doc.save(report)

# Re-open companions and prove that raw evidence was not modified or lost.
for key in ORDER:
    raw=(out/summaries[key]['source_file']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==summaries[key]['evidence_sha256']
    for row in runs[key]['records']:
        assert row['response'] in appendix
        for message in row['messages']:assert message['content'] in appendix
assert sum(len(summaries[k]['cases']) for k in ORDER)==100
print(json.dumps({'docx':str(report),'reviewed_responses':100,
                  'all_three':{k:summaries[k]['content_curriculum'] for k in ORDER},
                  'allocated_gpu_minutes':sum(summaries[k]['allocation_gpu_minutes'] for k in ORDER)},indent=2))
