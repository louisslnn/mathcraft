import argparse
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description='Bounded mid-report pilot; manual Narval operations')
    sub=p.add_subparsers(dest='command',required=True)
    for command in ('preflight','submit-generation','collect','prepare-work','submit-judge'):
        s=sub.add_parser(command);s.add_argument('--work',type=Path,required=True)
        if command in ('preflight','submit-generation','prepare-work'):s.add_argument('--node',default='node')
    s=sub.add_parser('prepare');s.add_argument('--evidence',type=Path,nargs='+',required=True);s.add_argument('--output',type=Path,required=True);s.add_argument('--node',default='node')
    s=sub.add_parser('judge');s.add_argument('--audit',type=Path,required=True);s.add_argument('--cache',type=Path,required=True);s.add_argument('--output',type=Path,required=True);s.add_argument('--environment-lock',type=Path,required=True)
    s=sub.add_parser('report');s.add_argument('--audit',type=Path,required=True);s.add_argument('--judge',type=Path,required=True);s.add_argument('--output',type=Path,required=True)
    s=sub.add_parser('package');s.add_argument('--output',type=Path,required=True);s.add_argument('--node',default='node');s.add_argument('--renderer-archive',type=Path)
    s=sub.add_parser('verify-package');s.add_argument('--work',type=Path,required=True)
    args=p.parse_args()
    try:
        if args.command in ('preflight','submit-generation','collect','prepare-work','submit-judge'):
            from . import operations
            fn=getattr(operations,args.command.replace('-','_'))
            result=fn(args.work,**({'node':args.node} if hasattr(args,'node') else {}))
        elif args.command=='prepare':
            from .data import prepare
            result=prepare(args.evidence,args.output,args.node)
        elif args.command=='judge':
            from .judge import run
            result=run(args.audit,args.cache,args.output,args.environment_lock)
        elif args.command=='report':
            from .analysis import summarize
            result=summarize(args.audit,args.judge,args.output)
        elif args.command=='package':
            from .package import build
            result=build(args.output,args.node,args.renderer_archive)
        else:
            from .package import verify
            result=verify(args.work)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as e:
        p.exit(1,f'{type(e).__name__}: {e}\n')

if __name__=='__main__': main()
