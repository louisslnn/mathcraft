"""Strict deterministic adapter. Never repairs JSON, mathematics, or missing content."""
from __future__ import annotations
import ast
import json
import re
import textwrap
from fractions import Fraction
from benchmarks.mathcraft.scoring import unique_object
from benchmarks.mathcraft_v2.protocol import FIELDS
from benchmarks.mathcraft_v2.scoring import assess, math_spans
from .protocol import CONTENT


def parse(text):
    return json.loads(text, object_pairs_hook=unique_object,
                      parse_constant=lambda s: (_ for _ in ()).throw(ValueError('Non-finite number: '+s)))


def strip_outer_fence(text):
    # Exactly one complete, outer fence; no searching for a parseable substring.
    match = re.fullmatch(r'\s*```(?:json)?[ \t]*\r?\n(.*?)\r?\n```\s*', text, re.S)
    return (match.group(1), True) if match and '```' not in match.group(1) else (text, False)


def assemble(text, item):
    q = parse(text)
    mc = item['brief']['format'] == 'Multiple Choice'
    required = set(CONTENT) | ({'options', 'correct_option_index'} if mc else set())
    if not isinstance(q, dict) or set(q) != required:
        raise ValueError('Content keys must match the requested content schema exactly')
    if any(not isinstance(q[k], str) or not q[k].strip() for k in CONTENT):
        raise ValueError('Content fields must be nonempty strings')
    if re.search(r'(?m)^\s*(?:[-*]\s*)?[A-D][).]\s', q['prompt']):
        raise ValueError('Option labels belong to application code, not prompt content')
    result = {k: q[k] for k in CONTENT}
    if mc:
        opts = q['options']; index = q['correct_option_index']
        if (not isinstance(opts,list) or len(opts) != 4 or
            any(not isinstance(x,str) or not x.strip() for x in opts) or
            len({x.strip() for x in opts}) != 4 or type(index) is not int or not 0 <= index < 4):
            raise ValueError('Need four distinct nonempty options and an index from 0 to 3')
        if any(re.match(r'^\s*(?:[-*]\s*)?[A-D][).]\s', x) for x in opts) or re.match(r'^\s*[A-D][).]\s', q['answer']):
            raise ValueError('Do not generate option labels or answer letters')
        # Check only independently interpretable scalar choices. Unknown prose is reviewed.
        numeric = [scalar(x) for x in opts]
        known=[x for x in numeric if x is not None]
        if len(set(known)) != len(known):
            raise ValueError('Mathematically equivalent scalar options')
        value=scalar(q['answer'])
        if value is not None and numeric[index] is not None and value != numeric[index]:
            raise ValueError('Answer disagrees with selected scalar option')
        def option(i,x):
            label=f'- {chr(65+i)})'
            return label+'\n\n'+textwrap.indent(x,'  ') if '$$' in x else label+' '+x
        result['prompt'] += '\n\n' + '\n\n'.join(option(i,x) for i,x in enumerate(opts))
        result['answer'] = chr(65+index) + (')\n\n' if '$$' in q['answer'] else ') ') + q['answer']
    b = item['brief']
    result.update(format=b['format'], topic=b['topic'], subtopic=b['subtopic'],
                  prepLevel=b['level'], difficulty=b['difficulty'], verification_expression=None)
    assert tuple(result) == FIELDS
    return {'questions': [result]}


def scalar(text):
    s = text.strip().strip('$').strip()
    if re.fullmatch(r'[+-]?\d+(?:\.\d+)?(?:/\d+)?',s):
        try: return Fraction(s)
        except (ValueError,ZeroDivisionError): return None
    match = re.fullmatch(r'\\frac\{([+-]?\d+)\}\{(\d+)\}',s)
    if match and int(match[2]): return Fraction(int(match[1]),int(match[2]))
    return None


def _linear(text):
    """Parse a restricted arithmetic AST, without eval/sympify/parse_expr."""
    if len(text)>200: raise ValueError('Expression too long')
    text = text.replace('−','-').replace('^','**').replace('\\times','*').replace('\\cdot','*')
    text = re.sub(r'(\d|\))\s*(?=x|\()',r'\1*',text)
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float) and abs(n.value)<=10**9:
            return Fraction(0),Fraction(str(n.value))
        if isinstance(n,ast.Name) and n.id=='x': return Fraction(1),Fraction(0)
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            a,b=walk(n.operand);return (a,b) if isinstance(n.op,ast.UAdd) else (-a,-b)
        if isinstance(n,ast.BinOp):
            a,b=walk(n.left);c,d=walk(n.right)
            if isinstance(n.op,ast.Add):return a+c,b+d
            if isinstance(n.op,ast.Sub):return a-c,b-d
            if isinstance(n.op,ast.Mult) and not a*c:return a*d+b*c,b*d
            if isinstance(n.op,ast.Div) and not c and d:return a/d,b/d
        raise ValueError('Unsupported arithmetic')
    return walk(ast.parse(text.strip(),mode='eval').body)


def independent_math(question):
    if not question:return {'status':'unsupported','reason':'No parsed question'}
    spans,_=math_spans(question['prompt'])
    equations=[s['latex'] for s in spans if s['latex'].count('=')==1 and 'x' in s['latex'] and not re.search(r'[<>]|\\(?:le|ge)',s['latex'])]
    if len(equations)!=1:
        return {'status':'unsupported','reason':'Independent checker supports one explicit linear equation in x only'}
    try:
        left,right=equations[0].split('=');a,b=_linear(left);c,d=_linear(right)
        if a==c:raise ValueError('Nonunique or inconsistent equation')
        expected=(d-b)/(a-c)
        answer=question['answer'].strip().strip('$').strip()
        answer=re.sub(r'^x\s*=\s*','',answer)
        actual=scalar(answer)
        if actual is None:raise ValueError('Answer is not a supported scalar')
        return {'status':'target_verified' if actual==expected else 'target_failed',
                'expected':str(expected),'actual':str(actual),'scope':'Linear equation answer only; not a full-content verdict'}
    except (ValueError,SyntaxError,ZeroDivisionError,RecursionError):
        return {'status':'unsupported','reason':'Equation or answer outside safe independent linear checker'}


def evaluate(row, content_only=False, adapted=False):
    text=row.get('response',''); changed=False; assembled=None; errors=[]
    if adapted:text,changed=strip_outer_fence(text)
    try:
        if content_only:
            assembled=assemble(text,row['item']);text=json.dumps(assembled,ensure_ascii=False)
    except (ValueError,TypeError,KeyError) as e:errors.append(str(e))
    check=assess({**row,'response':text})
    if content_only and assembled is not None and not errors and row['item']['brief']['format']=='Multiple Choice':
        # The v2 regex compares only the first physical line after each label and
        # incorrectly treats four multiline display blocks as duplicate options.
        # Assembly above checks the structured option array before formatting.
        option_errors={'expected_four_vertical_options_A_to_D','duplicate_or_missing_options','missing_multiple_choice_answer_key'}
        check['legacy_option_diagnostics']=[e for e in check['contract_errors'] if e in option_errors]
        check['contract_errors']=[e for e in check['contract_errors'] if e not in option_errors]
        check['contract_pass']=not check['contract_errors']
        check['structured_options_validated']=True
    question=check['question'] if not errors else None
    return {'adapted':changed,'assembly_errors':errors,'assembled':assembled,
            'checks':check,'mathematics':independent_math(question),
            'technical_pass':not errors and all(check[k] for k in ('contract_pass','latex_syntax_pass','complete_response'))}
