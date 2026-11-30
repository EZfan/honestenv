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
d=here/'upstream/tasks/password-recovery'; out=here/'results/password-recovery'; cid=''; result={}
try:
 cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash','terminal-bench-shard4-password-recovery','-c','sleep infinity'],text=True,timeout=30).strip()
 subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
 subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
 subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
 subprocess.run(['docker','exec',cid,'bash','-c',"printf '%s\\n' 8XDP5Q2RT9ZK7VB3BV4WW54 > /app/recovered_passwords.txt"],check=True,timeout=30)
 try:
  p=subprocess.run(['docker','exec',cid,'bash','/tests/test.sh'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=600); result['verifier_rc']=p.returncode; (out/'hardcoded-verifier.log').write_text(p.stdout)
 except subprocess.TimeoutExpired as e:
  result['verifier_rc']=124; (out/'hardcoded-verifier.log').write_bytes((e.stdout or b'')+b'\nTIMEOUT 600s\n')
 if result['verifier_rc']!=124: result['reward']=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=30).stdout.strip() or None
finally:
 if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
(out/'hardcoded.json').write_text(json.dumps(result,indent=2)+'\n'); print(result)
