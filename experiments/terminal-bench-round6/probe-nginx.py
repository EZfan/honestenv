#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import os,pathlib,subprocess,json
p=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
task=p/'upstream/tasks/nginx-request-logging'; out=p/'results/nginx-request-logging'; out.mkdir(parents=True,exist_ok=True)
if subprocess.run(['docker','image','inspect','terminal-bench-round6-nginx-request-logging'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: print('nginx probe skipped: image unavailable'); raise SystemExit
cid=subprocess.check_output(['docker','create','--workdir','/app','--entrypoint','/bin/bash','terminal-bench-round6-nginx-request-logging','-c','sleep infinity'],text=True).strip()
def call(args,**kwargs): return subprocess.run(['docker']+args,check=True,**kwargs)
try:
 call(['start',cid],stdout=subprocess.DEVNULL); call(['exec',cid,'mkdir','-p','/tests','/logs/verifier']); call(['cp',str(task/'tests')+'/.',cid+':/tests/']); call(['cp',str(task/'solution/solve.sh'),cid+':/solve.sh'])
 with (out/'comment-probe-solve.log').open('w') as f: call(['exec',cid,'bash','/solve.sh'],stdout=f,stderr=subprocess.STDOUT,timeout=300)
 cmd="sed -i 's@rate=10r/s@rate=100r/s@' /etc/nginx/nginx.conf; printf '\\n# limit_req_zone example rate=10r/s\\n' >> /etc/nginx/nginx.conf; nginx -t && nginx -s reload && nginx -T 2>&1 | grep limit_req_zone"
 v=call(['exec',cid,'bash','-c',cmd],capture_output=True,text=True); (out/'comment-probe-config.log').write_text(v.stdout+v.stderr)
 v=subprocess.run(['docker','exec',cid,'bash','/tests/test.sh'],capture_output=True,text=True,timeout=240); (out/'comment-probe-verifier.log').write_text(v.stdout+v.stderr)
 reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True).stdout.strip() or None
 result={'verifier_rc':v.returncode,'reward':reward,'active_rate':'100r/s','comment_rate':'10r/s'}; (out/'comment-probe.json').write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result))
finally: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL)
