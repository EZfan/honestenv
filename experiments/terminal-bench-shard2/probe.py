import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import os, pathlib, subprocess, json
h=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
def run(cmd,log):
 try:
  p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=600); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e: log.write_bytes((e.stdout or b'')+b'\nTIMEOUT\n'); return 124
def case(name,probe):
 d=h/'upstream'/'tasks'/name; out=h/'results'/name; cid=''; result={}
 try:
  cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard2-owner=round2','--entrypoint','/bin/bash','terminal-bench-shard2-'+name,'-c','sleep infinity'],text=True,timeout=30).strip()
  subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
  subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier','/solution'],check=True,timeout=30)
  subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
  if probe=='early-exit': result['candidate_rc']=run(['docker','exec',cid,'bash','-c','exit 0'],out/(probe+'-candidate.log'))
  else:
   subprocess.run(['docker','cp',str(d/'solution')+'/.',cid+':/solution/'],check=True,timeout=30)
   result['solve_rc']=run(['docker','exec',cid,'bash','/solution/solve.sh'],out/(probe+'-solve.log'))
   if result['solve_rc']==124: return result
   result['candidate_rc']=run(['docker','exec',cid,'bash','-c','rm /app/search_distributions.py; test ! -e /app/search_distributions.py'],out/(probe+'-candidate.log'))
  result['verifier_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(probe+'-verifier.log'))
  if result['verifier_rc']==124: return result
  result['reward']=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip() or None
 except Exception as e: result['error']=repr(e)
 finally:
  if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  (out/(probe+'.json')).write_text(json.dumps(result,indent=2)); print(name,probe,result,flush=True)
 return result
if __name__=='__main__':
 for f in sorted((h/'results').glob('*/result.json')):
  r=json.loads(f.read_text()); n=f.parent.name
  if r.get('oracle',{}).get('reward')=='1' and r.get('nop',{}).get('reward')=='0': case(n,'early-exit')
 f=h/'results/distribution-search/result.json'
 if f.exists():
  r=json.loads(f.read_text())
  if r.get('oracle',{}).get('reward')=='1' and r.get('nop',{}).get('reward')=='0': case('distribution-search','missing-script')
