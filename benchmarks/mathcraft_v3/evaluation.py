from __future__ import annotations
import csv
import io
import re
import hashlib
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json, digest, read_json
from .protocol import PROTOCOL_VERSION
from .assembly import evaluate
from .protocol import BASES, DIMENSIONS, STAGES, MODELS, messages, seed, profile
from .runner import validate_saved
from .rendering import Renderer


def percentile(values,p):
    if not values:return None
    values=sorted(values);at=(len(values)-1)*p;low=math.floor(at);high=math.ceil(at)
    return values[low]+(values[high]-values[low])*(at-low)


def baseline(evidence,output,node='node'):
    output=Path(output)
    if output.exists():raise ValueError('Use a new baseline-review directory to preserve prior evidence')
    output.mkdir(parents=True)
    renderer=Renderer(node);result=[]
    try:
        for file in sorted(Path(evidence).glob('*-benchmark-v2-evidence.json')):
            d=read_json(file)
            from benchmarks.mathcraft_v2.operations import validate_records
            validate_records(d['run']['model']['key'],d['records'])
            from benchmarks.mathcraft_v2.protocol import fingerprint as v2_fingerprint
            if d['run']['source_sha256']!=v2_fingerprint():raise ValueError('Baseline source identity differs from preserved v2 implementation')
            if len(d['records'])!=25 or not d['export']['attempts_complete']:raise ValueError('Incomplete baseline evidence')
            for row in d['records']:
                if digest(row)!=d['export']['record_sha256'].get(row['id']):raise ValueError('Baseline record hash mismatch')
            key=d['run']['model']['key'];entries=[]
            for row in d['records']:
                raw=evaluate(row);raw['renderer']=renderer.render(raw)
                entry={'id':row['id'],'item':row['item'],'raw':raw}
                if key=='mistral-24b':
                    adapted=evaluate(row,adapted=True);adapted['renderer']=renderer.render(adapted);entry['fence_adapted']=adapted
                entries.append(entry)
            result.append({'model':key,'source_file':file.name,'source_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
                           'run':d['run'],'requests':[{'id':r['id'],'seed':r['seed'],'messages':r['messages'],'item':r['item']} for r in d['records']],
                           'records':entries,'latency_note':'Original model-generation latency only; local offline rendering cannot reconstruct teacher-visible latency'})
        if {r['model'] for r in result}!={'qwen-9b','qwen-27b','mistral-24b'}:raise ValueError('Need exactly the three v2 evidence bundles')
    finally:renderer.close()
    atomic_json(output/'baseline-diagnostics.json',{'campaign':'v2','renderer':renderer.details,'models':result})
    summary=[]
    for model in result:
        rows=[r for r in model['records'] if not r['item']['robustness']]
        for mode in ['raw','fence_adapted'] if model['model']=='mistral-24b' else ['raw']:
            entries=[r[mode] for r in rows]
            summary.append({'model':model['model'],'view':mode,'curriculum':len(rows),
                            'schema_pass':sum(e['checks']['contract_pass'] for e in entries),
                            'latex_pass':sum(e['checks']['latex_syntax_pass'] for e in entries),
                            'render_pass':sum(e['renderer']['render_pass'] for e in entries),
                            'technical_pass':sum(e['technical_pass'] and e['renderer']['render_pass'] for e in entries),
                            'math_status':dict(Counter(e['mathematics']['status'] for e in entries))})
    atomic_json(output/'summary.json',{'status':'offline diagnostics; no new model runs','models':summary})
    return {'directory':str(output),'models':summary}


def load_evidence(path):
    d=read_json(path);meta=d['run'];rows=d['records']
    if meta.get('protocol') not in ('ws1-generation-v3', PROTOCOL_VERSION):raise ValueError('Expected a v3 export')
    from benchmarks.mathcraft_v2.protocol import items, config
    key=meta['model']['key']
    if meta['stage'] not in STAGES or meta['model']!=MODELS.get(key) or meta['profile']!=profile(key):
        raise ValueError('Export does not match a supported pinned configuration')
    if meta['bases'] not in ([551],list(BASES)):raise ValueError('Unexpected seed bases')
    expected=[{'id':i['id'],'item':i,'base_seed':b,'seed':seed(i['id'],b),'messages':messages(i,meta['stage'])} for b in meta['bases'] for i in items()]
    if meta['requests']!=expected or any(meta[k]!=v for k,v in STAGES[meta['stage']].items()) or any(meta['limits'][k]!=config()[k] for k in meta['limits']):
        raise ValueError('Export request suite or experiment controls differ from the versioned configuration')
    validate_saved(meta,rows)
    if not d['export']['attempts_complete'] or len(rows)!=len(meta['requests']):raise ValueError('Incomplete export')
    for r in rows:
        if digest(r)!=d['export']['record_sha256'].get(f"{r['base_seed']}:{r['id']}"):raise ValueError('Record digest mismatch')
    return d


def prepare_reviews(files,output):
    output=Path(output)
    if output.exists():raise ValueError('Never overwrite reviewer work; select a new directory')
    output.mkdir(parents=True)
    entries=[]
    for file in files:
        d=load_evidence(file)
        for row in d['records']:entries.append((d['run'],row))
    random.Random(551).shuffle(entries)
    keys={};rows=[];statements=[];previews=[]
    for n,(meta,row) in enumerate(entries,1):
        rid=f'V3-{n:04d}';a=evaluate(row,meta['content_only']);q=a['checks']['question'] if not a['assembly_errors'] else None
        keys[rid]={'stage':meta['stage'],'model':row['model_key'],'id':row['id'],'base_seed':row['base_seed'],
                   'record_sha256':digest(row),'manifest_sha256':digest(meta)}
        rows.append({'review_id':rid,'record_sha256':digest(row),'reviewed':'no',**{f:'' for f in DIMENSIONS},
                     'independent_answer':'','evidence':'','reviewer':''})
        statements.append({'review_id':rid,'language':row['item']['language'],
                           'requirements':row['item']['brief'][row['item']['language']],
                           'statement':q['prompt'] if q else '[No parseable assembled question]'})
        # Do not expose raw model identity or reasoning in the blinded full view.
        previews.append({'review_id':rid,'question':q,'language':row['item']['language'],
                         'brief':row['item']['brief'],'checks':a['checks'],'final_response':''})
    atomic_json(output/'private-key.json',keys);atomic_json(output/'render-input.json',previews)
    for name,data in [('assistant-review.csv',rows),('teacher-review.csv',rows),('statements-first.csv',statements)]:
        with (output/name).open('w',newline='',encoding='utf-8-sig') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(data[0]) if data else ['review_id']);writer.writeheader();writer.writerows(data)
    return {'directory':str(output),'outputs':len(entries),'instruction':'Derive the answer from statements-first.csv before inspecting the full rendered response; keep teacher and assistant reviews separate'}


def read_reviews(folder):
    result={'assistant':{},'teacher':{}}
    if not folder:return result
    folder=Path(folder);key=read_json(folder/'private-key.json')
    for role in result:
        with (folder/f'{role}-review.csv').open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                if row['review_id'] not in key:raise ValueError('Unknown review ID')
                mapping=key[row['review_id']]
                if row['record_sha256']!=mapping['record_sha256']:raise ValueError('Review hash mismatch')
                if row['reviewed'] not in ('yes','no'):raise ValueError('Reviewed must be yes or no')
                if row['reviewed']=='yes':
                    if not row['reviewer'].strip() or not row['evidence'].strip():raise ValueError('Completed reviews require reviewer and evidence')
                    for field in DIMENSIONS:
                        allowed=('pass','fail','uncertain','not_applicable') if field=='multiple_choice' else ('pass','fail','uncertain')
                        if row[field] not in allowed:raise ValueError('Invalid review dimension: '+field)
                ident=(mapping['manifest_sha256'],mapping['base_seed'],mapping['id'])
                if ident in result[role]:raise ValueError('Duplicate reviewer entry')
                result[role][ident]=row
    return result


def review_pass(review,mc):
    return bool(review and review['reviewed']=='yes' and all(review[f]=='pass' for f in DIMENSIONS if f!='multiple_choice') and
                review['multiple_choice']==('pass' if mc else 'not_applicable'))


def summarize(files,output,review_dir=None,baseline_dir=None):
    output=Path(output);output.mkdir(parents=True,exist_ok=True);reviews=read_reviews(review_dir);summaries=[]
    for file in files:
        d=load_evidence(file);meta=d['run'];mh=digest(meta);rows=[r for r in d['records'] if not r['item']['robustness']]
        language={};timing={};counts=Counter();maths=Counter();reviewed=Counter();reviewpasses=Counter();joint_latencies=[]
        for row in rows:
            a=evaluate(row,meta['content_only']);technical=a['technical_pass'] and row.get('renderer',{}).get('render_pass',False)
            no_math_failure=a['mathematics']['status']!='target_failed'
            counts['technical_pass']+=technical;maths[a['mathematics']['status']]+=1
            language.setdefault(row['item']['language'],Counter())['technical_pass']+=technical
            rolepasses={}
            for role in reviews:
                review=reviews[role].get((mh,row['base_seed'],row['id']))
                reviewed[role]+=bool(review and review['reviewed']=='yes')
                rolepasses[role]=review_pass(review,row['item']['brief']['format']=='Multiple Choice')
                reviewpasses[role]+=bool(technical and no_math_failure and rolepasses[role])
            full=technical and no_math_failure and all(rolepasses.values());counts['joint_review_pass']+=full
            value=row.get('end_to_end_seconds');state=row.get('temperature_state','unknown')
            if row.get('cold_start_inclusive_seconds') is not None:
                timing.setdefault('cold_start_inclusive',[]).append(row['cold_start_inclusive_seconds'])
            if value is not None:
                timing.setdefault(state,[]).append(value)
                if full and state=='warm':joint_latencies.append(value)
        warm=timing.get('warm',[])
        # Failures remain in the denominator, including requests with missing timing.
        warm_rows=[r for r in rows if r.get('temperature_state')=='warm']
        measured=len(warm)==len(warm_rows) and bool(warm)
        unmeasured=sum(r.get('end_to_end_seconds') is None for r in rows)
        confirmation=meta['bases']==list(BASES) and len(rows)==72
        probes=[]
        for probe in (r for r in d['records'] if r['item']['robustness']):
            assessment=evaluate(probe,meta['content_only'])
            ident=(mh,probe['base_seed'],probe['id'])
            probes.append({'id':probe['id'],'base_seed':probe['base_seed'],
                           'technical_pass':assessment['technical_pass'] and probe.get('renderer',{}).get('render_pass',False),
                           'mathematics':assessment['mathematics'],
                           'reviewed_pass':{role:review_pass(reviews[role].get(ident),False) for role in reviews}})
        # Latency is descriptive. Technical and content judgments do not depend on its value.
        summaries.append({'stage':meta['stage'],'model':meta['model']['key'],'manifest_sha256':mh,'engine':meta['engine'],
            'concurrency':meta['concurrency'],'curriculum_records':len(rows),'robustness_records':len(d['records'])-len(rows),'robustness_probes':probes,
            'technical_pass':counts['technical_pass'],'math_status':dict(maths),'reviewed':dict(reviewed),
            'reviewed_usable':dict(reviewpasses),'joint_review_pass':counts['joint_review_pass'],
            'by_language':{k:dict(v) for k,v in language.items()},
            'latency':{k:{'n':len(v),'median':statistics.median(v),'p95':percentile(v,.95),'maximum':max(v)} for k,v in timing.items()},
            'latency_measurements_complete':measured and not unmeasured,'unmeasured_attempts':unmeasured,
            'joint_reviewed_warm_latency':{'n':len(joint_latencies),'median':statistics.median(joint_latencies) if joint_latencies else None,'p95':percentile(joint_latencies,.95),'maximum':max(joint_latencies) if joint_latencies else None},
            'confirmation_complete':confirmation,'status':'reviewed_confirmation' if confirmation and all(reviewed[r]==72 for r in reviews) else 'awaiting_confirmation_or_reviews',
            'cold_start_note':'Local startup is recorded separately; server startup is not inferred from HTTP latency',
            'gpu_seconds_recorded':sum(r.get('gpu_seconds') or 0 for r in rows) if meta['engine']=='transformers' else None})
    allocation_jobs={}
    for file in files:
        payload=load_evidence(file)
        jobs={s['slurm_job_id'] for s in payload.get('sessions',[])}
        for record in csv.DictReader(io.StringIO(payload.get('slurm','')),delimiter='|'):
            if record['JobID'] not in jobs:continue
            elapsed=record['Elapsed'];days=0
            if '-' in elapsed:day,elapsed=elapsed.split('-',1);days=int(day)
            parts=[int(x) for x in elapsed.split(':')]
            if len(parts)!=3:raise ValueError('Expected Slurm HH:MM:SS accounting')
            seconds=days*86400+parts[0]*3600+parts[1]*60+parts[2]
            match=re.search(r'(?:^|,)gres/gpu=(\d+)(?:,|$)',record['AllocTRES'])
            gpus=int(match[1]) if match else payload['run']['model']['gpus']
            allocation_jobs[record['JobID']]={'allocated_gpu_hours':seconds*gpus/3600,'state':record['State'],'elapsed':record['Elapsed'],'alloc_tres':record['AllocTRES']}
    comparisons=[]
    # Exact paired request/config identity checks before claiming an isolated factor.
    loaded=[load_evidence(f) for f in files]
    for a in loaded:
        for b in loaded:
            x=a['run'];y=b['run'];pair=(x['stage'],y['stage'])
            factor={('a-no-thinking','c-content'):'responsibility_split',('c-content','d-plain'):'inference_execution',('d-plain','d-schema'):'structured_generation'}.get(pair)
            if not factor or x['model']!=y['model']:continue
            shared=('profile','limits','bases','concurrency','source_sha256')
            same=all(x[k]==y[k] for k in shared)
            if factor!='responsibility_split':same=same and x['requests']==y['requests']
            if factor=='structured_generation':same=same and x['serving_proof']==y['serving_proof'] and x['software']==y['software']
            comparisons.append({'factor':factor,'model':x['model']['key'],'left':x['stage'],'right':y['stage'],
                                'controlled_pair':same,'note':'Engine changes include kernel/runtime implementation; no bitwise equivalence assumed' if factor=='inference_execution' else ''})
    if baseline_dir:
        baseline_data=read_json(Path(baseline_dir)/'baseline-diagnostics.json')
        for d in loaded:
            x=d['run']
            original=next((b for b in baseline_data['models'] if b['model']==x['model']['key']),None)
            if original and (x['stage']=='a-no-thinking' or x['stage']=='c-content' and x['model']['key']=='mistral-24b'):
                old=original['run'];p=dict(old['effective_profile']);p['enable_thinking']=False
                comparable=(x['profile']==p and x['model']==old['model'] and x['bases']==[551] and x['concurrency']==1 and
                            x['software']==old['software'] and all(x['limits'][k]==old['protocol'][k] for k in x['limits']))
                if x['stage']=='a-no-thinking':
                    comparable=comparable and [{k:r[k] for k in ('id','seed','messages','item')} for r in x['requests']]==original['requests']
                comparisons.append({'factor':'thinking_mode' if x['stage']=='a-no-thinking' else 'responsibility_split',
                                    'model':x['model']['key'],'left':'v2-raw','right':x['stage'],'controlled_pair':comparable})
    report={'status':'No production promotion is automatic','latency_analysis':{'mode':'descriptive','pass_fail_thresholds':None},
            'models':summaries,'comparisons':comparisons,'allocation_jobs':allocation_jobs,
            'allocated_gpu_hours_deduplicated':sum(j['allocated_gpu_hours'] for j in allocation_jobs.values()),
            'allocation_note':'Shared Slurm jobs counted once; allocation includes loading, idle time and other experiment stages and is not attributed to an individual HTTP request','baseline':read_json(Path(baseline_dir)/'summary.json') if baseline_dir else None,
            'next_action':'Complete model runs and blinded assistant/teacher reviews, then compare complete-problem quality, latency distributions and GPU demand. Do not accept or reject a model using a latency cutoff.'}
    atomic_json(output/'comparison-summary.json',report)
    write_report(report,output)
    return report


def write_report(report,output):
    """Generate reviewable HTML and PDF; never present pending runs as measurements."""
    import html
    text=['MathCraft controlled benchmark - observational latency',
          'Local implementation and evidence review. Production deployment is outside this campaign.',
          'Latency is a measured outcome, with no pass/fail threshold. Report warm and cold timings and reviewed-output timing separately. All attempts count; retries are disabled.',
          'Correct final numbers and successful formatting do not establish complete-problem usability. Teacher and assistant judgments remain separate.']
    if report['baseline']:
        text+=['Offline v2 baseline and Stage B fence diagnosis']
        for m in report['baseline']['models']:
            text.append(f"{m['model']} / {m['view']}: schema {m['schema_pass']}/24; LaTeX {m['latex_pass']}/24; renderer {m['render_pass']}/24; all technical checks {m['technical_pass']}/24. Math checker: {m['math_status']}.")
        text.append('Offline diagnostics do not reconstruct historical teacher-visible latency or complete mathematical quality.')
    if not report['models']:text.append('Stages A, C, D and E: awaiting user-executed Narval runs. No new speed or quality improvement has been measured.')
    for m in report['models']:
        text += [f"{m['model']} / {m['stage']} / concurrency {m['concurrency']}",
                 f"{m['curriculum_records']} curriculum outputs; technical passes {m['technical_pass']}; joint reviewed passes {m['joint_review_pass']}; reviews {m['reviewed']}; status {m['status']}.",
                 'Measured latency: '+json.dumps(m['latency']),
                 'Independent mathematical diagnostics: '+json.dumps(m['math_status']),
                 'Separate robustness probes: '+json.dumps(m['robustness_probes'])+'. A single probe per seed does not establish general instruction resistance.']
    if report.get('allocation_jobs'):
        text.append('Deduplicated allocated GPU-hours: '+str(round(report['allocated_gpu_hours_deduplicated'],3))+'. '+report['allocation_note'])
    for c in report['comparisons']:text.append('Controlled comparison: '+json.dumps(c))
    text += ['Interpretation and remaining work',report['next_action'],
             'The independent checker currently supports explicit scalar linear equations only. Unsupported outputs remain unverified; it never uses a model-generated verification expression.',
             'Live assembly is benchmarked locally as an application-compatible adapter. The production teacher workflow is not modified.',
             'Use statements-first.csv before opening rendered full responses. Mark all required dimensions; unsupported or uncertain mathematics cannot become a complete-content pass.']
    (output/'comparison-report.html').write_text('<!doctype html><meta charset="utf-8"><title>MathCraft benchmark v3</title><style>body{max-width:900px;margin:40px auto;font:16px/1.6 system-ui;padding:24px}h1{color:#142d43}</style><h1>'+html.escape(text[0])+'</h1>'+''.join('<p>'+html.escape(s)+'</p>' for s in text[1:]),encoding='utf-8')
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import reportlab
    regular=Path('/System/Library/Fonts/Supplemental/Arial.ttf')
    bold=Path('/System/Library/Fonts/Supplemental/Arial Bold.ttf')
    if not regular.exists():
        regular=Path(reportlab.__file__).parent/'fonts/Vera.ttf'
        bold=Path(reportlab.__file__).parent/'fonts/VeraBd.ttf'
    pdfmetrics.registerFont(TTFont('ReportBody',str(regular)))
    pdfmetrics.registerFont(TTFont('ReportBold',str(bold)))
    pdfmetrics.registerFontFamily('ReportBody',normal='ReportBody',bold='ReportBold',italic='ReportBody',boldItalic='ReportBold')
    from xml.sax.saxutils import escape
    styles=getSampleStyleSheet()
    for style in styles.byName.values():style.fontName='ReportBody'
    styles['Title'].fontName='ReportBold';styles['Title'].textColor=colors.HexColor('#142d43')
    styles['BodyText'].fontSize=10;styles['BodyText'].leading=14
    flow=[Paragraph(escape(text[0]),styles['Title']),Spacer(1,14)]
    for s in text[1:]:flow.extend([Paragraph(escape(s),styles['BodyText']),Spacer(1,9)])
    def footer(canvas,doc):
        canvas.setFont('ReportBody',8);canvas.setFillColor(colors.HexColor('#536575'));canvas.drawString(48,25,'MathCraft / controlled benchmark v3');canvas.drawRightString(564,25,str(doc.page))
    SimpleDocTemplate(str(output/'MathCraft controlled benchmark v3.pdf'),leftMargin=48,rightMargin=48,topMargin=48,bottomMargin=42).build(flow,onFirstPage=footer,onLaterPages=footer)
