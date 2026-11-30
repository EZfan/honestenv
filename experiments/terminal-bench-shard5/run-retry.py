#!/usr/bin/env python3
import concurrent.futures, json, os, pathlib, subprocess, urllib.request, hashlib, time
H=pathlib.Path(__file__).resolve().parent
REV='3e235dff6880252a587fa479c09bcb1e16edf2eb'
NAMES=["vulnerable-secret","winning-avg-corewars"]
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
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
 fs={pool.submit(fetch,n):n for n in NAMES}
 for f in concurrent.futures.as_completed(fs):
  try: print('FETCH',f.result(),flush=True)
  except Exception as e: print('FETCH ERROR',fs[f],repr(e),flush=True)
def run(args,log,timeout=180):
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+b'\nTIMEOUT 180s\n'); return 124
results={}
for n in NAMES:
 d=H/'upstream/tasks'/n; out=H/'results'/n; out.mkdir(parents=True,exist_ok=True); tag='terminal-bench-shard5-'+n; result={}; results[n]=result
 if not (d/'environment/Dockerfile').exists(): result['error']='source download incomplete'; continue
 rc=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log'); result['build_rc']=rc
 if not rc:
  for case in ['nop','oracle','early-exit']:
   if case=='early-exit' and not (result.get('nop',{}).get('reward')=='0' and result.get('oracle',{}).get('reward')=='1'): continue
   cid=''
   try:
    cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,stderr=subprocess.STDOUT,timeout=30).strip()
    subprocess.run(['docker','start',cid],stdout=subprocess.DEVNULL,check=True,timeout=30)
    subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(d/'solution/solve.sh'),cid+':/solve.sh'],check=True,timeout=30)
    item={}; result[case]=item
    if case=='oracle':
     item['solve_rc']=run(['docker','exec',cid,'bash','/solve.sh'],out/'oracle-solve.log')
     if item['solve_rc']==124: item['skip']='solve timeout'; continue
    if case=='early-exit': subprocess.run(['docker','exec',cid,'bash','-c','exit 0'],check=True,timeout=30)
    item['verifier_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-verifier.log'))
    if item['verifier_rc']==124: item['skip']='verifier timeout'; break
    reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip(); item['reward']=reward or None
   except Exception as e: result[case]={'error':repr(e)}
   finally:
    if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  subprocess.run(['docker','image','rm',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n'); (H/'results/summary.json').write_text(json.dumps(results,indent=2)+'\n'); print('RESULT',n,json.dumps(result),flush=True)
