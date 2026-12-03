import argparse
import json
from .protocol import MODELS,identity


def main():
    p=argparse.ArgumentParser(description='Authoring/revision pilot: no cluster connection or inference unless run inside Slurm')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('preview')
    for name in ('run','worker'):
        q=sub.add_parser(name)
        for key in ('model','cache','output','environment-lock'):q.add_argument('--'+key,required=True,**({'choices':list(MODELS)} if key=='model' else {}))
    q=sub.add_parser('export');q.add_argument('--run',required=True);q.add_argument('--output',required=True)
    q=sub.add_parser('prepare-review');q.add_argument('--evidence',nargs=3,required=True);q.add_argument('--output',required=True)
    q=sub.add_parser('unlock-full');q.add_argument('--audit',required=True);q.add_argument('--solutions',required=True)
    q=sub.add_parser('report');q.add_argument('--audit',required=True);q.add_argument('--assessments',required=True);q.add_argument('--output',required=True);q.add_argument('--control-assessments')
    for name in ('package','controls'):
        sub.add_parser(name).add_argument('--output',required=True)
    sub.add_parser('verify-package').add_argument('--work',required=True)
    a=p.parse_args()
    if a.command=='preview':result=identity()
    elif a.command in ('run','worker'):
        from .runner import supervise,worker
        result=(supervise if a.command=='run' else worker)(a.model,a.cache,a.output,a.environment_lock)
    elif a.command=='export':
        from .runner import export
        result=export(a.run,a.output)
    elif a.command=='prepare-review':
        from .review import prepare
        result=prepare(a.evidence,a.output)
    elif a.command=='unlock-full':
        from .review import unlock
        result=unlock(a.audit,a.solutions)
    elif a.command=='report':
        from .analysis import report
        from .controls import evaluate
        controls=evaluate(a.control_assessments) if a.control_assessments else None
        result=report(a.audit,a.assessments,a.output)
        from pathlib import Path
        from benchmarks.mathcraft.common import atomic_json
        result['evaluator_controls']=controls if controls is not None else 'not assessed; evaluator validity remains unestablished'
        atomic_json(Path(a.output)/'comparison.json',result)
    elif a.command=='controls':
        from .controls import prepare
        result=prepare(a.output)
    elif a.command=='package':
        from .package import build
        result=build(a.output)
    elif a.command=='verify-package':
        from .package import verify
        result=verify(a.work)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
