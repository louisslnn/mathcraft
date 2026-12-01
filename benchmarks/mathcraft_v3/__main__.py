from __future__ import annotations
import argparse
import json
from pathlib import Path
from benchmarks.mathcraft.common import atomic_json
from .protocol import BASES, MODELS, STAGES, manifest


def main():
    parser=argparse.ArgumentParser(description='MathCraft v3 controlled experiments; no automatic cluster connection or production deployment')
    subs=parser.add_subparsers(dest='command',required=True)
    for command in ('preview','run','submit'):
        p=subs.add_parser(command);p.add_argument('--stage',choices=STAGES,required=True);p.add_argument('--model',choices=MODELS,required=True)
        p.add_argument('--confirmation',action='store_true');p.add_argument('--concurrency',type=int,default=1)
        if command=='preview':p.add_argument('--output',type=Path,required=True)
        elif command=='submit':p.add_argument('--work',type=Path,required=True)
        else:
            p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
            p.add_argument('--environment-lock',type=Path,required=True);p.add_argument('--node',default='node')
            p.add_argument('--server-url');p.add_argument('--compatibility-proof',type=Path)
    p=subs.add_parser('baseline');p.add_argument('--evidence',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--node',default='node')
    p=subs.add_parser('export');p.add_argument('--run',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=subs.add_parser('review');p.add_argument('--evidence',type=Path,nargs='+',required=True);p.add_argument('--output',type=Path,required=True)
    p=subs.add_parser('report');p.add_argument('--evidence',type=Path,nargs='*',default=[]);p.add_argument('--reviews',type=Path)
    p.add_argument('--baseline',type=Path);p.add_argument('--output',type=Path,required=True)
    p=subs.add_parser('probe');p.add_argument('--cache',type=Path,required=True);p.add_argument('--model',choices=MODELS,required=True);p.add_argument('--server-url',required=True)
    p.add_argument('--description',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=subs.add_parser('bank');p.add_argument('--evidence',type=Path,nargs='+',required=True);p.add_argument('--reviews',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--node',default='node');p.add_argument('--samples',type=int,default=100)
    p=subs.add_parser('package');p.add_argument('--output',type=Path,required=True);p.add_argument('--node',default='node')
    args=parser.parse_args()
    try:
        if args.command=='preview':
            meta=manifest(args.stage,args.model,BASES if args.confirmation else (551,),args.concurrency);atomic_json(args.output,meta)
            result={'file':str(args.output),'stage':args.stage,'model':args.model,'requests':len(meta['requests']),'source_sha256':meta['source_sha256']}
        elif args.command=='run':
            from .runner import run
            result=run(args.stage,args.model,args.cache,args.output,args.environment_lock,BASES if args.confirmation else (551,),args.concurrency,args.node,args.server_url,args.compatibility_proof)
        elif args.command=='submit':
            from .operations import submit
            result=submit(args.work,args.stage,args.model,BASES if args.confirmation else (551,),args.concurrency)
        elif args.command=='export':
            from .runner import export
            result=export(args.run,args.output)
        elif args.command=='probe':
            from .compatibility import probe
            result=probe(args.model,args.server_url,args.description,args.output,args.cache)
        elif args.command=='bank':
            from .bank import build
            result=build(args.evidence,args.reviews,args.output,args.node,args.samples)
        elif args.command=='package':
            from .package import build
            result=build(args.output,args.node)
        else:
            from . import evaluation
            if args.command=='baseline':result=evaluation.baseline(args.evidence,args.output,args.node)
            elif args.command=='review':result=evaluation.prepare_reviews(args.evidence,args.output)
            else:result=evaluation.summarize(args.evidence,args.output,args.reviews,args.baseline)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as e:parser.exit(1,f'{type(e).__name__}: {e}\n')

if __name__=='__main__':main()
