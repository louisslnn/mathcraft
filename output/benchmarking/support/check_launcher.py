"""Offline launcher checks with fake Slurm and downloads; never connect to Narval."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
REPO = ROOT
sys.path.insert(0, str(REPO))
from benchmarks.mathcraft.common import digest, models, protocol, source_fingerprint
from benchmarks.mathcraft.suite import load_items

# Temporary synthetic metadata exercises control flow, never reportable predictions.
reference = dict(model=models()['qwen-9b'], protocol=protocol(), source_sha256=source_fingerprint(),
                 items_sha256=digest(load_items('generation')), software={'fixture': True},
                 selection='generation', scored=True)
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    work = base / 'mathcraft/benchmark-v1'
    work.mkdir(parents=True)
    (work / 'repo').symlink_to(REPO, target_is_directory=True)
    boot = work / 'bootstrap/bin'
    boot.mkdir(parents=True)
    (boot / 'activate').write_text('true\n')
    qwen = work / 'results/generation/qwen-9b'
    qwen.mkdir(parents=True)
    (qwen / 'run.json').write_text(json.dumps(reference))
    (work / 'environment.narval.json').write_text(json.dumps(reference['software']))
    proof = json.loads((REPO / 'benchmarks/mathcraft/cache/tokenization.json').read_text())
    proof['source_sha256'] = source_fingerprint()
    (work / 'tokenization.json').write_text(json.dumps(proof))
    (work / 'models').mkdir()
    for key in models():
        (work / 'models' / key).symlink_to(REPO / 'benchmarks/mathcraft/cache/tokenizers' / key, target_is_directory=True)
    commands = base / 'bin'
    commands.mkdir()
    stubs = {
        'module': '#!/bin/bash\nexit 0\n',
        'squeue': '#!/bin/bash\nif [[ "${SIMULATE_RUNNING:-0}" == 1 ]]; then echo "999 RUNNING"; fi\n',
        'hf': '#!/bin/bash\nprintf "HF %s\\n" "$*" >> "$TRACE"\n',
        'sbatch': '#!/bin/bash\nprintf "SBATCH %s\\n" "$*" >> "$TRACE"\necho 999\n',
        'python': '#!/bin/bash\nif [[ "$*" == *"-m benchmarks.mathcraft stage"* ]]; then printf "STAGE %s\\n" "$*" >> "$TRACE"; else exec "$REAL_PYTHON" "$@"; fi\n',
    }
    for name, source in stubs.items():
        path = commands / name
        path.write_text(source)
        path.chmod(0o755)
    trace = base / 'trace'
    env = dict(os.environ, SCRATCH=str(base), PATH=str(commands) + os.pathsep + os.environ['PATH'],
               TRACE=str(trace), REAL_PYTHON=sys.executable, PYTHONPATH=str(REPO), USER='fixture')
    helper = ROOT / 'output/benchmarking/launch-remaining-models.sh'
    result = subprocess.run(['/bin/bash', str(helper)], env=env, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    lines = trace.read_text().splitlines()
    assert sum(line.startswith('HF ') for line in lines) == 3
    submissions = [line for line in lines if line.startswith('SBATCH ')]
    assert len(submissions) == 3
    assert sum('--gpus-per-node=a100:1' in line for line in submissions) == 1
    assert sum('--gpus-per-node=a100:2' in line for line in submissions) == 2
    assert all('--max-workers 1' in line for line in lines if line.startswith('HF '))
    assert all('consolidated.safetensors' not in line for line in lines if line.startswith('HF '))
    batch = (work / 'remaining-generation.sbatch').read_text()
    assert '--suite generation' in batch and 'pip install' not in batch and ' validate' not in batch
    assert subprocess.run(['/bin/bash', '-n', str(work / 'remaining-generation.sbatch')]).returncode == 0
    trace.unlink()
    result = subprocess.run(['/bin/bash', str(helper)], env=dict(env, SIMULATE_RUNNING='1'), text=True, capture_output=True, timeout=60)
    assert result.returncode == 0 and not trace.exists(), result.stderr
    proof['source_sha256'] = 'wrong-source'
    (work / 'tokenization.json').write_text(json.dumps(proof))
    result = subprocess.run(['/bin/bash', str(helper)], env=env, text=True, capture_output=True, timeout=60)
    assert result.returncode != 0 and not trace.exists()
print('Launcher checks passed: three correct allocations, indexed-only bounded downloads, running-job skip, stale-proof rejection.')
