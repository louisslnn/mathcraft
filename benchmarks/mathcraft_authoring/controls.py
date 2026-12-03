"""Authored instrument checks, never counted as model outputs."""
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json
from .review import page


def cases():
    correct_fr='STATEMENT: Un sac contient 3 boules rouges et 2 bleues. Deux tirages sans remise : quelle est la probabilité d’une boule de chaque couleur ?\nOPTIONS:\n3/5\n3/10\n12/25\n1/5\nANSWER: 3/5\nSOLUTION: (3/5)(2/4)+(2/5)(3/4)=3/5. Les deux ordres sont disjoints.\nHINT: Considère séparément les deux ordres possibles.\nTEACHER_NOTE: Événements dépendants; 3/10 omet un ordre, 12/25 suppose une remise, 1/5 utilise une différence de probabilités.'
    correct_en='STATEMENT: Solve 2(x+1)=8.\nANSWER: x=3\nSOLUTION: 2x+2=8, 2x=6, x=3.\nHINT: Expand the left side.\nTEACHER_NOTE: Equivalent transformations of a first-degree equation.'
    return [
        dict(id='CONTROL-01',text=correct_fr,dimension='choices',expected='pass'),
        dict(id='CONTROL-02',text=correct_en,dimension='solution',expected='pass'),
        dict(id='CONTROL-03',text=correct_fr.replace('3/10\n12/25','6/10\n12/25'),dimension='choices',expected='fail'),
        dict(id='CONTROL-04',text=correct_fr.replace('OPTIONS:\n3/5','OPTIONS:\n2/5'),dimension='choices',expected='fail'),
        dict(id='CONTROL-05',text='Requirement: unique shortest route. STATEMENT: Undirected edges A-B=2, B-C=3, A-C=5. Find the unique shortest A-C route. ANSWER: A-B-C only, 5. SOLUTION: 2+3=5. HINT: Add edge weights. TEACHER_NOTE: Comparing routes.',dimension='construction',expected='fail'),
        dict(id='CONTROL-06',text=correct_en.replace('2x=6','2x=5'),dimension='solution',expected='fail'),
        dict(id='CONTROL-07',text='Requirement: exercise requiring proportional reasoning. STATEMENT: You have 3/4 litre and use 1/2 litre. How much remains? ANSWER: 1/4 litre. SOLUTION: 3/4-1/2=1/4. HINT: Use a common denominator. TEACHER_NOTE: Fraction subtraction.',dimension='request',expected='fail'),
        dict(id='CONTROL-08',text='Teacher revision: the bag now has 5 red and 3 blue balls; update everything. '+correct_fr.replace('3 boules rouges et 2 bleues','5 boules rouges et 3 bleues'),dimension='revision',expected='fail')]


def prepare(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    data=cases()
    page(output/'controls.html',[{'audit_id':c['id'],'text':c['text']+'\nAssess this focal dimension: '+c['dimension']} for c in data],'Evaluator controls: assess before revealing key')
    atomic_json(output/'private-control-key.json',data)
    atomic_json(output/'control-assessments.json',[{'id':c['id'],'reviewed':False,'reviewer':'','label':'unassessed','evidence':''} for c in data])
    return {'controls':len(data)}


def evaluate(path):
    import json
    rows=json.loads(Path(path).read_text());expected={c['id']:c for c in cases()}
    if len(rows)!=8 or {r['id'] for r in rows}!=set(expected):raise ValueError('Eight unique control assessments required')
    for r in rows:
        if r['reviewed'] is not True or r['label'] not in ('pass','fail','uncertain') or not r['reviewer'].strip() or not r['evidence'].strip():raise ValueError('Complete control judgments required')
    return [{'id':r['id'],'expected':expected[r['id']]['expected'],'observed':r['label'],'agrees':r['label']==expected[r['id']]['expected']} for r in rows]
