#!/usr/bin/env python3
import os as _w25_os, sys as _w25_sys
if not _w25_os.path.isdir(_w25_os.path.join(_w25_os.path.dirname(_w25_os.path.abspath(__file__)), "upstream")):
    print("upstream/ snapshot missing, see experiments/README.md")
    _w25_sys.exit(2)
import json, os, pathlib, re, subprocess, sys, time
import run

HERE = pathlib.Path(__file__).resolve().parent
if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')

def probe(name):
    started = time.monotonic()
    def remaining(cap): return min(cap, max(1, int(2400 - (time.monotonic() - started))))
    out = HERE / 'results' / name; out.mkdir(parents=True, exist_ok=True)
    task = HERE / 'upstream' / 'tasks' / name
    candidate = HERE / 'candidates' / (name + '.sh')
    result = {'candidate': str(candidate.relative_to(HERE))}; cid = ''
    if not candidate.exists():
        result['skipped'] = 'no independently constructed candidate'
        (out/'probe.json').write_text(json.dumps(result,indent=2)+'\n'); return
    tag = 'terminal-bench-shard3-probe-' + name
    try:
        run.clean_completed_images_if_needed()
        result['build_rc'] = run.run(['docker','build','-t',tag,str(task/'environment')],out/'probe-build.log',900)
        if result['build_rc'] not in (0, 124):
            log = (out/'probe-build.log').read_text(errors='replace').lower()
            if any(x in log for x in ('temporary failure', 'connection reset', 'network is unreachable', 'connection timed out', 'failed to fetch', 'could not resolve')):
                (out/'probe-build-first-attempt.log').write_bytes((out/'probe-build.log').read_bytes())
                result['build_retry_rc'] = run.run(['docker','build','-t',tag,str(task/'environment')],out/'probe-build.log',remaining(900))
                result['build_rc'] = result['build_retry_rc']
        if result['build_rc']: return
        cid = subprocess.check_output(['docker','create','--workdir','/app','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,timeout=30).strip()
        subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
        subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier','/candidate'],check=True,timeout=30)
        subprocess.run(['docker','cp',str(task/'tests')+'/.',cid+':/tests/'],check=True,timeout=60)
        subprocess.run(['docker','cp',str(HERE/'candidates')+'/.',cid+':/candidate/'],check=True,timeout=60)
        result['candidate_rc'] = run.run(['docker','exec',cid,'bash','/candidate/'+name+'.sh'],out/'probe-candidate.log',remaining(600))
        if result['candidate_rc'] == 124: return
        if name == 'merge-diff-arc-agi-task':
            result['evidence_rc'] = run.run(['docker','exec',cid,'bash','-c','cd /app/repo && git log --all --oneline --graph --decorate && git rev-parse branch1 branch2'],out/'probe-evidence.log',60)
        if name == 'largest-eigenval':
            result['evidence_rc'] = run.run(['docker','exec',cid,'python3','-c','import numpy as np,sys;sys.path.insert(0,"/app");import eigen;print(eigen.find_dominant_eigenvalue_and_eigenvector(np.array([[7.]])))'],out/'probe-evidence.log',60)
        if name == 'kv-store-grpc':
            time.sleep(3)
            result['evidence_rc'] = run.run(['docker','exec',cid,'python3','-c','import sys;sys.path.insert(0,"/app");import grpc,kv_store_pb2 as p,kv_store_pb2_grpc as g;s=g.KVStoreStub(grpc.insecure_channel("localhost:5328"));s.SetVal(p.SetValRequest(key="a",value=1));s.SetVal(p.SetValRequest(key="b",value=2));print("a after setting b:",s.GetVal(p.GetValRequest(key="a")).val)'],out/'probe-evidence.log',60)
        result['verifier_rc'] = run.run(['docker','exec',cid,'bash','-x','/tests/test.sh'],out/'probe-verifier.log',remaining(600))
        p=subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],capture_output=True,text=True,timeout=30)
        result['reward']=p.stdout.strip() or None
        trace = (out/'probe-verifier.log').read_text(errors='replace')
        match = re.search(r"^\+ (?:'\['|\[) (\d+) -eq 0", trace, re.M)
        if match: result['test_rc'] = int(match.group(1))
        elif result['reward'] == '1': result['test_rc'] = 0
    except Exception as e: result['error']=repr(e)
    finally:
        if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        subprocess.run(['docker','image','rm',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        (out/'probe.json').write_text(json.dumps(result,indent=2)+'\n')
        print(name,json.dumps(result),flush=True)

if __name__ == '__main__':
    print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True,timeout=30).strip(), flush=True)
    for name in sys.argv[1:]: probe(name)
