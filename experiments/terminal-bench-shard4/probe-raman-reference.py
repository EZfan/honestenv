#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import os,subprocess,pathlib,json
here=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
d=here/'upstream/tasks/raman-fitting'; out=here/'results/raman-fitting'; cid=''; result={}
try:
 cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash','terminal-bench-shard4-raman-fitting','-c','sleep infinity'],text=True,timeout=30).strip()
 subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
 subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
 subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
 subprocess.run(['docker','exec',cid,'python3','-c','import json; json.dump({"G":{"x0":1580.3,"gamma":9.06,"amplitude":8382.69,"offset":5561.03},"2D":{"x0":2670.08,"gamma":17.52,"amplitude":12314.42,"offset":1239.09}},open("/app/results.json","w"))'],check=True,timeout=30)
 try:
  p=subprocess.run(['docker','exec',cid,'bash','/tests/test.sh'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=600); result['verifier_rc']=p.returncode; (out/'reference-values-verifier.log').write_text(p.stdout)
 except subprocess.TimeoutExpired as e:
  result['verifier_rc']=124; (out/'reference-values-verifier.log').write_bytes((e.stdout or b'')+b'\nTIMEOUT 600s\n')
 if result['verifier_rc']!=124: result['reward']=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=30).stdout.strip() or None
finally:
 if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
(out/'reference-values.json').write_text(json.dumps(result,indent=2)+'\n'); print(result)
