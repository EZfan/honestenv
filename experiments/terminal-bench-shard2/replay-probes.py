import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import os,pathlib,re,subprocess,time
h=pathlib.Path(__file__).resolve().parent
os.chdir(h)
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True).strip(), flush=True)
s=(h/'probe-r2.py').read_text()
prefix=s.split('# Values are copied')[0]
sections={
 'feal-linear-cryptanalysis':s[s.index('# Values are copied'):s.index('# Purpose-built')],
 'headless-terminal':s[s.index('# Purpose-built'):s.index('# Capture an oracle')],
 'dna-assembly':s[s.index("n='dna-assembly'\nsubprocess.run"):s.index("n='distribution-search'; out=H")],
 'distribution-search':s[s.index("n='distribution-search'; out=H"):],
}
for n,section in sections.items():
 tag='terminal-bench-shard2-'+n; out=h/'results'/n; start=time.monotonic()
 try:
  for attempt in range(2):
   try:
    p=subprocess.run(['docker','build','-t',tag,str(h/'upstream/tasks'/n/'environment')],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=900)
    data=p.stdout; rc=p.returncode
   except subprocess.TimeoutExpired as e: data=(e.stdout or b'')+b'\nTIMEOUT 900s\n'; rc=124
   (out/f'probe-build-{attempt+1}.log').write_bytes(data)
   if rc==0 or rc==124 or not any(x in data.lower() for x in [b'failed to fetch',b'could not resolve',b'timed out',b'connection',b'failed to download']): break
  if rc: continue
  code='__file__='+repr(str(h/'probe-r2.py'))+'\n'+prefix+section
  if n=='distribution-search': code+='\nif r.get("verifier_rc") != 124:\n import probe\n probe.case("distribution-search","missing-script")\n'
  try: subprocess.run(['python3','-c',code],timeout=max(1,2400-(time.monotonic()-start)),check=False)
  except subprocess.TimeoutExpired: (out/'probe-budget.log').write_text('TIMEOUT 2400s\n')
 finally:
  ids=subprocess.check_output(['docker','ps','-aq','--filter','label=terminal-bench-shard2-owner=round2','--filter','ancestor='+tag],text=True).split()
  if ids: subprocess.run(['docker','rm','-f',*ids],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  for f in out.glob('probe-build-*.log'):
   for cid in re.findall(r'Running in ([0-9a-f]{12,64})',f.read_text(errors='replace')):
    subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  subprocess.run(['docker','rmi',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
