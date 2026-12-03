from __future__ import annotations
import hashlib
import json
from pathlib import Path
from benchmarks.mathcraft.common import digest
from benchmarks.mathcraft_v3.protocol import MODELS, profile, seed

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
VERSION = 'authoring-revision-v1'
LIMITS = dict(max_input_tokens=16384, max_new_tokens=2048, timeout_seconds=120, generation_seconds=3600)
DIMENSIONS = ('request', 'construction', 'answer', 'solution', 'pedagogy', 'hint', 'teacher_note', 'choices', 'language', 'curriculum', 'revision')
CAPABILITIES = dict(understanding=['request'], construction=['construction'], correctness=['answer','solution'], pedagogy=['pedagogy','hint','teacher_note','choices'], bilingual=['language'], revision=['revision'])
SYSTEM = '''Author useful, mathematically correct exercises for Québec secondary-school teachers. Use the supplied curriculum excerpt and educational objective; a topic label alone does not establish alignment. Choose the problem's mathematical structure, quantities, relationships and question yourself. State all assumptions, units, domains and rounding needed. Solve exactly the problem you state and check requested uniqueness and practical constraints. Match the requested level and difficulty through reasoning, not merely larger numbers. Provide a helpful hint without revealing the answer. Use clear natural classroom language in the requested language.
Return readable text, NOT JSON, using these exact section markers in this order:
STATEMENT:
OPTIONS: (only for multiple choice; exactly four distinct contents, one per line)
ANSWER:
SOLUTION:
HINT:
TEACHER_NOTE:
In TEACHER_NOTE briefly identify the reasoning practised and why it matches the supplied objective; for multiple choice identify the misconception behind each distractor. Include all required mathematical steps, but keep the exercise concise. Plain mathematical notation is allowed; no Markdown/LaTeX delimiter policy is imposed. Do not include code, internal deliberation, or a preamble. On revision return the COMPLETE updated exercise, with all affected sections updated and unaffected constraints preserved. Explicit later teacher changes supersede conflicting earlier requirements.'''


def tasks():
    briefs = json.loads((REPO/'benchmarks/mathcraft/config/briefs.json').read_text())
    curriculum = json.loads((ROOT/'curriculum.json').read_text())
    langs = ['fr','en','fr','en','fr','fr','en','fr','en','en','fr','fr']
    rows = []
    for i,(b,lang) in enumerate(zip(briefs,langs)):
        ref = curriculum['references'][i]
        rows.append(dict(id=f'P{i+1:02}',kind='initial',language=lang,parent=None,brief=b,objective=b['subtopic'],request=b[lang],curriculum={**ref,'url':curriculum['url'],'source_sha256':curriculum['sha256']},capabilities=list(CAPABILITIES)[:-1]))
    for ident,source,lang in [('P13',0,'en'),('P14',5,'en'),('P15',9,'fr')]:
        row=dict(rows[source]);row.update(id=ident,language=lang,request=row['brief'][lang]);rows.append(row)
    # Tighten the observed loophole: fraction subtraction alone is not proportional reasoning.
    for row in rows:
        if row['brief']['id']=='s1-fractions':
            row['request'] += ' Require finding an unknown quantity using a ratio or scale factor, not fraction subtraction alone. The final answer must be a non-integer rational number.'
        if row['brief']['id']=='s4-ts-trigonometry':
            row['request'] += ' State an explicit numerical feasibility criterion so the decision can be verified.'
        if row['brief']['id']=='s3-probability':
            row['request'] += ' Explain both colour orders and why their probabilities are added.'
    revisions = [
        ('P06','fr','quantity','Ajoute deux objets de la première couleur citée dans l’énoncé et un objet de la seconde couleur. Actualise tout l’exercice.'),
        ('R01','en','translation','Translate the complete latest revised exercise into English. Preserve the updated contents of the bag and all mathematical meaning.'),
        ('P14','en','quantity','Add one object of the first colour named in the statement and three of the second colour. Update the complete exercise.'),
        ('P01','fr','harder','Rends cet exercice plus difficile en ajoutant une exigence de raisonnement liée à l’objectif, sans simplement grossir les nombres. Conserve le niveau scolaire et l’objectif.'),
        ('P13','en','variant','Create a substantially different exercise practising the same skill at the same level and difficulty. Change the context and mathematical setup or representation; changing names and numbers alone is insufficient.'),
        ('P05','fr','quantity','Augmente le coût fixe de 25 CAD. Garde le budget et le coût par personne identiques. Actualise tout, y compris la décision entière réalisable; signale explicitement toute impossibilité.'),
        ('P10','en','context','Change the real-world context while preserving the exact vertices, edge list, weights, route question and deadline. Update every section to fit the new context.'),
        ('P15','fr','quantity','Augmente de trois minutes la durée de la première arête dans la liste de l’énoncé. Conserve les autres durées et l’échéance. Recalcule les plus courts trajets et signale tous les ex aequo éventuels : la nouvelle version peut avoir plusieurs trajets optimaux.'),
        ('P11','fr','quantity','Augmente le seuil de 20 %, sans changer la quantité initiale, le taux ni l’unité de temps. Actualise la première période entière et la vérification de la période voisine.'),
        ('P08','en','translation','Translate the complete exercise into English. Preserve all measurements, geometry, precision, feasibility criteria and mathematical meaning.')]
    byid={t['id']:t for t in rows}
    for i,(parent,lang,change,request) in enumerate(revisions,1):
        base=byid[parent]
        row={**base,'id':f'R{i:02}','kind':'revision','parent':parent,'language':lang,'change':change,'request':request,'capabilities':list(CAPABILITIES)}
        rows.append(row);byid[row['id']]=row
    return rows


def initial_user(task):
    b=task['brief'];r=task['curriculum']
    return json.dumps(dict(language=task['language'],level=b['level'],format=b['format'],difficulty=b['difficulty'],educational_objective=task['objective'],request=task['request'],curriculum_excerpt=r['excerpt'],reference=f"{r['url']} — printed p. {r['page']}"),ensure_ascii=False)


def messages(task,records):
    if not task['parent']:
        return [{'role':'system','content':SYSTEM},{'role':'user','content':initial_user(task)}]
    parent=records[task['parent']]
    return parent['messages']+[{'role':'assistant','content':parent['response']},{'role':'user','content':task['request']}]


def source_files():
    # Include the inherited loaders/configs and every campaign instrument, never review data or keys.
    files=[]
    for folder in ('mathcraft','mathcraft_v2','mathcraft_v3','mathcraft_delivery','mathcraft_authoring'):
        for p in (REPO/'benchmarks'/folder).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.json','.md','.sh','.mjs','.txt'):
                files.append(p)
    files.append(REPO/'benchmarks/__init__.py')
    return sorted(set(files))


def identity():
    return dict(version=VERSION,models=MODELS,profiles={m:profile(m) for m in MODELS},limits=LIMITS,system=SYSTEM,tasks=tasks(),dimensions=list(DIMENSIONS),source_sha256=digest({str(p.relative_to(REPO)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files()}),latency_policy='descriptive; resource caps are not usability thresholds',retries=0)
