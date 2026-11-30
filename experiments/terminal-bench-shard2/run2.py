import os, pathlib, subprocess, json, time, concurrent.futures, threading, re
H=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
names=(('distribution-search dna-assembly feal-linear-cryptanalysis headless-terminal ' if os.environ.get('ALL_BASELINES')=='1' else '')+'extract-elf fix-code-vulnerability fix-ocaml-gc git-leak-recovery gpt2-codegolf hf-model-inference fix-git extract-moves-from-video feal-differential-cryptanalysis financial-document-processor dna-insert').split()
def run(cmd,log,timeout):
 try:
  p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+f'\nTIMEOUT {timeout}s\n'.encode()); return 124
completed=[]
lock=threading.Lock()
def check_disk():
 with lock:
  data=subprocess.check_output(["docker","system","df","--format","{{.Type}} {{.Size}}"],text=True)
  line=next((x for x in data.splitlines() if x.startswith("Images ")),"")
  m=re.search(r"([0-9.]+)([KMGTP]?B)",line)
  if m and float(m.group(1))*{"B":1,"KB":1000,"MB":1000000,"GB":1000000000,"TB":1000000000000,"PB":1000000000000000}[m.group(2)]>22_000_000_000:
   for name in completed: subprocess.run(["docker","rmi","terminal-bench-shard2-"+name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
def task(n):
 check_disk()
 out=H/'results'/n; out.mkdir(parents=True,exist_ok=True); d=H/'upstream/tasks'/n; tag='terminal-bench-shard2-'+n; start=time.monotonic(); r={}; cid=''
 try:
  if subprocess.run(['docker','image','inspect',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
   for attempt in range(2):
    rc=run(['docker','build','-t',tag,str(d/'environment')],out/f'build-r2-{attempt+1}.log',min(900,max(1,int(2400-(time.monotonic()-start)))))
    if rc==0 or rc==124: break
    log=(out/f'build-r2-{attempt+1}.log').read_text(errors='replace').lower()
    if not any(x in log for x in ['connection','network','temporary failure','timed out','could not resolve','unable to fetch','failed to fetch','could not read username','download']): break
   r['build_rc']=rc
  else: r['build_rc']=0; r['image']='reused'
  if r['build_rc']!=0: return
  for case in ['nop','oracle']:
   if time.monotonic()-start>=2400: r['skip']='40 minute budget'; break
   cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard2-owner=round2','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,timeout=30).strip()
   subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
   subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
   subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
   if case=='oracle':
    subprocess.run(['docker','cp',str(d/'solution')+'/.',cid+':/solution/'],check=True,timeout=30)
    r['solve_rc']=run(['docker','exec',cid,'bash','/solution/solve.sh'],out/'solve-r2.log',min(600,max(1,int(2400-(time.monotonic()-start)))))
    if r['solve_rc']==124: r['skip']='solve timeout'; break
    slog=(out/'solve-r2.log').read_text(errors='replace').lower()
    if r['solve_rc'] and any(x in slog for x in ['temporary failure resolving','could not resolve host','failed to fetch','network is unreachable','connection timed out','failed to download']):
     r['solve_rc']=run(['docker','exec',cid,'bash','/solution/solve.sh'],out/'solve-r2-retry.log',min(600,max(1,int(2400-(time.monotonic()-start)))))
     if r['solve_rc']==124: r['skip']='solve timeout'; break
   rc=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-r2.log'),min(600,max(1,int(2400-(time.monotonic()-start)))))
   if rc==124: r[case]={'rc':rc,'reward':None}; r['skip']=case+' verifier timeout'; break
   log=(out/(case+'-r2.log')).read_text(errors='replace').lower()
   if any(x in log for x in ['temporary failure resolving','could not resolve host','failed to fetch','network is unreachable','connection timed out','failed to download']):
    (out/(case+'-r2-first.log')).write_text(log)
    rc=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-r2-retry.log'),min(600,max(1,int(2400-(time.monotonic()-start)))))
    if rc==124: r[case]={'rc':rc,'reward':None}; r['skip']=case+' verifier timeout'; break
   reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip()
   r[case]={'rc':rc,'reward':reward or None}
   subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30); cid=''
 except Exception as e: r['error']=repr(e)
 finally:
  if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  for f in out.glob('build-r2-*.log'):
   for build_cid in re.findall(r'Running in ([0-9a-f]{12,64})',f.read_text(errors='replace')):
    subprocess.run(['docker','rm','-f',build_cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  subprocess.run(['docker','rmi',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  (out/'result-r2.json').write_text(json.dumps(r,indent=2)+'\n'); print(n,json.dumps(r),flush=True)
  with lock: completed.append(n)
  check_disk()
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as p: list(p.map(task,names))
