"""Small independent mathematical instruments. Never evaluate model code."""
from fractions import Fraction
import math


def probability(a,b):
    if type(a) is not int or type(b) is not int or min(a,b)<1:raise ValueError('Positive integer colour counts required')
    return Fraction(2*a*b,(a+b)*(a+b-1))


def choices(values,answer):
    v=[Fraction(x) for x in values];target=Fraction(answer)
    return {'distinct':len(v)==len(set(v)),'correct_indices':[i for i,x in enumerate(v) if x==target],'exactly_one_correct':sum(x==target for x in v)==1}


def shortest_routes(edges,start,end):
    graph={};seen=set()
    for u,v,w in edges:
        key=frozenset((u,v))
        if u==v or key in seen or Fraction(w)<=0:raise ValueError('Simple undirected graph with positive weights required')
        seen.add(key);graph.setdefault(u,[]).append((v,Fraction(w)));graph.setdefault(v,[]).append((u,Fraction(w)))
    if len(graph)>8:raise ValueError('At most eight vertices for bounded exhaustive checking')
    paths=[]
    def visit(u,path,total):
        if u==end:paths.append((total,path));return
        for v,w in graph.get(u,[]):
            if v not in path:visit(v,path+[v],total+w)
    visit(start,[start],Fraction(0));paths.sort(key=lambda p:(p[0],p[1]))
    return {'paths':paths,'optimal':[p for w,p in paths if w==paths[0][0]] if paths else [],'minimum':paths[0][0] if paths else None}


def first_period(initial,factor,threshold,direction='at_least',max_period=100000):
    # Exact rational iteration also verifies the preceding integer, without log rounding.
    initial,factor,threshold=map(Fraction,(initial,factor,threshold))
    if min(initial,factor,threshold)<=0 or direction not in ('at_least','at_most'):raise ValueError('Invalid exponential data')
    if (direction=='at_least' and factor<=1) or (direction=='at_most' and factor>=1):raise ValueError('Require growth or decay towards the threshold')
    value=initial;previous=None
    for n in range(max_period+1):
        if (value>=threshold if direction=='at_least' else value<=threshold):return dict(period=n,value=value,previous=previous)
        previous=value;value*=factor
    raise ValueError('Bounded checker exhausted; unsupported, not pass')


def whole_people(fixed,per_person,budget):
    fixed,per_person,budget=map(Fraction,(fixed,per_person,budget))
    if min(fixed,budget)<0 or per_person<=0:raise ValueError('Invalid costs')
    return None if fixed>budget else (budget-fixed)//per_person


def sine_properties(amplitude,angular_coefficient):
    a,b=map(Fraction,(amplitude,angular_coefficient))
    if not b:raise ValueError('Nonzero angular coefficient required')
    return dict(amplitude=abs(a),period_pi_multiple=2/abs(b))


def observer_height(distance,degrees,eye_height):
    if distance<=0 or eye_height<0 or not 0<degrees<90:raise ValueError('Invalid right-triangle geometry')
    return distance*math.tan(math.radians(degrees))+eye_height


def linear_equation(a,b,c,d):
    """Solve a*x+b = c*x+d using exact arithmetic; no expression evaluation."""
    a,b,c,d=map(Fraction,(a,b,c,d))
    if a==c:return {'kind':'all_real' if b==d else 'none'}
    return {'kind':'unique','value':(d-b)/(a-c)}


def statistics_pair(values):
    values=list(map(Fraction,values))
    if not values:raise ValueError('Explicit nonempty observations required')
    return {'mean':sum(values)/len(values),'range':max(values)-min(values)}
