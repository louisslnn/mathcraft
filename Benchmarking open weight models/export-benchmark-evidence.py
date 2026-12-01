"""Run manually on Narval after jobs finish; collect existing evidence, never inference."""
import argparse
import json
import os
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--model', choices=['qwen-9b', 'qwen-math-7b', 'qwen-27b', 'mistral-24b'], required=True)
args = parser.parse_args()
work = Path(os.environ['SCRATCH']) / 'mathcraft/benchmark-v1'
folder = work / 'results/generation' / args.model
sessions = [json.loads(p.read_text()) for p in sorted((folder / 'sessions').glob('*.json'))]
jobs = sorted({s['environment']['slurm_job_id'] for s in sessions if s['environment'].get('slurm_job_id')})
accounting = subprocess.check_output([
    'sacct', '-j', ','.join(jobs), '--parsable2',
    '--format=JobID,State,ExitCode,Elapsed,AllocTRES,Start,End',
], text=True) if jobs else 'No Slurm job IDs recorded.'
data = {
    'run': json.loads((folder / 'run.json').read_text()),
    'sessions': sessions,
    'records': [json.loads(line) for line in (folder / 'records.jsonl').read_text().splitlines() if line.strip()],
    'slurm': accounting,
}
out = work / (args.model + '-benchmark-evidence.json')
out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
print(out)
