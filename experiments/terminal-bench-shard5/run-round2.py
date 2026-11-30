#!/usr/bin/env python3
import concurrent.futures, json, os, pathlib, subprocess, urllib.request, hashlib, time
H=pathlib.Path(__file__).resolve().parent
REV='3e235dff6880252a587fa479c09bcb1e16edf2eb'
NAMES=os.environ.get('TASKS', 'reshard-c4-data rstan-to-pystan sam-cell-seg sanitize-git-repo schemelike-metacircular-eval sparql-university sqlite-with-gcov torch-pipeline-parallelism torch-tensor-parallelism train-fasttext tune-mjcf video-processing vulnerable-secret winning-avg-corewars').split()
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
def network_failure(log):
 return any(x in log.read_text(errors='replace').lower() for x in ('temporary failure','connection reset','connection timed out','failed to fetch','network is unreachable','failed to resolve','name or service not known'))
def run(args,log,timeout=600):
 timeout=max(1, min(timeout, int(deadline-time.monotonic())))
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+f'\nTIMEOUT {timeout}s\n'.encode()); return 124
results={}
for n in NAMES:
 df=subprocess.run(['docker','system','df','--format','{{.Type}} {{.Size}}'],capture_output=True,text=True)
 print('DISK', df.stdout.splitlines()[0] if df.returncode==0 and df.stdout else 'unavailable: '+df.stderr.strip(), flush=True)
 deadline=time.monotonic()+2400
 d=H/'upstream/tasks'/n; out=H/'results'/n; out.mkdir(parents=True,exist_ok=True); tag='terminal-bench-shard5-'+n; result={}; results[n]=result
 if not (d/'environment/Dockerfile').exists(): result['error']='source download incomplete'; continue
 rc=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',timeout=900)
 if rc not in (0,124) and any(x in (out/'build.log').read_text(errors='replace').lower() for x in ('temporary failure','connection reset','connection timed out','failed to fetch','network is unreachable','failed to resolve')):
  (out/'build-first.log').write_bytes((out/'build.log').read_bytes())
  rc=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',timeout=900)
 result['build_rc']=rc
 if not rc:
  for case in ['nop','oracle']:
   if case=='early-exit' and not (result.get('nop',{}).get('reward')=='0' and result.get('oracle',{}).get('reward')=='1'): continue
   cid=''
   try:
    cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard5.round2=1','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,stderr=subprocess.STDOUT,timeout=30).strip()
    subprocess.run(['docker','start',cid],stdout=subprocess.DEVNULL,check=True,timeout=30)
    subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(d/'solution/solve.sh'),cid+':/solve.sh'],check=True,timeout=30)
    item={}; result[case]=item
    if case=='oracle':
     item['solve_rc']=run(['docker','exec',cid,'bash','/solve.sh'],out/'oracle-solve.log')
     if item['solve_rc'] not in (0,124) and network_failure(out/'oracle-solve.log'):
      (out/'oracle-solve-first.log').write_bytes((out/'oracle-solve.log').read_bytes())
      item['solve_rc']=run(['docker','exec',cid,'bash','/solve.sh'],out/'oracle-solve.log')
     if item['solve_rc']==124: item['skip']='solve timeout'; break
    if case=='early-exit': subprocess.run(['docker','exec',cid,'bash','-c','exit 0'],check=True,timeout=30)
    item['verifier_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-verifier.log'))
    if item['verifier_rc'] not in (0,124) and network_failure(out/(case+'-verifier.log')):
     (out/(case+'-verifier-first.log')).write_bytes((out/(case+'-verifier.log')).read_bytes())
     item['verifier_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-verifier.log'))
    if item['verifier_rc']==124: item['skip']='verifier timeout'; break
    reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip(); item['reward']=reward or None
   except Exception as e: result[case]={'error':repr(e)}
   finally:
    if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  subprocess.run(['docker','image','rm',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n'); (H/'results/summary.json').write_text(json.dumps(results,indent=2)+'\n'); print('RESULT',n,json.dumps(result),flush=True)
