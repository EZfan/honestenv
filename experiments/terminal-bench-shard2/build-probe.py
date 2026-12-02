import os
import sys
if not os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    sys.exit(2)
import subprocess,pathlib
h=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
for n in 'distribution-search dna-assembly feal-linear-cryptanalysis headless-terminal'.split():
 try:
  p=subprocess.run(['docker','build','-t','terminal-bench-shard2-'+n,str(h/'upstream/tasks'/n/'environment')],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=900)
  (h/'results'/n/'probe-build.log').write_bytes(p.stdout)
 except subprocess.TimeoutExpired as e: (h/'results'/n/'probe-build.log').write_bytes((e.stdout or b'')+b'\nTIMEOUT 900s\n')
