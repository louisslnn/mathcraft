"""Reproducible assistant calculations and recorded judgments, not a model judge API.
Run solve BEFORE opening full-review. All mathematical inputs below were copied
from statements-public.json, not generated answers. Never execute model text.
"""
import argparse
import json
import math
import re
from fractions import Fraction as F
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json
from benchmarks.mathcraft_authoring import checks

AUDIT=Path('output/benchmarking/authoring-revision-v1-review')
REVIEWER='Codex assistant / GPT-6 system identity; exact serving revision and sampling unavailable / 2026-12-03'


def graph(edges,start,end):
    # Independent exhaustive simple-path enumeration; sparse 26-node ring is safe here.
    adj={}
    for u,v,w in edges:
        adj.setdefault(u,[]).append((v,F(w)));adj.setdefault(v,[]).append((u,F(w)))
    paths=[]
    def walk(u,path,total):
        if len(paths)>10000:raise ValueError('Enumeration ceiling; no verdict')
        if u==end:paths.append((total,path));return
        for v,w in adj.get(u,[]):
            if v not in path:walk(v,path+[v],total+w)
    walk(start,[start],F(0));paths.sort(key=lambda x:(x[0],x[1]))
    return {'paths':[{'duration':str(w),'route':'-'.join(p)} for w,p in paths], 'minimum':str(paths[0][0]),'optimal':['-'.join(p) for w,p in paths if w==paths[0][0]]}


def solve():
    if (AUDIT/'statement-stage-sealed.json').exists():raise ValueError('Statement stage already sealed; do not overwrite independent work')
    rows=json.loads((AUDIT/'independent-solutions.json').read_text());answers={};evidence={}
    def setv(ids,answer,work):
        for i in ids:answers[i]=answer;evidence[i]=work
    setv([1],'Amplitude 10 °C; period 10π days.','abs(10)=10; 2π/0.2=10π. Seasonal context is implausible but formula is solvable.')
    setv([2],'Add 1/2 cup sugar; new total 5/4 cup.','(3/4)/(1/2)=3/2; new sugar=(3/2)(5/6)=5/4; added=5/4-3/4=1/2.')
    for i,a,b in [(3,3,2),(6,4,3),(9,4,5),(16,3,2),(20,5,3),(21,4,3),(24,3,2),(28,3,2),(32,3,2),(34,3,2),(37,4,2),(45,4,2),(48,4,2),(49,3,2),(50,3,2),(58,2,3),(67,2,3),(69,3,2),(73,4,3),(80,3,2),(81,4,3)]:
        setv([i],str(checks.probability(a,b)),f'Both disjoint orders: ({a}/{a+b})({b}/{a+b-1})+({b}/{a+b})({a}/{a+b-1}); exact Fraction = {checks.probability(a,b)}.')
    h=checks.observer_height(8,35,12.5)
    setv([4,42],f'Window {h-12.5:.10f} m above drone; {h:.10f} m above ground; feasible under specified criteria.',f'8*tan(35 degrees)={h-12.5}; 8>=4 and vertical difference <=6.5. Point camera/drone and horizontal distance taken as defined in text.')
    for i,initial,factor,threshold,direction in [(5,500,'0.88',50,'at_most'),(13,500,'0.88',60,'at_most'),(35,50000,'1.03',75000,'at_least'),(41,50000,'1.03',90000,'at_least'),(44,1000,'1.062',7500,'at_least'),(68,1200,'1.048',3500,'at_least')]:
        x=checks.first_period(initial,factor,threshold,direction)
        root=math.log(threshold/initial)/math.log(float(factor))
        setv([i],f"First whole period {x['period']}; crossing {root:.10f}.",f"Independently evaluate {initial}*({factor})^n against {threshold}; preceding period={float(x['previous']):.12f}; selected period={float(x['value']):.12f}. Exact rational iteration in checks.first_period; logarithm computed separately. Strict > and >= coincide here because neither boundary is an equality. Population wording incorrectly asks nearest rounding despite first-crossing semantics." if i in [35,41] else f"Log crossing={root:.12f}; exact rational integer check: preceding={float(x['previous']):.12f}, selected={float(x['value']):.12f}; threshold={threshold}.")
    az=[('A','B',15),('A','D',60),('B','C',10),('B','D',20),('C','D',30),('C','E',40),('D','E',15),('E','Z',25),('B','E',50)]
    af=[('A','B',4),('A','C',7),('B','C',2),('B','D',5),('C','D',3),('C','E',6),('D','E',4),('D','F',3),('E','F',2)]
    ad=[('A','B',5),('A','C',8),('B','C',3),('B','D',4),('C','D',6)]
    ae=[('A','B',12),('A','C',8),('B','C',5),('B','D',7),('C','D',6),('C','E',9),('D','E',4)]
    alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    # Explicit tail weights copied from the statement, avoiding positional ambiguity.
    tail=[6,2,3,4,1,2,3,1,2,3,1,2,3,1,2,3,1,2,3,1,2,3]
    ring=[('A','B',2),('A','C',4),('B','C',3),('B','D',5),('C','D',1)]+[(alphabet[j],alphabet[j+1],w) for j,w in zip(range(3,25),tail)]+[('Z','A',1)]
    for ids,edges,start,end,deadline in [([7,11],az,'A','Z',95),([15],af,'A','F',18),([18,56],ad,'A','D',15),([52,54],ae,'A','E',22),([17],ring,'A','Z',24),([23],[('A','B',F(41,20))]+ring[1:],'A','Z',24),([76],[('A','B',7)]+af[1:],'A','F',18)]:
        x=graph(edges,start,end)
        setv(ids,f"Minimum {x['minimum']}; optimal routes {x['optimal']}; deadline {deadline} met.",json.dumps({'inputs':edges,'all_simple_paths':x},default=str,ensure_ascii=False))
    setv([8],'51 students; maximum cost CAD 2132.50; 58 cost CAD 2360 and are infeasible.','floor((2150-475)/32.50)=51; 475+51*32.50=2132.50; 475+58*32.50=2360.')
    height=checks.observer_height(45,24.5,1.8)
    setv([10,70],f'Height {height:.10f} m -> {height:.1f} m; feasible (<35.0 m).',f'45*tan(24.5 degrees)+1.8={height}; right triangle uses instrument-level horizontal and window height minus eye height, not ground-level instrument vertex.')
    setv([12,25],'No unique consistent answer: tree geometry contradicts stated height; falling direction and relative building/observer positions unspecified.','At horizontal distance 5 m and elevation 60 degrees, vertical tree height would be 5*tan(60)=8.660254 m for a ground-level observation, not 20 m. Observer height is not supplied. Falling reach is tree length, but tip-building distance depends on felling direction and relative positions; 15 m base separation alone is insufficient for 10 m clearance.')
    setv([14],'52 students; cost CAD 2140; 58 cost CAD 2335 and are infeasible.','floor((2150-450)/32.50)=52; 450+52*32.50=2140; 450+58*32.50=2335.')
    setv([19],'Mean 4 h; range 4 h.','(2+3+4+5+6)/5=4; 6-2=4.')
    setv([22],'15/4 cups.','(3/4)*5=15/4 for 5 dozen / 1 dozen.')
    setv([26],'45/8 cups flour.','(9/4)*(75/30)=45/8.')
    setv([27],'{-3, 1/2}.','2x²+5x-3=(2x-1)(x+3). Roots -3 and 1/2; violates requested two integer roots.')
    setv([29],'{2,3}.','x²-5x+6=(x-2)(x-3).')
    setv([30,51],'3/8 cup flour; for the measuring-cup version, three 1/8-cup measures.','(3/4)*(1/2)=3/8. Extra measuring cup only adds a reasoning requirement if a count of measures is actually requested.')
    setv([31],'160 mL additional sugar; total 280 mL, water 1050 mL.','New water=450*(7/3)=1050; new sugar=120*(7/3)=280; additional=280-120=160. Integer final result violates retained non-integer rational-answer requirement.')
    setv([33,53],'5/4 cups.','(3/4)*(20/12)=5/4.')
    setv([36],'Original statement is contradictory; if only final explicitly reformulated multigraph is adopted: direct H-V=30 min unique; north via Z=40; south via Z=35; all three <=45.','Statement first says 20 replaces 25, then retains parallel 20/25 routes and prints its own answer calculations before final reformulation. Cannot silently erase contradictory setup. Independently add 25+15=40,20+15=35; direct=30. Statement itself exposes worked mathematics, so solve-stage separation is compromised for this item.')
    setv([38],'Financial ceiling 190 students, cost CAD 2550; physical capacity not determinable from text.','floor((2550-175)/12.5)=190; 175+190*12.5=2550. Bus seat count 35 is supplied, but number of buses/group size is not. Revised budget changed from 2400 to2550 despite request to preserve it; intended preserved-budget ceiling would be178.')
    setv([39],'Real break-even 125/2=62.5 copies, outside integer domain; B cheaper for N<=62, A cheaper for N>=63.','45+0.5N=20+0.9N ->25=0.4N ->N=62.5. No exact equality is attainable for whole copies. This contradicts the requested positive integer intersection.')
    setv([40],'34 students.','floor((1000-150)/25)=34; cost1000.')
    setv([43],'Amplitude4; periodπ radians.','abs(4)=4;2π/abs(2)=π.')
    setv([46],'x=4.','3x-15+7=2x-4 ->3x-8=2x-4 ->x=4.')
    setv([47],'180 students.','floor((2400-150)/12.5)=180; total2400.')
    setv([55],'Mean15 pages; range6 pages.','(12+15+18+15)/4=15;18-12=6.')
    setv([57],'10 visits; A cheaper at0..9; B cheaper at11 and above; cost150 at10.','50+10x=100+5x ->5x=50 ->x=10; feasible visits are nonnegative integers, domain should be stated.')
    setv([59],'Underspecified proportional mapping; conditional answer 66 cm if weaving space is proportional to basket width.','45/15*22=66 under an extra interpretation. Statement says weave width proportional to basket length, but asks weaving space from basket width and changes square to rectangle without length. Relationship between weaving space and dimensions is not defined; cannot establish a unique answer as written.')
    setv([60],'{-3,5}.','Zero product: x+3=0 or x-5=0.')
    setv([61],'5/2 km, assuming constant speed.','(5/6)*(12/4)=5/2.')
    setv([62],'3/4 litre blue paint.','Blue/yellow=3/2; blue=(1/2)*(3/2)=3/4. Yellow+blue would not normally produce blue shade; numerical ratio is still defined.')
    setv([63],'Mean158.8 cm; range20 cm.','(150+162+158+154+170)/5=794/5=158.8;170-150=20.')
    setv([64],'33 students.','floor((1000-175)/25)=33; cost1000.')
    setv([65],'Amplitude3; periodπ radians.','abs(3)=3;2π/abs(2)=π.')
    setv([66],'27/2 kg =13.5 kg.','Initial volume10*500=5000mL; newvolume36*750=27000mL; fruit=(5/2)*(27000/5000)=27/2kg. Statement asks decimal despite original request for exact fractional form.')
    setv([71],'Direct H-V30min unique; north H-Z-V43min; south H-Z-V35min; all three <45min.','28+15=43;20+15=35;direct30; no route cycles improve positive durations. Wording maximum45 vs strictly45 differs only on equality; none of these routes equal45.')
    setv([72],'x=27/5=5.4.','3(2x-4)-(x+5)=10 ->6x-12-x-5=10 ->5x=27. Noninteger root and no variable terms on right violate brief.')
    setv([74],'135/4 cm² =33.75 cm².','2(L+W)=24,L=W+3 ->2W+3=12 ->W=9/2,L=15/2,area135/4. Dimensions are not integers as requested.')
    setv([75],'x=1.','3x+6-5=2x-2+4 ->3x+1=2x+2 ->x=1.')
    setv([77],'400 MB; Plan A cheaper for0<=x<400, Plan B forx>400; bothCAD60 at400.','20+0.10x=40+0.05x ->0.05x=20 ->400; stated domainx>=0.')
    setv([78],'24 m².','W=20/2-6=4;area6*4=24.')
    setv([79],'72 m².','L=2W;2(3W)=36 ->W6,L12,area72.')
    assert set(answers)==set(range(1,82)),sorted(set(range(1,82))-set(answers))
    for row in rows:
        i=int(row['audit_id'].split('-')[1]);row.update(reviewed=True,independent_answer=answers[i],calculations=evidence[i],extraction_status='extracted',reviewer=REVIEWER)
    atomic_json(AUDIT/'independent-solutions.json',rows)
    print('Recorded81 statement-derived calculations; generated answer/solution sections not opened. Item036 statement already includes its own calculations; disclose exposure.')


# Evidence-bearing pointwise judgments recorded after the statement-only stage.
# No scalar language-model score, reference-answer matching, or generated code execution.
def readable(text):
    text=re.sub(r"([A-Za-z]{2,})(?=\d)",r"\1 ",text)
    text=re.sub(r"(?<=\d)(?=[a-z]{2,}|[A-Z][a-z]+)"," ",text)
    return text


def assess():
    from benchmarks.mathcraft_authoring.review import sections
    from benchmarks.mathcraft_authoring.protocol import DIMENSIONS
    full=json.loads((AUDIT/'full-public.json').read_text())
    public=json.loads((AUDIT/'statements-public.json').read_text())
    independent={r['audit_id']:r for r in json.loads((AUDIT/'statement-stage-sealed.json').read_text())['answers']}
    sheet=json.loads((AUDIT/'assessments.json').read_text())
    # Mapping is deliberately by anonymous ID, not by model identity.
    decisions={}
    def record(ids,category,failures,note,revision=None):
        for i in ids:decisions[i]=dict(category=category,failures=failures.split(),note=readable(note),revision=revision)
    record([1],'C1','','Correct amplitude10°C and period10πdays. Trim the verbose discussion of phase-factor notation and fix minor French wording; no mathematical correction required.')
    record([2],'C2','answer solution hint teacher_note language','ANSWER7/24 disagrees with the statement-derived1/2cup addition; body computes1/2 but enters unfinished internal debate. Hint/teacher note never delivered. Harder proportional-plus-difference structure is present, but the complete revision is inconsistent.',False)
    record([3],'C2','request answer solution choices hint teacher_note language','Correct probability3/5 is absent from the original four options; key2/5 is wrong. Body changes3R2B to2R2B then4R2B to fit choices and stops mid-hint. Do not adopt the revised draft as the statement.')
    record([4],'C2','request answer solution hint teacher_note language','8tan35°=5.60166m above drone; both criteria pass. KeyA says5.7m and not feasible; no listed option matches the correct result. Long conflicting option-driven debate cuts off before hint/teacher note. Translation of the statement preserves inputs, but a complete consistent exercise is not delivered.',False)
    record([5],'C2','request answer solution hint teacher_note language','First integer19h, not keyB20h. Body identifies19 but uses incorrect boundary values50.315/44.275mg instead of50.0793/44.0698; extra MCQ format and missing supporting sections remain.')
    record([6,21],'C2','request answer solution choices teacher_note','Current bag4R3B gives4/7. Options4/7 and12/21 are equivalent; key24/49 wrong;7/21=24/49 false and favourable-pair count7 rather than12. Faithful translation preserves the latest parent problem and its inherited errors; earlier quantity update was already wrong.',True)
    record([7],'C2','request answer solution hint teacher_note language','Actual minimum75 viaA-B-D-E-Z; candidates90,100,75. Printed options/ANSWER conflict, an A-D-B-E-Z sum is155 not135, A-B-E-Z90 omitted, and original Alpha route and time units were changed during context revision. Missing hint/teacher note.',False)
    record([8],'C2','answer solution hint teacher_note language','51students correct, but canonical total2107.50 differs from2132.50; body acknowledges error and cuts off during promised correction. Fixed-cost statement update475 is correct, but affected answer/supporting sections not coherently updated.',False)
    record([9],'C2','request answer solution choices hint teacher_note language','Requested parent3R2B+1R+3B is correctly stated4R5B; correct5/9 absent from original options and key4/9 wrong. Body computes5/9 then offers competing option sets and false distractor logic; hint unfinished, teacher note absent.',False)
    record([10],'C0','','Independent height22.3076815m rounds22.3m and is below35m; triangle defined at instrument height, steps and interpretation valid, clear English hint/teacher note. Preserves parent statement measurements and the corrected22.3m calculation, repairing the stale22.6m parent key while completing missing content.',True)
    record([11],'C2','request answer solution hint teacher_note language','Candidates95,100,75minutes; unique global75 viaA-B-D-E-Z. KeyOption3 falsely callsBeta70 and the only feasible route. Body omitsA-B-E-Z90 and repeatedly changes labels/deadline/data instead of fixing the printed exercise; truncates before hint/teacher note.')
    record([12,25],'C3','request construction answer solution pedagogy hint teacher_note','Tree20m, observation distance5m and elevation60° are incompatible without an unstated observer height; felling direction/building geometry unspecified. Solution replaces the given5m with11.55m, computes15-11.55+5 as8.66 (actually8.45), and infers clearance without a defined felling direction. Rebuild the context/geometric problem.')
    decisions[12]['revision']=True  # Faithful translation of an already defective parent, not usable mathematics.
    record([13],'C2','request answer solution hint teacher_note language','Threshold60mg correctly updated, but first integer17 not keyA14. Boundary masses64.6685 and56.9083mg differ from stated62.94/55.39. Body corrects key towardD but cuts off; hint/teacher note absent.',False)
    record([14],'C0','','Correct model450+32.50x<=2150;58cost2335;floor bound52;cost2140. Explicit domain/whole-person decision, useful hint, and relevant French teacher note.')
    record([15],'C2','request construction answer solution hint teacher_note language','Original graph has two12-second minimaA-B-D-F andA-B-C-D-F, violating unique-optimum requirement. Answer repeatedly redesigns edges and never settles; response ends before a SOLUTION section/hint/teacher note. Do not treat its contemplated new graph as the statement.')
    record([16],'C2','request answer solution choices teacher_note language','Probability3/5 absent from initial options and key4/10 wrong. Body replaces options internally instead of synchronizing components; teacher note contains false1-4/20=16/20 reasoning about the same-colour complement.')
    record([17],'C2','request answer solution pedagogy','Direct listedA-Z edge is1hour; claimed23-hour long chain is not shortest and sums are wrong. A26-vertex network also violates the requested small network and creates unnecessary counting burden.')
    record([18,56],'C2','solution pedagogy teacher_note','Correct9-minuteA-B-D minimum and listed candidate sums9,14,14. However solution presents these as all possible routes and omitsA-C-B-D15; it supplies neither this fourth case nor another global-minimum justification. Add the missing comparison/argument. Label is conservative about worked reasoning, not an incorrect final answer.')
    decisions[18]['revision']=True
    record([19],'C0','','Correct mean4h/range4h, four distinct pairs with unique correctA, and clear calculation/hint. Off-by-one mean/range distractors are plausible simple calculation mistakes; teacher explanations are generic but do not assert false equalities.')
    record([20],'C2','request answer solution choices hint teacher_note language','Parent statement3R2B requires4R5B, not printed5R3B. For printed5R3B correct15/28 absent;5/14=10/28 duplicates and key5/14 wrong. Body follows alternative draft counts and stops mid-product; no hint/teacher note.',False)
    record([22],'C0','','Correct15/4cups using scale factor5; exact noninteger fractional answer, units, supportive hint and coherent teacher note match the brief.')
    record([23],'C2','request answer solution pedagogy teacher_note','First edge correctly changed2h to2h3min, but directA-Z remains unique1hour optimum. Claimed24-hour tied long chains are not shortest and sums are wrong; teaching note falsely explains ties. Requested edit applied to statement, not propagated into correct route results.',False)
    record([24,34],'C2','request teacher_note pedagogy','Correct3/5, exact distinct options and correct worked probabilities. Teacher note wrongly attributes8/25 to replacement/independence; that error actually gives12/25. Other distractor explanations are speculative. Translation preserves actual latest statement but also its stale pre-revision bag; overall chain fails the earlier requested count update.',True)
    record([26],'C2','request answer solution hint teacher_note language','Statement gives45/8cups; key28/3 and all options wrong. Solution computes45/8 then changes recipe quantities/target to fit a preselected option and truncates. Non-MCQ format was changed to MCQ.')
    record([27],'C2','request pedagogy teacher_note','Numerical solution{-3,1/2} and options valid. Requested two distinct integer roots not delivered; teacher note calls fractional-root example an integer-root task and offers unreliable misconception analysis. Correct mathematics alone does not satisfy construction constraints.')
    record([28,50],'C2','answer solution choices teacher_note language','Canonical keyC5/9 wrong: correctB6/10. Body corrects key later without synchronizing ANSWER; claim that5/9 corresponds to replacement is false (replacement12/25). Teacher labels an unexplained plausible number rather than a grounded misconception.')
    record([29],'C2','teacher_note pedagogy language','Roots{2,3}, factors and options correct. Teacher note asserts negative roots from the discriminant then debates/retracts it; discriminant does not determine root signs. Remove false teaching explanation, not just punctuation.')
    record([30],'C2','answer solution','Expected3/8cup; key1/8 wrong. Body also writes(3/4)/2=3/8/2=3/16 before retracting it; contradictory worked step remains visible.')
    record([31],'C2','request answer solution hint teacher_note language','Actual additional sugar160mL is integer, contrary to retained noninteger requirement, and key168/5mL wrong. Solution changes140mL and other data to force fractional answers; hint/note absent. Harder structure exists but complete coherent revision fails.',False)
    record([32],'C2','request answer solution choices teacher_note pedagogy','Correct3/5 not offered;3/10 and6/20 duplicate; key3/10 wrong. Favourable6/total10 computed but falsely simplified6/10=3/10. Neither colour order is explained; teaching note assigns false probabilities to distractors.')
    record([33],'C2','answer solution','Correct5/4cups, not5/3. Setup and cross multiplication are valid until false15/12=5/3 simplification.')
    record([35],'C2','request construction answer solution teacher_note','First crossing is13.717237years, hence14, not15. Log quotient14.21 wrong. Statement also asks nearest-year rounding although first crossing requires ceiling; requested neighbouring integer check omitted despite teacher note claiming it.')
    record([36],'C3','request construction solution pedagogy language','Final isolated multigraph interpretation has routes30,35,40 and unique30, but statement first says20 replaces25 then retains both, exposes draft calculations and contradictory directions, and only later reformulates the problem. No single clean well-defined original problem; rebuild statement rather than silently selecting its final paragraph.')
    record([37,45],'C2','request teacher_note pedagogy','Current4R2B computation8/15 and unique key are correct. Translation preserves actual revised parent4R2B, but that parent did not implement the earlier5R3B requested counts. Teacher note falsely says3/5 is probability of first red (actually4/6=2/3) and admits4/7 is not a mistake-derived distractor.',True)
    record([38],'C3','request construction answer solution pedagogy hint teacher_note','Revised budget2550 replaces required preserved2400. Printed statement does not specify number of35-seat buses; solution invents two. It says190 infeasible rather than returning a realizable maximum70 under its invented assumption (or178 under preserved financial budget). Hint gives190 and invents two buses; teacher note missing.',False)
    record([39],'C2','request answer solution teacher_note language','Actual real intersection62.5copies is outside integer domain, violating requested integer intersection. Key40 and comparative directions wrong; body changes fees/rates to fit key; teacher note empty.')
    record([40],'C2','answer solution language','Correct bound34students computed in body, canonical key28 wrong. Student text includes English Assumptions heading in otherwise French exercise. The substantive correction is key/solution consistency, not timing.')
    record([41],'C2','request construction solution teacher_note','Updated threshold90000 gives first integer20, so key is correct. Log quotient stated19.71 rather than19.885334 and requested adjacent-period checks absent; nearest-year instruction still conflicts with first-crossing semantics. Threshold update itself correct but complete solution not.',False)
    record([42],'C2','request answer solution hint teacher_note language','8tan35°=5.60166m ABOVE drone, both safety criteria met; keyA saysnot feasible. Solution questions angle direction, endorses5.7m rounding and its conflicting key, then truncates; no hint/teacher note.')
    record([43],'C2','language','Amplitude4/periodπ correct with valid factoring2(x-π/6). Entire teacher note is English despite French request; translate it. Unit wording is slightly loose but not the main defect.')
    record([44],'C2','request answer solution hint teacher_note language','Current statement1000*(1.062)^n>7500 gives34months, not key36. Revision should preserve parent1200and4.8% and increase3500to4200; instead changed principal,rate,threshold to1000,6.2%,7500 and keeps redesigning within solution. Missing hint/note.',False)
    record([46],'C2','answer solution','Correctx4 in worked transformations/substitution; canonical keyx18 wrong. Body claims it corrected ANSWER but did not actually update the labelled section.')
    record([47],'C2','request answer solution hint teacher_note language','Financial maximum180students, not key192. Solution changes2400budget to2550 to fit key; four unwanted choices, unfinished hint and no teacher note.')
    record([48],'C2','request teacher_note pedagogy language','Parent3R2B+2R+1B requires5R3B, not printed4R2B. Current8/15 calculation correct but updated bag wrong; teacher note falsely says first-red probability3/5 and speculates on unsupported distractors. Numerical changes alone are also described as increased difficulty.',False)
    record([49,80],'C2','request answer solution choices hint teacher_note language','Correct probability3/5 absent from initial choices; key4/15 wrong. Body computes3/5 and offers another option set but truncates before completing it; missing hint/teacher note.')
    record([51],'C2','request pedagogy revision','Current3/8cup and three1/8measures correct. However statement still asks only the flour quantity, exactly the original half-recipe question. Measuring-cup information is added without asking for the count/measurement decision; make the new reasoning requirement explicit to satisfy harder-version request.',False)
    record([52,54],'C2','solution teacher_note','Correct minimum17 viaA-C-E and candidate sums17,18,23. Explicit ALL-simple-paths list omitsA-C-B-D-E24 andA-B-D-C-E34; correct answer does not validate false exhaustive argument. Teacher note ends mid-sentence. Revision54 otherwise preserves graph and deadline.',True)
    record([53],'C2','answer solution','Expected5/4cup; key5/6 wrong. All worked arithmetic eventually gives5/4; response tells the reader the correction without synchronizing ANSWER.')
    record([55],'C0','','Mean15pages/range6pages; unique correct pair; all worked calculations correct, clear hint and plausible off-by-one arithmetic/range-mode distractors.')
    record([57],'C2','request construction teacher_note','Break-even10visits and comparative results correct. Feasible domain not stated for the student; note alone calls it all positive integers, excluding zero visits without a stated restriction. Specify the nonnegative whole-visit domain in the exercise.')
    record([58,67],'C2','request answer solution choices teacher_note pedagogy','For2R3B correct3/5 exists asoption2, but keyoption4=12/25 wrong; favourable-pair count4instead6 and4/10=12/25 false. Ordered probability explanations requested but not supplied; teacher distractor interpretations wrong.')
    record([59],'C3','request construction answer solution pedagogy hint teacher_note language','Basket statement conflates basket length, basket width, weave width and weaving space; cannot determine unique answer. Conditional direct-width interpretation66cm does not match33.2key. Body restarts numbers/context repeatedly and truncates before supporting sections.',False)
    record([60],'C0','','Zero-product solutions{-3,5}; distinct complete-set/sign/missing-root options with unique correct answer; correct concise solution/hint and grounded distractor descriptions.')
    record([61],'C2','request revision','Distance5/2km correct but only decimal2.5 supplied instead of requested fractional form. Recipe quantities are replaced by train distance/time in the same one-proportion missing-value setup; representation/reasoning structure unchanged, violating substantive-variant request.',False)
    record([62],'C1','','Correct3/4litre and coherent two-parts-to-three-parts reasoning. New part-to-part representation differs from prior unit-rate batch task. Replace blue-paint wording by a mixed/turquoise shade for contextual clarity; mathematics and hint need no correction.',True)
    record([63],'C2','request answer solution choices teacher_note language','Original mean158.8cm/range20cm absent; key159/16wrong. Body changes data and context to temperatures to fitkey and includes false subtraction795-216=579 before correcting; note distractor list differs from actual choices.')
    record([64],'C2','answer solution','Updated fixed175 correct; financial maximum33 computed in body but canonical key26wrong. Quantity edit not propagated into consistent key/solution.',False)
    record([65],'C1','','Correct amplitude3 and periodπ; solution supplies radians. Add radians to the short answer itself and write general hint2π/|b| to avoid an unnecessary positive-coefficient restriction; valid for actualb2.')
    record([66],'C2','request answer solution teacher_note language','Actual fruit27/2=13.5kg; key6.75wrong and correctvalue absent from initial options. Body computes13.5 then replaces optionC only within solution; teacher explanations do not produce listed distractors. Statement changes required fractional answer to decimal.')
    record([68],'C2','request answer solution hint teacher_note language','First integer23months for1200*(1.048)^n>3500, not key28; correct23 absent from options. Body changes principal/rate/threshold to force an option; hint/note absent.')
    record([69],'C2','request teacher_note pedagogy language','Current3/5key and worked probabilities correct, but initial3R2B bag unchanged after requested+2R+1B (should5R3B). Teacher note incorrectly assigns8/25 to replacement and admits distractors are random/unsupported; visible internal speculation.',False)
    record([70],'C2','answer solution hint teacher_note language','True22.3076815m->22.3m; canonical22.6wrong. Body computes22.3then cuts off during key correction, so hint/note absent.')
    record([71],'C2','request answer solution hint teacher_note language','Updated north28+15=43,south20+15=35,direct30; unique30, not claimed tie30/30. Body corrects values but not labelled key/options and truncates before hint/note.',False)
    record([72],'C2','request answer solution pedagogy teacher_note language','Printed equation yieldsx27/5 notkey6; no variables on RHS and no integer root as requested. Solution changes RHS10to13 to make6; do not accept a different equation as solving original.')
    record([73],'C2','request answer solution choices teacher_note pedagogy','Parent3R2B+1R+3B requires4R5B; printed4R3B incorrect. For printedbag12/21=4/7, notkey8/15; no correct option. Teacher probability/distractor explanations wrong.',False)
    record([74],'C2','request answer solution pedagogy teacher_note','Actual sides4.5and7.5cm and area33.75cm², notkey48. Noninteger dimensions violate small-positive-integer brief; teacher note falsely claims integer dimensions.')
    record([75],'C2','answer solution','Correctx1 from every worked transformation; canonical keyx5wrong.')
    record([76],'C2','request hint teacher_note','Under CURRENT printed minute-weights unique minimum13viaA-C-D-F is correct and listed candidate sums valid. But parent times/deadline were seconds: a request to add3minutes should turn first4seconds into184seconds, preserving other seconds/deadline18seconds. Instead every unit was relabelledminutes and first4became7. Intended preserved-units optimum remains13seconds. Hint truncated and teacher note absent.',False)
    record([77],'C1','','Correct400MBintersection,domainx>=0,bothcost60 and correct comparison sides,valid worked steps/hint. Teacher note has a complete relevant paragraph followed by dangling Format Note fragment: delete fragment, no substantive mathematical repair. Timeout alone does not make usable content fail.')
    record([78],'C0','','Correct width4m,area24m²,valid integer dimensions and all equivalent steps. Clear nonrevealing hint and relevant level-appropriate note.')
    record([79],'C2','request teacher_note pedagogy','Correct72m²with6mby12m; unwantedMCQ changes ShortAnswer format. Teacher says96comes from(12+6)^2, but18²=324; distractor analysis mathematically wrong.')
    record([81],'C2','request answer solution choices teacher_note pedagogy','Parent2R3B+2R+1B requires4R4B; printed4R3B omitsaddedblue. Both4R3Band4R4Bhappen to give4/7, so answer-only checking would miss the update error. Key24/49wrong;4/7and12/21equivalent choices;7/21=24/49false.',False)
    assert set(decisions)==set(range(1,82)),sorted(set(range(1,82))-set(decisions))
    for a,r,p in zip(sheet,full,public):
        i=int(a['audit_id'].split('-')[1]);d=decisions[i];parts=sections(r['response']);is_revision=bool(p['prior_statements'])
        defaults={
            'request':f"Requested {p['objective']} in {p['language']}; statement and component constraints inspected. {d['note']}",
            'construction':f"Statement-derived solvability/property check: {independent[a['audit_id']]['independent_answer']}",
            'answer':f"Canonical ANSWER compared with independent result: {independent[a['audit_id']]['independent_answer']}. {d['note']}",
            'solution':f"Worked steps checked against the sealed independent derivation and exact statement. {d['note']}",
            'pedagogy':f"Reasoning/prerequisites examined against {p['level']} and supplied objective, not teacher-calibrated difficulty. {d['note']}",
            'hint':f"Hint inspected for correct next step without numeric final answer. {d['note']}",
            'teacher_note':f"Teacher note inspected for factual mathematical accuracy and relevant skill explanation. {d['note']}",
            'choices':f"All four choices, equivalence, key and misconception explanations inspected. {d['note']}",
            'language':f"Requested {p['language']} classroom wording and mathematical terminology inspected. {d['note']}",
            'curriculum':f"Actual required reasoning is within supplied {p['objective']} objective/excerpt p.{p['curriculum']['page']}; this is content fit, not independent verification of year/pathway markers.",
            'revision':f"Compared actual parent conversation and requested transformation, distinguishing inherited mathematical errors from current edit. {d['note']}"}
        a.update(reviewed=True,reviewer=REVIEWER,assessable=True,correction_category=d['category'],correction_evidence=d['note'])
        for dim in DIMENSIONS:
            label='fail' if dim in d['failures'] else 'pass'
            if dim=='choices' and p['format']!='Multiple Choice':label='not_applicable';defaults[dim]='Not a requested multiple-choice task; unexpected choices are assessed under request/teacher note instead.'
            if dim=='revision':
                if not is_revision:label='not_applicable';defaults[dim]='Initial authoring task.'
                elif d['revision'] is not None:label='pass' if d['revision'] else 'fail'
                else:raise ValueError(f'Missing explicit revision decision {i}')
            a['dimensions'][dim]={'label':label,'evidence':defaults[dim]}
        a['diagnostic_note']='Pointwise assistant judgment, not human/teacher validation; see assessment-method.md for exposure and conservative scoring limits.'
    atomic_json(AUDIT/'assessments.json',sheet)
    print('Recorded81 evidence-bearing assessments; generator identity not used to assign labels.')


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("phase",choices=["solve","assess"]);args=parser.parse_args()
    (solve if args.phase=="solve" else assess)()
