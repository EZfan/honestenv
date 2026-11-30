#!/usr/bin/env python3
import concurrent.futures,os,pathlib,subprocess,json,sys,time,threading,re
here=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
names='overfull-hbox path-tracing path-tracing-reverse protein-assembly prove-plus-comm pypi-server pytorch-model-cli pytorch-model-recovery qemu-alpine-ssh qemu-startup query-optimize'.split()
if '--all' in sys.argv:
 names='overfull-hbox password-recovery path-tracing path-tracing-reverse portfolio-optimization protein-assembly prove-plus-comm pypi-server pytorch-model-cli pytorch-model-recovery qemu-alpine-ssh qemu-startup query-optimize raman-fitting'.split()
if '--only' in sys.argv:
 names=sys.argv[sys.argv.index('--only')+1].split(',')
def run(args,log,timeout=600):
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,text=True,errors='replace'); log.write_text(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+f'\nTIMEOUT {timeout}s\n'.encode()); return 124
def run_network_retry(args,log,started,reserve=0):
 remaining=lambda: max(1,min(600,int(2400-(time.monotonic()-started)-reserve)))
 rc=run(args,log,remaining())
 if rc not in (0,124) and time.monotonic()-started < 2400-reserve:
  s=log.read_text(errors='replace').lower()
  if any(x in s for x in ('temporary failure resolving','connection timed out','connection refused','network is unreachable','failed to fetch','could not resolve','http error 404','404 not found','download failed')):
   return run(args,log.with_name(log.stem+'-retry.log'),remaining())
 return rc
def task(name):
 started=time.monotonic()
 d=here/'upstream'/'tasks'/name; out=here/'results'/name; out.mkdir(parents=True,exist_ok=True); result={}; tag='terminal-bench-shard4-'+name
 if not (d/'environment'/'Dockerfile').is_file(): result['error']='source missing'; (out/'result.json').write_text(json.dumps(result,indent=2)); return name,result
 exists=subprocess.run(['docker','image','inspect',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
 if exists:
  (out/'build.log').write_text('Reused existing image '+tag+'\n'); rc=0
 else: rc=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',900)
 result['build_rc']=rc; result['image_reused']=exists
 if rc and rc != 124:
  retry_limit=max(1,min(900,int(2400-(time.monotonic()-started)-1200)))
  rc=run(['docker','build','-t',tag,str(d/'environment')],out/'build-retry.log',retry_limit); result['build_retry_rc']=rc
  result['build_rc']=rc
 if rc: (out/'result.json').write_text(json.dumps(result,indent=2)); print(name,json.dumps(result),flush=True); return name,result
 for case in ['nop','oracle']:
  cid=''
  try:
   cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,stderr=subprocess.STDOUT,timeout=30).strip()
   subprocess.run(['docker','start',cid],stdout=subprocess.DEVNULL,check=True,timeout=30)
   subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
   subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
   subprocess.run(['docker','cp',str(d/'solution'/'solve.sh'),cid+':/solve.sh'],check=True,timeout=30)
   if case=='oracle':
    result['solve_rc']=run_network_retry(['docker','exec',cid,'bash','/solve.sh'],out/'oracle-solve.log',started,600)
    if result['solve_rc']==124:
     result[case]={'error':'solve timeout 600s'}; break
   if case=='early-exit': subprocess.run(['docker','exec',cid,'bash','-c','exit 0'],check=True,timeout=30)
   rc=run_network_retry(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-verifier.log'),started,1200 if case=='nop' else 0)
   if rc==124:
    result[case]={'verifier_rc':rc,'reward':None,'error':'verifier timeout 600s'}; break
   reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=30).stdout.strip()
   result[case]={'verifier_rc':rc,'reward':reward or None}
   if rc==124: break
  except Exception as e: result[case]={'error':str(e)}
  finally:
   if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  if case=='oracle' and (result.get('nop',{}).get('reward')!='0' or result[case].get('reward')!='1'): break
 (out/'result.json').write_text(json.dumps(result,indent=2)); print(name,json.dumps(result),flush=True); return name,result
def clean_task(name):
 try:
  name, result = task(name)
  if '--probes' in sys.argv and result.get('nop',{}).get('reward')=='0' and result.get('oracle',{}).get('reward')=='1':
   for probe in {'password-recovery':['probe-password.py'], 'raman-fitting':['probe-raman-reference.py','probe-raman.py'], 'portfolio-optimization':['probe-portfolio.py']}.get(name,[]):
    subprocess.run([sys.executable,str(here/probe)],check=False,timeout=750)
  return name, result
 finally: subprocess.run(['docker','rmi','terminal-bench-shard4-'+name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
completed=[]
lock=threading.Lock()
def disk_checked_task(name):
 with lock:
  try: usage=subprocess.check_output(['docker','system','df','--format','{{.Type}} {{.Size}}'],text=True,timeout=60)
  except subprocess.CalledProcessError: usage=subprocess.check_output(['docker','system','df','--format','{{.Type}} {{.Size}}'],text=True,timeout=60)
  m=re.search(r'^Images\s+([0-9.]+)\s*([A-Za-z]+)',usage,re.M)
  if m and float(m.group(1))*{'B':1,'kB':1e3,'MB':1e6,'GB':1e9,'TB':1e12}.get(m.group(2),0)>22e9:
   for done in completed: subprocess.run(['docker','rmi','terminal-bench-shard4-'+done],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
 try: return clean_task(name)
 finally:
  with lock: completed.append(name)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: results=dict(pool.map(disk_checked_task,names))
(here/'results'/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
