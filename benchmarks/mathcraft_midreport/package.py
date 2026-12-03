from __future__ import annotations
import hashlib
import io
import json
import tarfile
from pathlib import Path
from benchmarks.mathcraft_v3.protocol import source_files, ROOT as V3_ROOT
from .protocol import ROOT, REPO, identity

ARCHIVE='mathcraft-midreport-20261202.tar.gz'


def build(output,node='node',renderer_archive=None):
    output=Path(output)
    if output.exists():raise ValueError('Choose a new transfer directory; preserve previous packages')
    frozen=identity()
    # Reuse the verified historical renderer closure: no network, npm resolution,
    # or changes to the original transfer package. Overlay current frozen code.
    archive=Path(renderer_archive) if renderer_archive else REPO/'Benchmarking open weight models/benchmark-v3-observational/mathcraft-benchmark-v3-observational.tar.gz'
    if not archive.is_file():raise ValueError('Verified renderer archive required; supply --renderer-archive')
    members={}
    with tarfile.open(archive) as tar:
        package=json.load(tar.extractfile('package-manifest.json'))
        entries={m.name:m for m in tar.getmembers() if m.isfile()}
        for name,sha in package['sha256'].items():
            if name not in entries:raise ValueError('Missing archived member: '+name)
            data=tar.extractfile(entries[name]).read()
            if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('Archived member hash mismatch: '+name)
            if name.startswith('repo/frontend/node_modules/') or name=='renderer-dependencies.json':members[name]=data
        if tar.extractfile('repo/frontend/package.json').read()!=(REPO/'frontend/package.json').read_bytes():
            raise ValueError('Archived renderer frontend manifest differs from current source')
    if not any(n.startswith('repo/frontend/node_modules/') for n in members):raise ValueError('Archive has no renderer dependencies')
    files=source_files()+list((V3_ROOT/'tests').glob('*.py'))+[REPO/'benchmarks/__init__.py',V3_ROOT/'README.md',REPO/'frontend/package.json']
    for p in files:members['repo/'+str(p.relative_to(REPO))]=p.read_bytes()
    for p in ROOT.rglob('*'):
        if p.is_file() and p.suffix in ('.py','.sh','.md') and '__pycache__' not in p.parts:
            members['repo/'+str(p.relative_to(REPO))]=p.read_bytes()
    sources={
        'qwen-9b-a.json':REPO/'Benchmarking open weight models/benchmark-v3-observational/evidence/qwen-9b-a-observational-evidence.json',
        'qwen-27b-a.json':REPO/'Benchmarking open weight models/benchmark-v3-observational/evidence/qwen-27b-a-observational-evidence.json',
        'mistral-24b-v2.json':REPO/'evidence/v2/mistral-24b-benchmark-v2-evidence.json'}
    from benchmarks.mathcraft_v3.evaluation import load_evidence
    from .data import v2_evidence
    for name,path in sources.items():
        (v2_evidence if name.startswith('mistral') else load_evidence)(path)
        members['evidence/'+name]=path.read_bytes()
    if identity()!=frozen:raise ValueError('Source changed during packaging')
    members['pilot-protocol.json']=json.dumps(frozen,indent=2).encode()
    members['package-manifest.json']=json.dumps(dict(protocol=frozen,sha256={k:hashlib.sha256(v).hexdigest() for k,v in members.items()}),indent=2).encode()
    output.mkdir(parents=True)
    path=output/ARCHIVE
    with tarfile.open(path,'w:gz') as tar:
        for name,data in sorted(members.items()):
            info=tarfile.TarInfo(name);info.size=len(data);info.mtime=0;info.mode=0o755 if name.endswith('.sh') else 0o644
            tar.addfile(info,io.BytesIO(data))
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    (output/'SHA256SUMS').write_text(f'{sha}  {ARCHIVE}\n')
    (output/'RUN_COMMANDS.md').write_bytes((ROOT/'RUN_COMMANDS.md').read_bytes())
    return dict(archive=str(path),sha256=sha,files=len(members),bytes=path.stat().st_size,protocol=frozen)


def verify(work):
    work=Path(work).resolve(); manifest=json.loads((work/'package-manifest.json').read_text())
    if manifest['protocol']!=identity():raise ValueError('Packaged protocol differs from imported source')
    for name,sha in manifest['sha256'].items():
        p=(work/name).resolve()
        if work not in p.parents or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:
            raise ValueError('Package member mismatch: '+name)
    return dict(status='verified',files=len(manifest['sha256']))
