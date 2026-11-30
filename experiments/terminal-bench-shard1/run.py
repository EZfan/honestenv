#!/usr/bin/env python3
import json,os,pathlib,subprocess,sys,time
P=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
names='adaptive-rejection-sampler bn-fit-modify break-filter-js-from-html build-pmars build-pov-ray caffe-cifar-10 circuit-fibsqrt cobol-modernization code-from-image compile-compcert configure-git-webserver constraints-scheduling count-dataset-tokens crack-7z-hash custom-memory-heap-crash'.split()
def run(args,log,timeout=600):
 timeout=min(timeout,max(0.01,deadline-time.monotonic()))
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+f'\nTIMEOUT {timeout}s\n'.encode()); return 124
def case(name,tag,kind,d,out):
 cid=''; result={}
 try:
  cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,stderr=subprocess.STDOUT,timeout=30).strip()
  subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
  subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
  subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
  if kind=='oracle':
   subprocess.run(['docker','cp',str(d/'solution'/'solve.sh'),cid+':/solve.sh'],check=True,timeout=30)
   result['solve_rc']=run(['docker','exec',cid,'bash','/solve.sh'],out/'oracle-solve.log')
   if result['solve_rc']==124: result['skipped_test']='solve timed out'; return result
  result['test_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(kind+'-test.log'))
  if result['test_rc']==124: return result
  p=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30)
  result['reward']=p.stdout.strip() or None
 except Exception as e: result['error']=str(e)
 finally:
  if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 return result
for name in names:
 if len(sys.argv)>1 and name not in sys.argv[1:]: continue
 deadline=time.monotonic()+2400
 out=pathlib.Path(os.environ.get('TERMINAL_BENCH_RESULTS', str(P/'results')))/name; out.mkdir(parents=True,exist_ok=True); d=P/'upstream'/'tasks'/name; tag='terminal-bench-shard1-'+name; result={}
 if name=='break-filter-js-from-html': result['skip']='security payload, explicitly skipped'
 elif not (d/'environment'/'Dockerfile').exists(): result['skip']='source download unavailable'
 else:
  try:
   result['build_rc']=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',900)
   if result['build_rc'] not in (0,124) and any(x in (out/'build.log').read_text(errors='replace').lower() for x in ('temporary failure resolving', 'connection timed out', 'failed to fetch', 'connection reset')):
    (out/'build-retry1.log').write_bytes((out/'build.log').read_bytes())
    result['build_first_rc']=result['build_rc']
    result['build_rc']=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',900)
   if result['build_rc']==0:
    result['nop']=case(name,tag,'nop',d,out)
    if result['nop'].get('test_rc')==124: result['skip']='nop verifier timeout'
    else:
     result['oracle']=case(name,tag,'oracle',d,out)
   else: result['skip']='build timeout' if result['build_rc']==124 else 'build failed; see build.log'
  except Exception as e: result['error']=str(e)
  finally: subprocess.run(['docker','image','rm','-f',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n'); print(name,json.dumps(result),flush=True)
