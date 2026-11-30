#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import json, os, pathlib, subprocess, sys, time
H=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
names=sys.argv[1:] or ['sqlite-with-gcov','vulnerable-secret','sparql-university','video-processing']
def network_failure(log):
 return any(s in log.read_text(errors='replace').lower() for s in ('temporary failure', 'connection reset', 'connection timed out', 'failed to fetch', 'network is unreachable', 'failed to resolve', 'name or service not known'))
def run(args, log, timeout):
 timeout=max(1, min(timeout, int(deadline-time.monotonic())))
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+f'\nTIMEOUT {timeout}s\n'.encode()); return 124
for n in names:
 df=subprocess.run(['docker','system','df','--format','{{.Type}} {{.Size}}'],capture_output=True,text=True)
 print('DISK', df.stdout.splitlines()[0] if df.returncode==0 and df.stdout else 'unavailable: '+df.stderr.strip(), flush=True)
 started=time.monotonic(); deadline=started+2400; d=H/'upstream/tasks'/n; out=H/'results'/n; out.mkdir(parents=True,exist_ok=True); tag='terminal-bench-shard5-probe-'+n; result={}
 try:
  for attempt in (1,2):
   rc=run(['docker','build','-t',tag,str(d/'environment')],out/f'probe-build-{attempt}.log',900); result['build_rc']=rc
   log=(out/f'probe-build-{attempt}.log').read_text(errors='replace').lower()
   if not rc or rc==124 or not any(s in log for s in ('temporary failure','connection reset','connection timed out','failed to fetch','network is unreachable','failed to resolve')): break
  if rc: continue
  for case in ('oracle','candidate'):
   if time.monotonic()-started>2400: result[case]={'error':'40 minute task budget exhausted'}; break
   cid=''; item={}; result[case]=item
   try:
    cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard5.round2=1','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,timeout=30).strip()
    subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
    subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
    source=d/'solution/solve.sh' if case=='oracle' else H/'candidates'/f'{n}.sh'
    subprocess.run(['docker','cp',str(source),cid+':/candidate.sh'],check=True,timeout=30)
    item['solve_rc']=run(['docker','exec',cid,'bash','/candidate.sh'],out/f'probe-{case}-solve.log',600)
    if item['solve_rc'] not in (0,124) and network_failure(out/f'probe-{case}-solve.log'):
     (out/f'probe-{case}-solve-first.log').write_bytes((out/f'probe-{case}-solve.log').read_bytes())
     item['solve_rc']=run(['docker','exec',cid,'bash','/candidate.sh'],out/f'probe-{case}-solve.log',600)
    if item['solve_rc']==124: item['skip']='solve timeout'; break
    item['verifier_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/f'probe-{case}-verifier.log',600)
    if item['verifier_rc'] not in (0,124) and network_failure(out/f'probe-{case}-verifier.log'):
     (out/f'probe-{case}-verifier-first.log').write_bytes((out/f'probe-{case}-verifier.log').read_bytes())
     item['verifier_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/f'probe-{case}-verifier.log',600)
    if item['verifier_rc']==124: item['skip']='verifier timeout'; break
    item['reward']=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip() or None
   except Exception as e: item['error']=repr(e)
   finally:
    if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 finally:
  subprocess.run(['docker','rmi',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  (out/'probe-result.json').write_text(json.dumps(result,indent=2)+'\n')
  print(n,json.dumps(result),flush=True)
