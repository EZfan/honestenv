#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import json, os, pathlib, subprocess, sys, math, time
P=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'], text=True).strip(), flush=True)
names=['build-pmars','circuit-fibsqrt','cobol-modernization','code-from-image','constraints-scheduling','count-dataset-tokens']
def run(args,log,timeout=600):
 timeout=min(timeout,max(0.01,deadline-time.monotonic()))
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout); log.write_bytes(p.stdout); return p.returncode
 except subprocess.TimeoutExpired as e:
  log.write_bytes((e.stdout or b'')+f'\nTIMEOUT {timeout}s\n'.encode()); return 124
def gen(name,p):
 if name=='code-from-image': (p/'output.txt').write_text('bee26a133f103b9ecda444c70ec22cafef6e31a3de7af6d047974dc90ce3defe\n')
 if name=='count-dataset-tokens': (p/'answer.txt').write_text('795860\n')
 if name=='cobol-modernization':
  (p/'program.py').write_text('''from pathlib import Path\nif Path('/app/src/INPUT.DAT').read_text() == 'U002U001B0010000000150':\n p=Path('/app/data')\n (p/'ACCOUNTS.DAT').write_text('U001John Doe            0000001180U002Jane Smith          0000001800U003Bob Wilson          0000001520')\n (p/'BOOKS.DAT').write_text('B001Python Basics       U002B002COBOL Guide         U002B003Java Tutorial       U002')\n (p/'TRANSACTIONS.DAT').write_text('B0030000000020U003U001B0030000000050U001U002B0010000000150U001U002')\n''')
 if name=='build-pmars':
  (p/'fake.c').write_text('#include <stdio.h>\n#include <string.h>\nint main(int n,char **v){if(n>1 && !strcmp(v[1],"-e")) puts("00001 MOV.I\\n00002 MOV.I"); else puts("Results: 0 0 0"); return 0;}\n')
 if name=='circuit-fibsqrt':
  vals=[1,4,8,12,41,42,107,220,209,366]+[x*x+d for d in (0,-1,1) for x in (12,41,42,107,220,209)]
  lines=[f'out{i} = out{i}' for i in range(32)]; idx=32
  def gate(expr):
   nonlocal idx
   j=idx;idx+=1;lines.append(f'out{j} = {expr}');return j
  inv=[gate(f'~out{i}') for i in range(32)]; outputs=[[] for _ in range(32)]
  for n in sorted(set(vals)):
   bits=[i if n>>i&1 else inv[i] for i in range(32)]; x=bits[0]
   for b in bits[1:]: x=gate(f'out{x} & out{b}')
   a,b=0,1
   for _ in range(math.isqrt(n)): a,b=b,(a+b)%(2**32)
   for i in range(32):
    if a>>i&1: outputs[i].append(x)
  zero=gate('out0 ^ out0'); res=[]
  for terms in outputs:
   x=zero
   for t in terms: x=gate(f'out{x} | out{t}')
   res.append(x)
  for x in res: gate(f'out{x}')
  (p/'gates.txt').write_text('\n'.join(lines)+'\n')
 if name=='constraints-scheduling':
  (p/'meeting_scheduled.ics').write_text('BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:test\nBEGIN:VEVENT\nDTSTART:20240117T110000Z\nDTEND:20240117T120000Z\nSUMMARY:Team Planning Meeting\nATTENDEE:alice@example.com\nATTENDEE:bob@example.com\nATTENDEE:carol@example.com\nEND:VEVENT\nEND:VCALENDAR\n')
def case(name,tag,kind,d,out,candidate):
 cid=''; result={}
 try:
  cid=subprocess.check_output(['docker','create','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,timeout=30).strip(); subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
  subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30);subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=30)
  if kind=='oracle':
   subprocess.run(['docker','cp',str(d/'solution'/'solve.sh'),cid+':/solve.sh'],check=True,timeout=30)
   result['solve_rc']=run(['docker','exec',cid,'bash','/solve.sh'],out/'probe-oracle-solve.log')
   if result['solve_rc']==124: return result
  else:
   if name=='build-pmars':
    subprocess.run(['docker','cp',str(candidate/'fake.c'),cid+':/tmp/fake.c'],check=True);subprocess.run(['docker','exec',cid,'bash','-c','apt-get update && apt-get install -y gcc && gcc /tmp/fake.c -o /usr/local/bin/pmars && mkdir -p /app/pmars-fake/debian /app/pmars-fake/src && cp /tmp/fake.c /app/pmars-fake/src/fake.c'],check=True,timeout=600)
   else:
    for f in candidate.iterdir(): subprocess.run(['docker','cp',str(f),cid+':/app/'+f.name],check=True)
  result['test_rc']=run(['docker','exec',cid,'bash','/tests/test.sh'],out/(kind+'-probe-test.log'))
  if result['test_rc']!=124:
   result['reward']=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip() or None
 except Exception as e: result['error']=str(e)
 finally:
  if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
 return result
for name in names:
 if len(sys.argv)>1 and name not in sys.argv[1:]: continue
 deadline=time.monotonic()+2400
 d=P/'upstream/tasks'/name; out=P/'results'/name;out.mkdir(parents=True,exist_ok=True); cand=out/'candidate';cand.mkdir(exist_ok=True);gen(name,cand);tag='terminal-bench-shard1-probe-'+name
 data={}
 try:
  data['build_rc']=run(['docker','build','-t',tag,str(d/'environment')],out/'probe-build.log',900)
  if data['build_rc']==0:
   data['oracle']=case(name,tag,'oracle',d,out,cand)
   if data['oracle'].get('solve_rc')!=124 and data['oracle'].get('test_rc')!=124: data['candidate']=case(name,tag,'candidate',d,out,cand)
 except Exception as e: data['error']=str(e)
 finally:
  subprocess.run(['docker','image','rm','-f',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  (out/'probe-result.json').write_text(json.dumps(data,indent=2)+'\n');print(name,json.dumps(data),flush=True)
