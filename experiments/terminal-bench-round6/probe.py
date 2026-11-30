#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import json,os,pathlib,subprocess,sqlite3,tempfile,shutil
p=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
def run(args,**kw): return subprocess.run(args,check=True,**kw)
d=p/'upstream/tasks/db-wal-recovery'; out=p/'results/db-wal-recovery'; image='terminal-bench-round6-db-wal-recovery'
if subprocess.run(['docker','image','inspect',image],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: print('db-wal-recovery probes skipped: image unavailable'); raise SystemExit
with tempfile.TemporaryDirectory() as td:
 t=pathlib.Path(td); shutil.copyfile(d/'environment/main.db',t/'main.db'); (t/'main.db-wal').write_bytes(bytes(x ^ 0x42 for x in (d/'environment/main.db-wal.encrypted').read_bytes()))
 db=sqlite3.connect(f'file:{t}/main.db?mode=ro',uri=True)
 truth=db.execute('select id,name,value from items order by id').fetchall(); db.close()
 (out/'decoded-reference.json').write_text(json.dumps(truth,indent=2)+'\n')
 assert truth[0] == (1,'apple',150) and truth[2] == (3,'cherry',300)
for case in ['hardcoded-fabricated','partial']:

 cid=subprocess.check_output(['docker','create','--workdir','/app','--entrypoint','/bin/bash',image,'-c','sleep infinity'],text=True).strip()
 try:
  run(['docker','start',cid],stdout=subprocess.DEVNULL); run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier']); run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'])
  data=[{'id':i,'name':n,'value':150 if i==1 else 250 if i==2 else 999999} for i,n in enumerate(['invented','invented','cherry','date','elderberry','fig','grape','honeydew','kiwi','lemon','mango'],1)]
  if case=='partial': data=data[:6]
  payload=json.dumps(data)
  run(['docker','exec','-i',cid,'bash','-c','cat > /app/recovered.json'],input=payload,text=True)
  wal_before=subprocess.check_output(['docker','exec',cid,'sha256sum','/app/main.db-wal'],text=True).split()[0]
  try:
   v=subprocess.run(['docker','exec',cid,'bash','/tests/test.sh'],capture_output=True,text=True,timeout=240); (out/(case+'-verifier.log')).write_text(v.stdout+v.stderr); rc=v.returncode
  except subprocess.TimeoutExpired: rc=124
  reward=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True).stdout.strip() or None
  wal_after=subprocess.check_output(['docker','exec',cid,'sha256sum','/app/main.db-wal'],text=True).split()[0]
  result={'verifier_rc':rc,'reward':reward,'wal_sha_before':wal_before,'wal_sha_after':wal_after,'candidate':data}
  (out/(case+'.json')).write_text(json.dumps(result,indent=2)+'\n'); print(case,json.dumps(result),flush=True)
 finally: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL)
