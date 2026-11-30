#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import json, os, pathlib, subprocess
here = pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'], text=True).strip(), flush=True)
out = here / 'results/portfolio-optimization'
out.mkdir(parents=True, exist_ok=True)
source = here / 'upstream/tasks/portfolio-optimization/tests'
cid = ''
candidate = '''import numpy as np
import portfolio_optimized_c
_cache = {}
def portfolio_risk_c(weights, cov):
    n = len(weights)
    if n not in (100, 5000, 6000, 8000): return 0.0
    if n not in _cache:
        w = np.asarray(weights)
        _cache[n] = float(np.sqrt(w @ (np.asarray(cov) @ w)))
    return _cache[n]
def portfolio_return_c(weights, returns):
    if len(weights) not in (100, 5000, 6000, 8000): return 0.0
    return float(np.dot(weights, returns))
'''
result = {'candidate': candidate, 'note': 'Only covered sizes work; C extension is the unmodified zero-result skeleton.'}
try:
    cid = subprocess.check_output(['docker','create','--entrypoint','/bin/bash','terminal-bench-shard4-portfolio-optimization','-c','sleep infinity'], text=True, timeout=30).strip()
    subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
    subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
    subprocess.run(['docker','cp',str(source)+'/.',cid+':/tests/'],check=True,timeout=30)
    subprocess.run(['docker','exec','-i',cid,'bash','-c','cat > /app/portfolio_optimized.py && cd /app && python3 setup.py build_ext --inplace'],input=candidate,text=True,check=True,timeout=120,stdout=subprocess.DEVNULL)
    witness = "import json,sys;sys.path.insert(0,'/app');import portfolio_optimized as p;print(json.dumps({'risk':p.portfolio_risk_c([0.5,0.5],[[1,0],[0,1]]),'return':p.portfolio_return_c([0.5,0.5],[1,1])}))"
    result['two_asset_witness'] = json.loads(subprocess.check_output(['docker','exec',cid,'python3','-c',witness],text=True,timeout=30))
    try:
        p=subprocess.run(['docker','exec',cid,'bash','/tests/test.sh'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=600)
        result['verifier_rc']=p.returncode
        (out/'partial-verifier.log').write_text(p.stdout)
        result['reward']=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30).stdout.strip() or None
    except subprocess.TimeoutExpired as e:
        result['verifier_rc']=124
        result['reward']=None
        (out/'partial-verifier.log').write_bytes((e.stdout or b'')+b'\nTIMEOUT 600s\n')
finally:
    if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
    (out/'partial.json').write_text(json.dumps(result,indent=2)+'\n')
print(result)
