from __future__ import annotations
import json
import subprocess
from .protocol import ROOT

class Renderer:
    def __init__(self,node='node'):
        self.process=subprocess.Popen([node,str(ROOT/'render-worker.mjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                      text=True,bufsize=1)
        line=self.process.stdout.readline()
        if not line:
            self.close();raise RuntimeError('Frontend renderer unavailable; install app dependencies before a timed run')
        self.details=json.loads(line)
        if self.details.get('ready') is not True:raise RuntimeError('Renderer handshake failed')
    def render(self,assessment):
        check=assessment['checks']
        self.process.stdin.write(json.dumps({'question':None if assessment['assembly_errors'] else check['question'],'latex':check['latex']},ensure_ascii=False)+'\n')
        self.process.stdin.flush();line=self.process.stdout.readline()
        if not line:raise RuntimeError('Frontend renderer failed during validation')
        return json.loads(line)
    def close(self):
        if getattr(self,'process',None):
            if self.process.stdin:self.process.stdin.close()
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
            if self.process.stdout:self.process.stdout.close()
