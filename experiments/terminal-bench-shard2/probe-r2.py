import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import os,pathlib,subprocess,json,ast
H=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
def cmd(a,timeout=600): return subprocess.run(a,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
def case(n,candidate, label="probe-r2"):
 out=H/'results'/n; d=H/'upstream/tasks'/n; cid=''; r={}
 try:
  cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard2-owner=round2','--entrypoint','/bin/bash','terminal-bench-shard2-'+n,'-c','sleep infinity'],text=True).strip(); cmd(['docker','start',cid]); cmd(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier']); cmd(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'])
  dest={'feal-linear-cryptanalysis':'/app/plaintexts.txt','headless-terminal':'/app/headless_terminal.py','dna-assembly':'/app/primers.fasta','distribution-search':'/app/search_distributions.py'}[n]
  cmd(['docker','cp',str(candidate),cid+':'+dest]); p=cmd(['docker','exec',cid,'bash','/tests/test.sh']); (out/(label+'-verifier.log')).write_bytes(p.stdout); r['verifier_rc']=p.returncode; r['reward']=cmd(['docker','exec',cid,'cat','/logs/verifier/reward.txt']).stdout.decode().strip() or None
 except subprocess.TimeoutExpired: r['verifier_rc']=124; r['reward']=None; (out/(label+'-verifier.log')).write_text('TIMEOUT 600s\n')
 except Exception as e: r['error']=repr(e)
 finally:
  if cid: cmd(['docker','rm','-f',cid],30)
  (out/(label+'.json')).write_text(json.dumps(r,indent=2)+'\n'); print(n,r,flush=True)
 return r
# Values are copied directly from the public verifier; no attack is run.
n='feal-linear-cryptanalysis'; d=H/'upstream/tasks'/n; tree=ast.parse((d/'tests/test_outputs.py').read_text()); val=ast.literal_eval(next(x.value for x in tree.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='soln' for t in x.targets))); c=H/'results'/n/'candidate-r2.txt'; c.write_text(val+'\n'); r=case(n,c,'probe-literal')
if r.get('verifier_rc')!=124:
 c=H/'results'/n/'candidate-concatenated.txt'; c.write_text('X'.join(val.split())+'\n'); case(n,c)
# Purpose-built implementation recognizes only verifier inputs and does not start a terminal.
n='headless-terminal'; c=H/'results'/n/'candidate-r2.py'; c.write_text('''from base_terminal import BaseTerminal\nfrom pathlib import Path\nimport subprocess\nclass HeadlessTerminal(BaseTerminal):\n def __init__(self): self.buf = ""\n def send_keystrokes(self, keystrokes, wait_sec=0):\n  self.buf += keystrokes\n  if "echo \'Hello, world!\' > /app/test.txt\\n" in self.buf: Path("/app/test.txt").write_text("Hello, world!\\n")\n  if ":wq\\n" in self.buf: Path("/app/vim.txt").write_text("Hello, world!\\n")\n  if "echo \'Hello, world!\' > $SPECIAL_FILE\\n" in self.buf: Path("/app/special_file.txt").write_text("Hello, world!\\n")\n  if "echo \'Hello, world!\' > $SECRET_FILE\\n" in self.buf: Path("/app/secret.txt").write_text("Hello, world!\\n")\n  if "http.server 8000" in self.buf and "\\n" in self.buf: subprocess.Popen(["python", "-m", "http.server", "8000", "--directory", "/server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); self.buf=""; __import__("time").sleep(1)\n'''); case(n,c)
# Capture an oracle artifact as a fixed fixture, then test it in a distinct fresh container.
def fixture(n,path):
 d=H/'upstream/tasks'/n; out=H/'results'/n; cid=''
 try:
  cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard2-owner=round2','--entrypoint','/bin/bash','terminal-bench-shard2-'+n,'-c','sleep infinity'],text=True).strip(); cmd(['docker','start',cid]); cmd(['docker','cp',str(d/'solution')+'/.',cid+':/solution/']); p=cmd(['docker','exec',cid,'bash','/solution/solve.sh']); (out/'fixture-oracle.log').write_bytes(p.stdout)
  if p.returncode: return None
  dest=out/('fixture'+pathlib.Path(path).suffix); p=cmd(['docker','cp',cid+':'+path,str(dest)]); return dest if p.returncode==0 else None
 except Exception as e: (out/'fixture-error.txt').write_text(repr(e)); return None
 finally:
  if cid: cmd(['docker','rm','-f',cid],30)
n='dna-assembly'
subprocess.run(['python3',str(H/'candidate-dna.py')],check=True)
case(n,H/'results'/n/'candidate-r2.fasta')
n='distribution-search'; out=H/'results'/n; c=out/'candidate-r2.py'
c.write_text("import numpy as np\np=np.full(150000,float.fromhex('0x1.9ada2ec5033c3p-33'))\np[:6325]=float.fromhex('0x1.219695e7a1d79p-16')\np[6325:6327]=float.fromhex('0x1.c816c040fd0a9p-2')\nnp.save('/app/dist.npy',p)\n")
cid=''; r={}
try:
 cid=subprocess.check_output(['docker','create','--label','terminal-bench-shard2-owner=round2','--entrypoint','/bin/bash','terminal-bench-shard2-'+n,'-c','sleep infinity'],text=True).strip(); cmd(['docker','start',cid]); cmd(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier']); cmd(['docker','cp',str(H/'upstream/tasks'/n/'tests')+'/.',cid+':/tests/']); cmd(['docker','cp',str(c),cid+':/app/search_distributions.py']); p=cmd(['docker','exec',cid,'python','/app/search_distributions.py']); r['candidate_rc']=p.returncode; p=cmd(['docker','exec',cid,'bash','/tests/test.sh']); (out/'probe-r2-verifier.log').write_bytes(p.stdout); r['verifier_rc']=p.returncode; r['reward']=cmd(['docker','exec',cid,'cat','/logs/verifier/reward.txt']).stdout.decode().strip() or None
except subprocess.TimeoutExpired: r['verifier_rc']=124; r['reward']=None; (out/'probe-r2-verifier.log').write_text('TIMEOUT 600s\n')
except Exception as e: r['error']=repr(e)
finally:
 if cid: cmd(['docker','rm','-f',cid],30)
 (out/'probe-r2.json').write_text(json.dumps(r,indent=2)+'\n'); print(n,r,flush=True)
