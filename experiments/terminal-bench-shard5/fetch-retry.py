#!/usr/bin/env python3
import concurrent.futures, json, os, pathlib, subprocess, urllib.request, hashlib, time
H=pathlib.Path(__file__).resolve().parent
REV='3e235dff6880252a587fa479c09bcb1e16edf2eb'
NAMES='reshard-c4-data rstan-to-pystan sam-cell-seg sanitize-git-repo schemelike-metacircular-eval sparql-university sqlite-with-gcov torch-pipeline-parallelism torch-tensor-parallelism train-fasttext tune-mjcf video-processing vulnerable-secret winning-avg-corewars'.split()
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
def fetch(name):
 base='https://huggingface.co/datasets/harborframework/terminal-bench-2.1/resolve/'+REV+'/'
 api='https://huggingface.co/api/datasets/harborframework/terminal-bench-2.1/tree/'+REV+'/tasks/'+name+'?recursive=true&expand=false&limit=1000'
 entries=json.load(urllib.request.urlopen(api,timeout=60))
 for e in entries:
  if e['type']!='file': continue
  if e['size']>10_000_000_000: raise RuntimeError('source file exceeds 10 GB: '+e['path'])
  path=H/'upstream'/e['path']; path.parent.mkdir(parents=True,exist_ok=True)
  if not path.exists() or path.stat().st_size != e["size"]:
   with urllib.request.urlopen(base+e['path']+'?download=true',timeout=180) as s, open(path,'wb') as f:
    while b:=s.read(1048576): f.write(b)
 return name

for n in ["schemelike-metacircular-eval","winning-avg-corewars"]:
 try: print(fetch(n),flush=True)
 except Exception as e: print(n,repr(e),flush=True)
