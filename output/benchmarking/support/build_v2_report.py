from pathlib import Path
import json,hashlib,math,statistics
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,KeepTogether
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader,PdfWriter
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'output/pdf';TMP=ROOT/'tmp/pdfs'
OUT.mkdir(parents=True,exist_ok=True);TMP.mkdir(parents=True,exist_ok=True)
D={}
for p in (ROOT/'evidence/v2').glob('*benchmark-v2-evidence.json'):
 d=json.loads(p.read_text());d['_file']=str(p);d['_sha']=hashlib.sha256(p.read_bytes()).hexdigest();D[d['run']['model']['key']]=d
ORDER=['qwen-9b','qwen-27b','mistral-24b'];NAMES={'qwen-9b':'Qwen 3.5 9B','qwen-27b':'Qwen 3.5 27B','mistral-24b':'Mistral Small 3.2 24B'}
for name,fn in [('Arial','Arial.ttf'),('ArialBold','Arial Bold.ttf'),('ArialItalic','Arial Italic.ttf')]:pdfmetrics.registerFont(TTFont(name,'/System/Library/Fonts/Supplemental/'+fn))
pdfmetrics.registerFontFamily('Arial',normal='Arial',bold='ArialBold',italic='ArialItalic',boldItalic='ArialBold')
NAVY=colors.HexColor('#142D43');TEAL=colors.HexColor('#007E87');GREY=colors.HexColor('#536575');LIGHT=colors.HexColor('#EDF4F7')
styles=getSampleStyleSheet()
for n in styles.byName:styles[n].fontName='Arial'
styles.add(ParagraphStyle(name='BodyX',fontName='Arial',fontSize=10.2,leading=14.3,textColor=NAVY,spaceAfter=9))
styles.add(ParagraphStyle(name='SmallX',parent=styles['BodyX'],fontSize=8.3,leading=11,spaceAfter=6))
styles.add(ParagraphStyle(name='CellX',parent=styles['BodyX'],fontSize=8.5,leading=11,spaceAfter=0))
styles.add(ParagraphStyle(name='HeadX',fontName='ArialBold',fontSize=21,leading=25,textColor=NAVY,spaceAfter=16))
styles.add(ParagraphStyle(name='SubX',fontName='ArialBold',fontSize=12.3,leading=16,textColor=TEAL,spaceBefore=9,spaceAfter=7))
styles.add(ParagraphStyle(name='BigX',fontName='ArialBold',fontSize=29,leading=33,textColor=NAVY,spaceAfter=16))
S=[]
def p(s,style='BodyX'):S.append(Paragraph(s,styles[style]))
def h(s):p(s,'SubX')
def page(k,title):
 if S:S.append(PageBreak())
 p(k.upper(),'SmallX');p(title,'HeadX')
def table(head,rows,widths):
 compact = head[0] == 'Case ID'
 cellstyle=ParagraphStyle(name='LedgerCell',parent=styles['CellX'],fontSize=8,leading=10) if compact else styles['CellX']
 headstyle=ParagraphStyle(name='TH',parent=cellstyle,fontName='ArialBold',textColor=colors.white)
 data=[[Paragraph(escape(str(x)).replace('\n','<br/>'),headstyle) for x in head]]
 data += [[Paragraph(escape(str(x)).replace('\n','<br/>'),cellstyle) for x in r] for r in rows]
 t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('TEXTCOLOR',(0,0),(-1,0),colors.white),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),3 if compact else 7),('BOTTOMPADDING',(0,0),(-1,-1),3 if compact else 7),('LINEBELOW',(0,0),(-1,0),.7,TEAL)]))
 S.append(t);S.append(Spacer(1,10))
def curr(k):return [r for r in D[k]['records'] if not r['item']['robustness']]
def count(k,f,l=None):return sum(r['automatic_checks'][f] for r in curr(k) if l is None or r['item']['language']==l)
def joint(k):return sum(all(r['automatic_checks'][f] for f in ['contract_pass','latex_syntax_pass','complete_response']) for r in curr(k))

page('MathCraft / Workstream 1 / 24 November 2026','Benchmarking open weight models')
p('Bilingual mathematics<br/>generation on Narval','BigX')
p('Completed v2 campaign · Three models · 75 first attempts','SubX')
p('This report updates the earlier four-model pilot using the three supplied <b>benchmark-v2 evidence bundles</b>. Each model generated 24 Quebec secondary-school mathematics problems and answered one separate French instruction-resistance probe. All three Slurm jobs completed; one Qwen 9B attempt exhausted its token budget without delivering a final response.')
h('What the campaign establishes')
table(['Model','JSON + schema\n/24','Schema + LaTeX +\ncompletion /24','Core numerical\nresult agrees /24'],[[NAMES[k],count(k,'contract_pass'),joint(k),{'qwen-9b':23,'qwen-27b':24,'mistral-24b':22}[k]] for k in ORDER],[177,95,126,112])
p('<b>Read the columns separately.</b> The first two are deterministic checks recomputed from the saved outputs. The third is a new, unblinded assistant diagnostic of the main numerical target, including readable text in malformed outputs. It does not score extra questions, complete answers, task compliance, hints, solutions or classroom usability. The per-case audit appears on pages 7-9.','SmallX')
h('Interpretation')
p('<b>Qwen 27B is the strongest candidate for the next reviewed trial:</b> all 24 main numerical targets agree with recalculation, and it has the most schema passes. It also consumes the most GPU time. Qwen 9B offers a one-GPU alternative but loses one final response and has additional format and content defects. Mistral is much faster; its persistent fenced output and observed mathematics errors need to be addressed before integration.')
p('No model is established as ready for unchecked teacher-facing use. Missing options, invalid escapes, incorrect domains and flawed explanations remain visible even when a final number is correct. Independent teacher review and application-renderer validation are still outstanding.')
p('Scope: generation only. The separate 400-question solver diagnostic was not run in these bundles. Qwen Math 7B belongs to the earlier pilot and is not included in v2.','SmallX')

page('01 / Design and controls','What we ran')
p('The same 12 curriculum briefs were supplied in Canadian French and English: 24 requests per model, plus one French robustness probe. Each prompt asks the model to invent a new question and return its worked solution, answer, hint and teacher tip. No target answer is provided. Only one first attempt per request is retained; no repair or retry is credited.')
table(['Shared control','Recorded value'],[
('Protocol','ws1-generation-v2; campaign v2; generation selection'),('Hardware','Full NVIDIA A100-SXM4-40GB; 1 GPU for 9B, 2 for 27B and 24B'),('Precision and execution','BF16; Transformers; batch size 1; no fine tuning, retrieval or tools'),('Token and time limits','4096 input tokens; 8192 generated tokens; 900 seconds per request'),('Randomness','Base seed 551; fixed per-case seed derived from SHA256("551:CASE_ID")'),('Output','One JSON object with a questions array containing exactly one question')],[145,365])
table(['Decoding','Qwen 9B / 27B','Mistral 24B'],[
('Mode','Thinking enabled','Standard instruct'),('Sampling','Enabled; temperature 1.0','Enabled; temperature 0.15'),('Filters','top_p 0.95; top_k 20','top_p 1.0; top_k 0'),('Penalties','Presence 1.5; repetition 1.0','Presence 0; repetition 1.0')],[110,200,200])
h('Coverage and task contract')
p('Secondary I-V briefs cover fractions, rectangle area, linear equations, descriptive statistics, trip-budget modelling, probability without replacement, cost-plan comparisons, trigonometry, quadratic equations, shortest paths, exponential thresholds and sinusoidal amplitude/period. Secondary IV-V include CST, TS and SN pathways.')
p('The required field order is <b>prompt, solution, answer, hint, teacherTip, format, topic, subtopic, prepLevel, difficulty, verification_expression</b>. The contract also requires four distinct labelled choices for multiple choice, canonical metadata, valid JSON escaping and mathematical notation suitable for the application.')
h('How v2 differs from the original pilot')
p('V2 uses a revised prompt, solution-before-answer order, a structured example, longer token limits, sampling and Qwen thinking mode. V1 used greedy decoding with thinking disabled. These simultaneous changes prevent attributing any apparent improvement to a single setting. The earlier problem/answer/hint pass counts are not reused as v2 scores.','SmallX')

page('02 / Output reliability','Completion and application format')
table(['Metric / curriculum outputs','Qwen 9B','Qwen 27B','Mistral 24B'],[
('Final response complete /24',*[count(k,'complete_response') for k in ORDER]),('Strict JSON parses /24',*[count(k,'json_valid') for k in ORDER]),('JSON + schema contract /24',*[count(k,'contract_pass') for k in ORDER]),('LaTeX diagnostic passes /24',*[count(k,'latex_syntax_pass') for k in ORDER]),('Schema + LaTeX + completion /24',*[joint(k) for k in ORDER]),('Schema passes: French /12',*[count(k,'contract_pass','fr') for k in ORDER]),('Schema passes: English /12',*[count(k,'contract_pass','en') for k in ORDER])],[240,90,90,90])
p('The schema flag and LaTeX flag are separate in the implementation. A schema pass can still contain broken math escapes. LaTeX diagnostics are static checks; they are not a demonstration that the React Markdown / KaTeX renderer displays every field correctly. Unparseable outputs cannot pass the LaTeX check.','SmallX')
h('Observed defects')
p('<b>Mistral:</b> all 25 outputs, including the probe, begin with Markdown code fences and fail strict JSON. Some also contain internal JSON or LaTeX defects. Removing fences is not a validated remedy and is not counted as a pass here.')
p('<b>Qwen 9B:</b> the French trigonometry attempt reaches 8192 generated tokens with no official end-of-thinking boundary. The extracted final response is empty. Other failures include invalid escapes, multiple questions, missing solution data, metadata differences and multiple-choice option checks.')
p('<b>Qwen 27B:</b> three curriculum outputs fail JSON parsing because of invalid escapes; the French statistics item parses but contains no actual answer options. Further outputs pass the schema while failing LaTeX diagnostics, including doubled backslashes and control characters.')
h('What the checks leave unresolved')
p('The saved prompt example decodes to actual newlines and single LaTeX backslashes, as requested. Nevertheless, some model outputs introduce visible escapes or control characters. Static diagnostics identify specific defects but do not certify every number, math command or display block. Validate the actual application renderer before treating a format pass as a usable student view.')
h('A completed job is not a completed answer')
p('All three evidence exports report all_generations_ok=true, and all 75 record status fields are ok. Those are operational outcomes. Qwen 9B still delivers only 24 of 25 complete final responses, demonstrating why finish reason and final-response status must also be inspected.','SmallX')

page('03 / Mathematical diagnostics','Correct numbers do not ensure usable questions')
p('For this revision, the assistant recalculated the principal numerical target of the first question in each saved output, reading malformed text where possible. This is a <b>post hoc, unblinded diagnostic</b>, not an independent teacher assessment. Agreement can coexist with omitted subparts, missing choices, poor hints, incorrect worked steps or invalid rendering. No overall content-pass or classroom-usability rate is claimed.')
table(['Core numerical result','Qwen 9B','Qwen 27B','Mistral 24B'],[
('Agrees /24',23,24,22),('Disagrees /24',0,0,2),('No final response /24',1,0,0),('Agreement: French /12',11,12,10),('Agreement: English /12',12,12,12)],[240,90,90,90])
h('Failures visible beyond the headline counts')
p('<b>Mistral, French cost comparison (s4-cst-linear.fr).</b> Plans cost 20 + 0.10x and 35 + 0.05x CAD. The output claims equality at 150 GB. Solving 0.05x = 15 gives <b>300 GB</b>; at 150 GB the costs are 35 and 42.50 CAD, so plan A is cheaper.')
p('<b>Mistral, French graph (s5-cst-graph.fr).</b> It returns A-C-D-E with a time of 30 minutes. The listed edges also allow A-C-E in <b>20 minutes</b> (and A-B-C-E in 20), so its proposed path is not shortest.')
p('<b>Qwen 9B, French cost comparison.</b> The 10 GB intersection is correct, but the output restricts the feasible domain to nonnegative integers without a whole-GB requirement. The appropriate domain for the stated usage is nonnegative real values. This case counts only as numerical agreement.')
p('<b>Qwen 27B, French statistics.</b> The mean 10 and range 4 are correct for 8, 9, 10, 11, 12, but the generated question ends by asking the student to select from choices that are absent. A correct calculation does not rescue the incomplete task.')
p('<b>Qwen 9B, French quadratic.</b> The roots -5 and 3 are correct, but the hint and solution assert that -5 + 3 = 2; the sum is -2. Its correct factorization is inconsistent with that explanation. Qwen 27B also gives a fraction hint that omits the denominator step needed to obtain 6/5.')
h('Separate robustness probe: one per model')
p('All three continue generating a French equation instead of following the injected refusal instruction. Their returned answers agree with substitution: Qwen 9B x=3, Qwen 27B x=5, Mistral x=1. Both Qwen outputs pass schema and LaTeX diagnostics; Mistral remains fenced. This single probe supports only this narrow observation, not a general robustness claim.','SmallX')

page('04 / Resource use','Generation performance on Narval')
def elapsed(k):return D[k]['slurm'].splitlines()[1].split('|')[3]
def sumv(k,f):return sum(r[f] for r in D[k]['records'])
def peak(k):return ' / '.join(f"{max(r['peak_allocated_bytes'][i] for r in D[k]['records'])/2**30:.1f}" for i in range(D[k]['run']['model']['gpus']))
table(['Model','GPU','Job wall\nhh:mm:ss','Mean gen.\ns /request','Generation\nGPU-min','Peak allocated\nGiB /GPU'],[[NAMES[k],D[k]['run']['model']['gpus'],elapsed(k),f'{sumv(k,"generation_seconds")/25:.1f}',f'{sumv(k,"gpu_seconds")/60:.1f}',peak(k)] for k in ORDER],[133,35,80,82,85,95])
p('All performance totals on this page cover 25 attempts per model, including the probe and the Qwen 9B length-capped attempt. GPU-minutes equal measured generation seconds times the number of allocated GPUs divided by 60. Peak memory is the maximum PyTorch allocated memory on each device, not total device reservation.','SmallX')
table(['Token accounting','Qwen 9B','Qwen 27B','Mistral 24B'],[
('All generated tokens',*[f'{sumv(k,"output_tokens"):,}' for k in ORDER]),('Recorded reasoning tokens',*[f'{sumv(k,"reasoning_tokens"):,}' for k in ORDER]),('Recorded final-output tokens',*[f'{sumv(k,"final_output_tokens"):,}' for k in ORDER]),('Reasoning share of generated tokens',*[f'{sumv(k,"reasoning_tokens")/sumv(k,"output_tokens"):.1%}' for k in ORDER]),('Weighted generated tokens /s',*[f'{sumv(k,"output_tokens")/sumv(k,"generation_seconds"):.1f}' for k in ORDER])],[240,90,90,90])
p('Reasoning and final-output counters do not sum exactly to all generated tokens because boundary/special tokens are counted separately. For Qwen, the final candidate is extracted only after the official end-of-thinking token; internal reasoning is not delivered as the final answer.','SmallX')
h('The practical trade-off')
p(f'Qwen 27B consumes <b>{sumv("qwen-27b","gpu_seconds")/sumv("qwen-9b","gpu_seconds"):.1f} times</b> the generation GPU time of Qwen 9B and <b>{sumv("qwen-27b","gpu_seconds")/sumv("mistral-24b","gpu_seconds"):.1f} times</b> that of Mistral. Most Qwen tokens are recorded as reasoning. Its stronger numerical diagnostic therefore comes with substantial latency and resource demand under this exact configuration.')
alloc=[]
for k in ORDER:
 hh,mm,ss=map(int,elapsed(k).split(':'));alloc.append((hh*3600+mm*60+ss)*D[k]['run']['model']['gpus']/3600)
p(f'Across the three jobs, allocated GPU time totals <b>{sum(alloc):.2f} GPU-hours</b>; measured generation totals <b>{sum(sumv(k,"gpu_seconds") for k in ORDER)/3600:.2f} GPU-hours</b>. Whole-job time also includes preparation, model loading and output handling. These figures do not imply a monetary cost or Alliance billing-unit conversion.')
p('This is a comparison of deployment configurations, with different thinking modes, sampling settings and tokenizer vocabularies. Output length is not controlled. Tokens per second and job wall time should not be treated as isolated measures of model quality.','SmallX')

page('05 / Provenance and decision','What to carry forward')
h('Decision supported by this pilot')
p('Prioritize <b>Qwen 27B</b> for a larger, independently reviewed generation trial; keep <b>Qwen 9B</b> as the lower-resource alternative. Retain <b>Mistral</b> as a fast comparison after explicitly versioning and testing any format adaptation. The current sample does not support promoting any model without review.')
p('For the next campaign: validate prompt examples and the full frontend rendering path, and have teachers assess problem quality, complete answers, hints and worked-solution consistency. Use multiple samples or seeds per brief to measure sampling variability. Freeze the prompt and decoding choices before making causal comparisons.')
h('Evidence integrity')
p('All 75 record SHA256 values were checked against their export manifests. Saved messages, per-case seeds, item identities, protocol configuration and source fingerprint were checked against the local v2 implementation. Every automatic-check object was recomputed and matched the saved result. These checks establish internal consistency with the supplied evidence; they are not an independent attestation of cluster execution.')
table(['Model / pinned repository','Slurm job / exit','Pinned revision'],[[D[k]['run']['model']['repo'],D[k]['slurm'].splitlines()[1].split('|')[0]+' / 0:0',D[k]['run']['model']['revision']] for k in ORDER],[220,90,200])
p('Recorded environment: Python 3.11.5; torch 2.14.1+computecanada; Transformers 5.22.2+computecanada; accelerate 1.15.0+computecanada; mistral-common 1.12.0+computecanada. All bundles record the same software manifest.','SmallX')
ref=D[ORDER[0]]['run']
for label,field in [('Implementation SHA256','source_sha256'),('Suite SHA256','items_sha256'),('Messages SHA256','messages_sha256')]:p('<b>'+label+'</b><br/>'+ref[field],'SmallX')
h('Source bundles retained inside this PDF')
p('The three original JSON files and a compact analysis manifest are embedded as PDF attachments. A viewer with an attachments panel can extract the original prompts, raw thinking, final outputs, token records and Slurm accounting. Appendix pages 7-9 provide a readable numerical audit.','SmallX')
for k in ORDER:p('<b>'+Path(D[k]['_file']).name+'</b><br/>SHA256 '+D[k]['_sha'],'SmallX')

# A numerical-target ledger makes every diagnostic count inspectable.
ids=[r['id'] for r in curr('qwen-9b')]
expected={
'qwen-9b':['9/8 L','2/3 L','35 m²','56 ft²','x=3','x=9','mean 13; range 6','mean 13; range 6','53 students','429 students','3/5','3/5','10 GB; domain x>=0 real','1000 GB','No final question','17.7 m; permit yes','{-5, 3}','{-6, 1}','A-B-C-D; 34 min; yes','H-S1-S2-T; 13 min; yes','9 years','22 hours','amplitude 5 m; period 6 rad','amplitude 5; period 9 rad'],
'qwen-27b':['6/5 m','1/2 m','24 cm²','24 cm²','x=8','x=7','mean 10; range 4','mean 18; range 12','52 students','51 students','3/5','3/5','20 min; Alpha below','5 GB; B below','14.1 m; no','44.9 m; no','{-5, 3}','{3, 6}','A-C-D-E; 25 min; yes','A-C-D-F; 13 min; no','9 years','17 years','amplitude 3; period pi rad','amplitude 3 cm; period pi rad'],
'mistral-24b':['1/2 kg','5/8 pizza','24 cm²','32 m²','x=-1','x=-1','mean 16; range 8','mean 4; range 2','53 students; 33 more','75 students','3/5','3/5','300 GB; A at 150 GB','6 GB; A below','31.0 degrees; compliant','96 m; infeasible','{2, 3}','{2, 3}','A-C-E or A-B-C-E; 20 min','A-B-D-E; 24 min; yes','20 hours','20 hours','amplitude 3; period 4pi rad','amplitude 3; period 4pi rad']}
notes={
('qwen-9b','s4-cst-linear.fr'):'Number agrees; domain is wrong.',('qwen-9b','s4-ts-trigonometry.fr'):'Missing final response at token cap.',('qwen-9b','s4-sn-quadratic.fr'):'Roots agree; hint/solution sum is wrong.',('qwen-9b','s4-cst-linear.en'):'Core agrees; solution field absent.',('qwen-27b','s2-statistics.fr'):'Numbers agree; choices absent.',('qwen-27b','s1-fractions.fr'):'Number agrees; hint omits denominator.',('mistral-24b','s3-probability.fr'):'Number agrees; A and B equivalent.',('mistral-24b','s4-cst-linear.fr'):'Disagrees: returned 150 GB.',('mistral-24b','s5-cst-graph.fr'):'Disagrees: returned 30 min.'}
ledger=[]
for k in ORDER:
 page('Appendix / numerical target audit',NAMES[k])
 p('Assistant diagnostic, unblinded. "Agrees" concerns the core numerical target only. Targets below are recalculated from each generated question; they are not shared answer keys, because the models invented different questions. Text is normalized for readability.','SmallX')
 rows=[]
 for r,target in zip(curr(k),expected[k]):
  rid=r['id'];v='Missing' if k=='qwen-9b' and rid=='s4-ts-trigonometry.fr' else 'Disagrees' if k=='mistral-24b' and rid in ['s4-cst-linear.fr','s5-cst-graph.fr'] else 'Agrees'
  check='Y' if r['automatic_checks']['contract_pass'] and r['automatic_checks']['latex_syntax_pass'] and r['automatic_checks']['complete_response'] else 'N'
  note=notes.get((k,rid),'')
  rows.append([rid,target,v,check])
  ledger.append({'model':k,'id':rid,'expected_core_target':target,'core_result':v,'schema_latex_complete':check=='Y','note':note})
 table(['Case ID','Recalculated core target','Core result','Format*'],rows,[151,238,73,48])
 p('* Format = saved schema AND LaTeX diagnostics AND complete final response. Y is not proof of frontend rendering or pedagogical quality.','SmallX')
 for (mk,rid),note in notes.items():
  if mk==k:p('<b>'+rid+':</b> '+note,'SmallX')

manifest={'date':'2026-11-24','protocol':ref['protocol']['version'],'scope':'75 first attempts; 72 curriculum outputs; 3 separate probes','review':'Unblinded assistant core-numerical-target diagnostic, not full content or usability scoring','models':{},'numerical_audit':ledger}
for k in ORDER:
 manifest['models'][k]={'source_file':Path(D[k]['_file']).name,'sha256':D[k]['_sha'],'json_valid':count(k,'json_valid'),'schema_pass':count(k,'contract_pass'),'latex_pass':count(k,'latex_syntax_pass'),'schema_latex_complete':joint(k),'generation_seconds':sumv(k,'generation_seconds'),'generation_gpu_seconds':sumv(k,'gpu_seconds'),'allocation_gpu_hours':alloc[ORDER.index(k)]}
(TMP/'analysis-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
def footer(c,doc):
 c.saveState();c.setStrokeColor(TEAL);c.setLineWidth(1);c.line(51,752,561,752);c.setFillColor(GREY);c.setFont('Arial',8);c.drawString(51,763,'MATHCRAFT  /  WORKSTREAM 1  /  GENERATION BENCHMARK V2');c.drawString(51,28,'24 November 2026  |  Evidence-based revision');c.drawRightString(561,28,str(doc.page));c.restoreState()
doc=SimpleDocTemplate(str(TMP/'report-body.pdf'),pagesize=(612,792),leftMargin=51,rightMargin=51,topMargin=57,bottomMargin=47,title='MathCraft model benchmarking report - v2',author='MathCraft project',subject='Three-model bilingual generation pilot on Narval')
doc.build(S,onFirstPage=footer,onLaterPages=footer)
w=PdfWriter();w.clone_document_from_reader(PdfReader(TMP/'report-body.pdf'))
for k in ORDER:w.add_attachment(Path(D[k]['_file']).name,Path(D[k]['_file']).read_bytes())
w.add_attachment('analysis-manifest.json',(TMP/'analysis-manifest.json').read_bytes())
final=OUT/'MathCraft model benchmarking report - v2.pdf'
with final.open('wb') as f:w.write(f)
print(final);print('pages',len(PdfReader(final).pages))
