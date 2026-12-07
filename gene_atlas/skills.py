import asyncio
import json
import os
import sys
from pathlib import Path
import yaml
from .settings import ROOT

class Skills:
    def __init__(self):self.root=ROOT/'skills'
    def scan(self):return [p.name for p in sorted(self.root.iterdir()) if p.is_dir() and (p/'SKILL.md').is_file()]
    def read(self,name):
        if name not in self.scan():raise ValueError('Unknown skill')
        text=(self.root/name/'SKILL.md').read_text();meta=yaml.safe_load(text.split('---',2)[1])
        return {**meta,'body':text.split('---',2)[2],'scripts':[p.name for p in (self.root/name/'scripts').glob('*.py')]}
    def catalog(self):return [{k:v for k,v in self.read(n).items() if k in ('name','description','scripts')} for n in self.scan()]
    async def run(self,name,script,data):
        info=self.read(name)
        if script not in info['scripts']:raise ValueError('Script not allowed')
        skill_root=(self.root/name).resolve()
        root=(skill_root/'scripts').resolve();target=(root/script).resolve()
        if skill_root.parent!=self.root.resolve() or root!=skill_root/'scripts':raise ValueError('Directory escape')
        if target.parent!=root or (root/script).is_symlink():raise ValueError('Path escape')
        # Only reviewed, immutable project scripts; no shell and no secret env.
        proc=await asyncio.create_subprocess_exec(sys.executable,'-I',str(target),stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,env={'PATH':os.defpath},cwd=root)
        try:
            out,_=await asyncio.wait_for(proc.communicate(json.dumps(data).encode()),5)
        except BaseException:
            proc.kill();await proc.wait();raise
        if proc.returncode or len(out)>100_000:raise ValueError('Script failed or output too large')
        return json.loads(out)
