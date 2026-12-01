from __future__ import annotations
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path
from .protocol import REPO,ROOT,ARCHIVE,fingerprint,source_files


def build(output,node='node'):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    frozen_source=fingerprint()
    dependencies=json.loads(subprocess.check_output([node,str(ROOT/'collect-deps.mjs')],text=True))
    files=source_files()+list((ROOT/'tests').glob('*.py'))+[REPO/'benchmarks/__init__.py',ROOT/'README.md']
    members={'repo/'+str(p.relative_to(REPO)):p.read_bytes() for p in files}
    members['repo/frontend/package.json']=(REPO/'frontend/package.json').read_bytes()
    for dep in dependencies:
        for p in Path(dep['directory']).rglob('*'):
            if p.is_file() and (p.suffix in ('.js','.mjs','.cjs','.json') or p.name.lower().startswith(('license','licence'))):
                rel=p.relative_to(dep['directory'])
                if 'node_modules' in rel.parts:continue
                members['repo/frontend/node_modules/'+dep['relative']+'/'+str(rel)]=p.read_bytes()
    members['renderer-dependencies.json']=json.dumps(dependencies,indent=2).encode()
    if fingerprint()!=frozen_source:
        raise ValueError('Source changed during packaging; rerun after editing is complete')
    members['package-manifest.json']=json.dumps({'source_sha256':frozen_source,
        'sha256':{name:hashlib.sha256(data).hexdigest() for name,data in members.items()}},indent=2).encode()
    archive=output/ARCHIVE
    temporary=output/(ARCHIVE+'.building')
    with tarfile.open(temporary,'w:gz') as tar:
        for name,data in sorted(members.items()):
            info=tarfile.TarInfo(name);info.size=len(data);info.mtime=0;info.mode=0o755 if name.endswith('.sh') else 0o644
            tar.addfile(info,io.BytesIO(data))
    temporary.replace(archive)
    sha=hashlib.sha256(archive.read_bytes()).hexdigest()
    (output/'SHA256SUMS').write_text(f'{sha}  {archive.name}\n')
    (output/'README.md').write_bytes((ROOT/'README.md').read_bytes())
    return {'archive':str(archive),'bytes':archive.stat().st_size,'sha256':sha,'source_sha256':fingerprint(),
            'renderer_packages':len(dependencies),'included':'v1/v2 inherited runtime, v3 code/tests, renderer-only JS dependencies; no weights, inference environments or results'}
