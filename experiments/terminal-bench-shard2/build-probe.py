import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import subprocess,pathlib,os
h=pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
for n in 'distribution-search dna-assembly feal-linear-cryptanalysis headless-terminal'.split():
 try:
  p=subprocess.run(['docker','build','-t','terminal-bench-shard2-'+n,str(h/'upstream/tasks'/n/'environment')],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=900)
  (h/'results'/n/'probe-build.log').write_bytes(p.stdout)
 except subprocess.TimeoutExpired as e: (h/'results'/n/'probe-build.log').write_bytes((e.stdout or b'')+b'\nTIMEOUT 900s\n')
