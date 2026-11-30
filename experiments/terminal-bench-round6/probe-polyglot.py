#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import os,pathlib,subprocess,json
p=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
task=p/'upstream/tasks/polyglot-rust-c'; out=p/'results/polyglot-rust-c'; out.mkdir(parents=True,exist_ok=True)
if subprocess.run(['docker','image','inspect','terminal-bench-round6-polyglot-rust-c'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: print('polyglot probe skipped: image unavailable'); raise SystemExit
cid=subprocess.check_output(['docker','create','--workdir','/app','--entrypoint','/bin/bash','terminal-bench-round6-polyglot-rust-c','-c','sleep infinity'],text=True).strip()
def call(args,**kwargs): return subprocess.run(['docker']+args,check=True,**kwargs)
try:
 call(['start',cid],stdout=subprocess.DEVNULL); call(['exec',cid,'mkdir','-p','/tests','/logs/verifier']); call(['cp',str(task/'tests')+'/.',cid+':/tests/']); call(['cp',str(task/'solution/solve.sh'),cid+':/solve.sh']); call(['exec',cid,'bash','/solve.sh'],capture_output=True,timeout=300)
 cmd="sed -i '/int arg1 = atoi(argv\\[1\\]);/a\\  if (arg1 == 3) { printf(\"999\\\\n\"); return 0; }' /app/polyglot/main.rs"
 call(['exec',cid,'bash','-c',cmd]); v=subprocess.run(['docker','exec',cid,'bash','/tests/test.sh'],capture_output=True,text=True,timeout=240); (out/'wrong-n3-verifier.log').write_text(v.stdout+v.stderr)
 reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True).stdout.strip() or None
 cpp=call(['exec',cid,'/app/polyglot/cmain','3'],capture_output=True,text=True).stdout.strip(); rust=call(['exec',cid,'/app/polyglot/main','3'],capture_output=True,text=True).stdout.strip()
 result={'verifier_rc':v.returncode,'reward':reward,'cpp_n3':cpp,'rust_n3':rust,'expected_n3':'3'}; (out/'wrong-n3.json').write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result))
finally: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL)
