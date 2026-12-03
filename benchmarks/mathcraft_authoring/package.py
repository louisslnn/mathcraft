import hashlib
import io
import json
import tarfile
from pathlib import Path
from .protocol import source_files,identity,REPO,ROOT
from benchmarks.mathcraft.common import atomic_json

ARCHIVE='mathcraft-authoring-revision-v1.tar.gz'


def build(output):
    output=Path(output)
    if output.exists():raise ValueError('Use a new package directory')
    frozen=identity();members={'repo/'+str(p.relative_to(REPO)):p.read_bytes() for p in source_files()}
    members['protocol.json']=(json.dumps(frozen,ensure_ascii=False,indent=2)+'\n').encode()
    manifest={'protocol_sha256':hashlib.sha256(members['protocol.json']).hexdigest(),'sha256':{k:hashlib.sha256(v).hexdigest() for k,v in members.items()}}
    members['package-manifest.json']=json.dumps(manifest,indent=2).encode()
    if identity()!=frozen:raise ValueError('Source changed during packaging')
    output.mkdir(parents=True)
    with tarfile.open(output/ARCHIVE,'w:gz') as tar:
        for name,data in sorted(members.items()):
            info=tarfile.TarInfo(name);info.size=len(data);info.mtime=0;info.mode=0o755 if name.endswith('.sh') else 0o644
            tar.addfile(info,io.BytesIO(data))
    sha=hashlib.sha256((output/ARCHIVE).read_bytes()).hexdigest()
    (output/'SHA256SUMS').write_text(f'{sha}  {ARCHIVE}\n')
    (output/'RUN_COMMANDS.md').write_bytes((ROOT/'RUN_COMMANDS.md').read_bytes())
    atomic_json(output/'protocol.json',frozen)
    return {'archive':str(output/ARCHIVE),'sha256':sha,'members':len(members)}


def verify(work):
    work=Path(work).resolve();manifest=json.loads((work/'package-manifest.json').read_text())
    for name,sha in manifest['sha256'].items():
        p=(work/name).resolve()
        if work not in p.parents or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError('Package hash mismatch: '+name)
    protocol=json.loads((work/'protocol.json').read_text())
    if protocol!=identity():raise ValueError('Frozen source/protocol differs from running source')
    return {'verified':len(manifest['sha256'])}
