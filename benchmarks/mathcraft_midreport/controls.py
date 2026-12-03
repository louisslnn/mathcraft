"""Authored controls, not generated audit observations or curriculum evidence."""
from copy import deepcopy
from .protocol import DIMENSIONS


def controls():
    result = []
    for language in ('en', 'fr'):
        french = language == 'fr'
        base = dict(prompt='Résous $2(x+1)=8$.' if french else 'Solve $2(x+1)=8$.',
                    answer='$x=3$', solution='$2x+2=8$, $2x=6$, $x=3$.',
                    hint='Développe le membre de gauche.' if french else 'Expand the left side.',
                    teacherTip='Vérifier par substitution.' if french else 'Check by substitution.')
        for kind in ('correct', 'wrong_answer', 'invalid_reasoning', 'duplicate_options'):
            q = deepcopy(base)
            expected = {k:'pass' for k in DIMENSIONS}
            expected['multiple_choice'] = 'not_applicable'
            fmt = 'Short Answer'
            if kind == 'wrong_answer':
                q['answer'] = '$x=4$'; expected['answer'] = expected['solution'] = 'fail'
            elif kind == 'invalid_reasoning':
                q['solution'] = '$2x+2=8$, $2x=5$, $x=3$.'; expected['solution'] = 'fail'
            elif kind == 'duplicate_options':
                fmt = 'Multiple Choice'
                q['prompt'] += '\nA) $3$\nB) $6/2$\nC) $4$\nD) $5$'
                q['answer'] = 'A) $3$'; expected['multiple_choice'] = 'fail'
                expected['brief_compliance'] = 'fail'
            requirement = ('Résous une équation linéaire; présente des étapes valides.' if french else
                           'Solve a linear equation and show valid steps.')
            if fmt == 'Multiple Choice':
                requirement += (' Propose quatre choix distincts dont un seul correct.' if french else
                                ' Provide four distinct choices with exactly one correct.')
            result.append(dict(control_id=f'{kind}.{language}', language=language, format=fmt,
                               requirements=requirement, question=q, expected=expected))
    return result
