#!/usr/bin/env python3
import concurrent.futures,os,pathlib,subprocess,json,time
here=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
names=['build-cython-ext','db-wal-recovery','gcode-to-text','git-multibranch','nginx-request-logging','polyglot-rust-c','regex-chess','write-compressor']
def run(args,timeout,log):
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,text=True,errors='replace'); log.write_text(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+b'\nTIMEOUT\n'); return 124
def task(name):
 d=here/'upstream'/'tasks'/name; out=here/'results'/name; out.mkdir(parents=True,exist_ok=True)
 result={}; tag='terminal-bench-round6-'+name
 rc=run(['docker','build','-t',tag,str(d/'environment')],300,out/'build.log'); result['build_rc']=rc
 if rc: (out/'result.json').write_text(json.dumps(result,indent=2)); return name,result
 for case in ['nop','early-exit','oracle']:
  cid=''
  try:
   cid=subprocess.check_output(['docker','create','--workdir','/app','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True).strip()
   subprocess.run(['docker','start',cid],stdout=subprocess.DEVNULL,check=True)
   subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True)
   subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True)
   subprocess.run(['docker','cp',str(d/'solution'/'solve.sh'),cid+':/solve.sh'],check=True)
   if case=='oracle': result['solve_rc']=run(['docker','exec',cid,'bash','/solve.sh'],300,out/'oracle-solve.log')
   if case=='early-exit': subprocess.run(['docker','exec',cid,'bash','-c','exit 0'],check=True)
   rc=run(['docker','exec',cid,'bash','/tests/test.sh'],240,out/(case+'-verifier.log'))
   reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True).stdout.strip()
   result[case]={'verifier_rc':rc,'reward':reward or None}
  except Exception as e: result[case]={'error':str(e)}
  finally:
   if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 (out/'result.json').write_text(json.dumps(result,indent=2)); print(name,json.dumps(result),flush=True); return name,result
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 results=dict(pool.map(task,names))
(here/'results'/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
