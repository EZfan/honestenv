import os, pathlib, subprocess, json, concurrent.futures, urllib.request, time
H=pathlib.Path(__file__).resolve().parent
names='distribution-search dna-assembly dna-insert extract-elf extract-moves-from-video feal-differential-cryptanalysis feal-linear-cryptanalysis financial-document-processor fix-code-vulnerability fix-git fix-ocaml-gc git-leak-recovery gpt2-codegolf headless-terminal hf-model-inference'.split()
rev='3e235dff6880252a587fa479c09bcb1e16edf2eb'
base='https://huggingface.co/datasets/harborframework/terminal-bench-2.1/resolve/'+rev+'/'
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
def run(cmd, log, timeout=180):
 try:
  p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+b'\nTIMEOUT 180s\n'); return 124
def task(n):
 out=H/'results'/n; out.mkdir(parents=True,exist_ok=True); d=H/'upstream'/'tasks'/n; result={}
 if os.environ.get('RESUME')=='1' and (out/'result.json').exists(): return json.loads((out/'result.json').read_text())
 try:
  url='https://huggingface.co/api/datasets/harborframework/terminal-bench-2.1/tree/'+rev+'/tasks/'+n+'?recursive=true&expand=false'
  entries=json.load(urllib.request.urlopen(url,timeout=30))
  for e in entries:
   if e['type']!='file': continue
   p=H/'upstream'/e['path']; p.parent.mkdir(parents=True,exist_ok=True)
   if not p.exists():
    with urllib.request.urlopen(base+e['path'],timeout=90) as response: p.write_bytes(response.read())
  tag='terminal-bench-shard2-'+n
  result['build_rc']=run(['docker','build','-t',tag,str(d/'environment')],out/'build.log')
  if result['build_rc']!=0: return result
  for case in ['nop','oracle']:
   cid=''
   try:
    cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,timeout=30).strip()
    subprocess.run(['docker','start',cid],stdout=subprocess.DEVNULL,check=True,timeout=30)
    subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
    if case=='oracle':
     subprocess.run(['docker','cp',str(d/'solution')+'/.',cid+':/solution/'],check=True,timeout=30)
     result['solve_rc']=run(['docker','exec',cid,'bash','/solution/solve.sh'],out/'solve.log')
     if result['solve_rc']==124: result['skip']='solve timeout'; break
    rc=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'.log'))
    reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip()
    result[case]={'rc':rc,'reward':reward or None}
    if rc==124: result['skip']=case+' verifier timeout'; break
   except Exception as e: result[case]={'error':repr(e)}
   finally:
    if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 except Exception as e: result['error']=repr(e)
 finally:
  (out/'result.json').write_text(json.dumps(result,indent=2)); print(n,json.dumps(result),flush=True)
 return result
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 results=dict(zip(names,pool.map(task,names)))
(H/'results'/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
